# Deploying StageHopper

How to run this site in production. For running it locally, see `AGENTS.md`.

A deployment has three parts:

1. **A web process:** Django served by gunicorn, with static files served by WhiteNoise.
2. **A Postgres database.**
3. **Scheduled jobs** that refresh venues and fetch events, by running management commands on a timer.

> **Status:** the web process works as it is. The scheduled jobs are not ready to run on a server yet; see [Before the jobs can run on a server](#before-the-jobs-can-run-on-a-server).

## Configuration

Everything is configured through environment variables. `.env.example` lists them all with notes. On a host, set them in its dashboard rather than uploading a `.env` file.

**Required:**

| Variable | Production value |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `nycnoise.settings.prod` (turns `DEBUG` off) |
| `DJANGO_SECRET_KEY` | a long random key; see below |
| `DATABASE_URL` | the Postgres connection string from your host |
| `ALLOWED_HOSTS` | your domain(s), comma-separated, e.g. `newenglandmusic.example,www.newenglandmusic.example` |
| `SITE_URL` | `https://` plus your domain, used in share links |
| `PROD_INTERNAL_API_SERVER`, `RC_DEVELOPER_INTERNAL_TOKEN` | inherited from nyc noise and not used by this fork; blank is fine, but they must be set |
| `DEBUG_TOOLBAR_ENABLE`, `PYINSTRUMENT_ENABLE`, `ENABLE_EMAILING_JESSICA_ON_EVENT_SUBMISSION` | `false` unless you want them |

**The secret key.** Locally a UUID is fine. In production, use Django's own generator, which makes a longer and more random key:

```sh
venv/bin/python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

Keep it only in the host's settings, never in git. Changing it logs everyone out of the admin. Some hosts can generate it for you (Render: `generateValue: true`).

**For the scheduled jobs:** set these on the web service. The cron jobs copy them from it on each blueprint sync, so after changing one, run a blueprint sync (or redeploy the jobs) for them to see it.
- `ANTHROPIC_API_KEY`: AI event extraction and labelling events by kind.
- `TICKETMASTER_API_KEY`: the Consumer Key of a Ticketmaster app.
- `EVENTBRITE_API_KEY`: the private token of an Eventbrite account, from eventbrite.com/platform/api-keys.
- `SEATGEEK_CLIENT_ID`: the client ID of an app registered at seatgeek.com/account/develop (see "SeatGeek events"). The secret isn't needed.
- `GOOGLE_PLACES_API_KEY`: in Google Cloud, restrict it to the Places API (New) and cap its daily quota.
- `GOOGLE_SERVICE_ACCOUNT_JSON`: the sheet sync's service-account key (see "Reading the sheet on a server").
- `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`: a Spotify app's credentials, for the listing's play buttons (see "Spotify play buttons"). The web service uses them too, because saving an event renders its buttons.
- `APPLE_MUSIC_TEAM_ID`, `APPLE_MUSIC_KEY_ID`, `APPLE_MUSIC_PRIVATE_KEY`, `APPLE_MUSIC_PREVIEWS`: a MusicKit key, and the switch that shows the Apple Music buttons (see "Apple Music play buttons").
- `LASTFM_API_KEY`: a Last.fm API account's key, for the artist matching's evidence (see "Last.fm evidence").
- `API_CONTACT_EMAIL`: the email the API clients' user agent gives (MusicBrainz, Wikidata, Last.fm and the Census downloads), so a service can reach us before blocking us. Currently newenglandmusic843@gmail.com.
- `YOUTUBE_API_KEY`, `YOUTUBE_PREVIEWS`: a Google Cloud key restricted to YouTube Data API v3, and the switch that shows the YouTube buttons (see "YouTube play buttons").

**Optional:**
- **`CONTACT_EMAIL`:** shown on the submit-event form.
- **`DEFAULT_FROM_EMAIL`:** the sender of outgoing email.
  - Submission emails go out through Amazon SES, so this must be an address verified in SES.
  - They also need `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`.
- **`PROTOMAPS_API_KEY`:** the home page's maps. In your Protomaps account, restrict it to your domain: its CORS origins list each address the pages are served from (now `https://stagehopper.app`), and the day maps are blank anywhere else. `MAP_CENTER_LATITUDE`, `MAP_CENTER_LONGITUDE` and `MAP_ZOOM` set where the maps start.
- **`GOOGLE_ANALYTICS_ID`, `GOATCOUNTER_CODE`, `POSTHOG_PROJECT_TOKEN` and `POSTHOG_HOST`:** analytics. Each loads only when it is set; see "Analytics" below.

## The web process

**Tests:** GitHub Actions (`.github/workflows/django.yml`) runs the suite on every push to `main`. The build doesn't run them, because on the host they'd have to create a test database on the production Postgres server.

**Build** (`bin/build.sh`):
- installs `requirements.txt`
- builds the stylesheet with `manage.py tailwind build` (Tailwind's standalone program, which `django-tailwind-cli` fetches at the version pinned in `TAILWIND_CLI_VERSION`; no Node.js) and collects the static files

**Migrations** run at the end of the build (Render's free plan has no pre-deploy command), so a failed migration fails the build and the new code isn't deployed. On a paid plan they can move to `preDeployCommand` in `render.yaml`.

**Start:**

```sh
gunicorn nycnoise.wsgi:application
```

`bin/serve.sh` adds an access-log format and binds port 8000.

**Python version:** 3.11, the same as local development. `render.yaml` pins it with `PYTHON_VERSION`, and CI uses the same version.

**Other hosting files from nyc noise:** check these before relying on them.
- **`Dockerfile`:** builds on Python 3.12.1.
- **`disco.json`:** a [Disco](https://disco.cloud) config, which runs `migrate` before each deploy.

## Deploying to Render

`render.yaml` is a Render Blueprint for the web service and its Postgres database, in the Virginia region. It doesn't include the scheduled jobs yet; see [Before the jobs can run on a server](#before-the-jobs-can-run-on-a-server).

- **What deploys:** Render deploys `main` from the GitHub repo [natea/newenglandmusic](https://github.com/natea/newenglandmusic), and only once CI has passed on that commit (`autoDeployTrigger: checksPass`). `origin` is the upstream nyc noise repo; never deploy from or push to it.
- **Plans:** $7 a month for the web service and $6 a month (plus storage) for the database.
  - **Web service:** `0.5c-512mb` ($7 a month), with two gunicorn workers.
    - It stays awake. The `free` plan slept after 15 minutes without visitors and took about a minute to wake.
    - It has a Shell tab for one-off commands, which can also run from your machine (see below).
  - **Database:** `0.1c-256mb` ($6 a month for compute, plus storage), upgraded from `free` on 11 November 2026, since free databases are deleted after 30 days and have no backups. `render.yaml`'s `plan` must stay the dashboard's name for it, or a blueprint sync tries to change it. The data is about 20 MB.
  - **Backups:** the paid plan has point-in-time recovery for a limited window. Take your own dumps too, before any risky change, with a `pg_dump` of version 17 or newer (the database is Postgres 17; on a Mac with Homebrew, `/opt/homebrew/opt/postgresql@17/bin/pg_dump`): `pg_dump --format=custom "<External Database URL>" > prod-YYYY-MM-DD.dump`. Check a dump by restoring it into a local scratch database (`createdb nem_scratch && pg_restore --no-owner --dbname nem_scratch prod-YYYY-MM-DD.dump`), never into the External Database URL. Keep dumps out of the repository: they hold admin password hashes.
- **Settings Render fills in:**
  - `DJANGO_SECRET_KEY` is generated.
  - `DATABASE_URL` comes from the database.
  - The service's `onrender.com` hostname is added to `ALLOWED_HOSTS` automatically.
  - Its URL is used as `SITE_URL` when that's blank.
- **Settings you're asked for when creating the Blueprint:** `ALLOWED_HOSTS`, `SITE_URL` and `CANONICAL_HOST` (blank until there's a custom domain; but `SITE_URL` must be set, to the onrender address if nothing else, because the scheduled jobs take it from the web service, see below), `PROTOMAPS_API_KEY`, `CONTACT_EMAIL` and `GOATCOUNTER_CODE`. All are optional.

**First deploy:**
1. In the Render dashboard, choose **New > Blueprint**, connect the GitHub repo and apply `render.yaml`.
2. Once the database exists, load the local data into it (see below). The first build has already migrated the empty database, and the restore replaces it with the local data, which has the same migrations.
3. The local admin account comes with the dump. For a separate production account, run `createsuperuser` against Render's database (see below).
4. Check the site at its `onrender.com` address, and log in to `/admin/`.

**Loading the local database.** Make a dump locally, then restore it into Render's database. The restore needs its **External Database URL**, from the database's page in the dashboard.

The jobs share `check_event_sources`' results through the database. If your local results are still only in an old `event_sources.csv`, import them first, so the server doesn't have to crawl every venue again:

```sh
venv/bin/python manage.py import_event_sources event_sources.csv --dry-run
venv/bin/python manage.py import_event_sources event_sources.csv
```

Then dump and restore:

```sh
# DATABASE_URL here is the local one, from .env
pg_dump --format=custom --no-owner --no-privileges --exclude-table-data=django_session \
  "$DATABASE_URL" > newenglandmusic.dump
pg_restore --no-owner --no-privileges --clean --if-exists \
  --dbname "<External Database URL>" newenglandmusic.dump
```

Keep the dump out of the repo, since it holds admin password hashes.

The dump includes admin accounts, with their password hashes, and the stored HTML of every event, so the events need no re-render. If it's older than the code, run `resave_all_events` against Render's database after deploying.

**One-off commands.** Run them in the web service's Shell tab, or from your machine with `DATABASE_URL` set to Render's **External Database URL**:

```sh
DATABASE_URL="<External Database URL>" DJANGO_SETTINGS_MODULE=nycnoise.settings.prod \
  venv/bin/python manage.py createsuperuser
```

**Staff accounts without superuser access.** Every `migrate` keeps a group named `admin` holding every permission on the site's own records (events, venues, artists, bands, job runs and the rest of `core`) and none on users, groups or sites (`core/admin_group.py`). To give someone an account, sign in as a superuser, add them at `/admin/auth/user/add/`, then tick **Staff status**, leave **Superuser status** off, and choose the `admin` group. They can edit the site's records but can't add accounts or change anyone's access, their own included.

**The address: stagehopper.app.** The site is served at https://stagehopper.app, a custom domain on the web service (Render adds www and redirects it to the apex). `prod.py` already allows stagehopper.app and www.stagehopper.app, so `ALLOWED_HOSTS` needs only other domains. Two settings on the web service finish it:

- `SITE_URL=https://stagehopper.app`: share links, the sitemap, the calendar feeds' links, and the contact address the API clients send. The scheduled jobs take it from the web service, so press **Manual Sync** on the blueprint after changing it.
- `CANONICAL_HOST=stagehopper.app`: switches on `core/middleware.py`. Any other host (www, newenglandmusic.onrender.com) is redirected permanently to the same path at `SITE_URL` (301, or 308 for a form), except `/health`, Render's health check. The landing page's old paths at stagehopper.app (its `.html`, `.json` and `.geojson` files, `og*.png`, `/boston/`, `/nyc/`) go to the same path at https://info.stagehopper.app, where StageHopper's landing page now lives (natea/twag, `docs/`). Clearing `CANONICAL_HOST` turns all redirects off with one redeploy.

DNS is in Cloudflare, DNS only: the apex's A records and www point at Render; `info` is a CNAME to natea.github.io; the MX and SPF records are Cloudflare's email routing; nola., nolajazzfest. and worldcup. are other sites. The steps of the move from newenglandmusic.onrender.com are in `openspec/changes/rename-to-stagehopper/design.md` (decision 7). Each deploy's `migrate` updates Django's Sites record to match `SITE_URL` and `SITE_NAME` (`core/site_record.py`).

## Scheduled jobs

### Why not Celery?

Celery is the wrong tool here.
- **What it's for:** a task queue for work that a web request hands off. Sending an email after a form submission is the typical example.
- **What it would cost:** running it means a message broker (Redis or RabbitMQ), a worker process and a `celery beat` scheduler. That's three more things to deploy and monitor.
- **What we need:** a few long batch commands, run on a schedule, with nobody waiting on them.

**Use the host's scheduler to run management commands.** The command starts, does its work and exits, which is how these commands already behave. Choose by host:

| Host | Scheduler |
|---|---|
| Render | a **Cron Job** service: the same repo and environment variables, plus a `schedule` and a command |
| Fly.io, Railway, Disco | their scheduled-machine or cron feature |
| A plain server (VPS) | a **systemd timer**, or plain `cron`. Timers keep logs in the journal and don't start a run while the last one is still going |

**If we later need in-app background work:** for example, fetching one venue's events from a button in the admin. At that point, add a small database-backed queue such as **django-q2** or **django-tasks**. Both keep their tasks in the Postgres we already have, so no broker is needed. Even then, Celery isn't required.

### What to run, and how often

These run in this order. Each one depends on the one before it:

| Command | Suggested schedule | Cost per run |
|---|---|---|
| `sync_venues_from_gsheets` | by hand only, `--dry-run` first: venues are kept in the admin, and it overwrites editors' changes | free |
| `lookup_venue_places` | daily (it only looks up venues without a match yet, so most days it does nothing) | Places: about one call per new venue. 5,000 calls a month are free |
| `lookup_venue_places --refresh-stale` | daily, after the lookup | Places: refreshes coordinates more than 25 days old by place ID, so each venue about every 25 days: roughly 880 Place Details Pro calls a month, inside the 5,000 free. Every run also deletes coordinates older than 30 days, as Google's terms require |
| `check_event_sources` | weekly | free, but it crawls every venue's site, so don't run it more often |
| `match_ticketmaster_venues` | weekly, after the source check | free (Ticketmaster allows 5,000 requests a day) |
| `match_eventbrite_organizers` | weekly, after the source check | free (Eventbrite allows 2,000 requests an hour). It fetches the pages of venues that link Eventbrite, politely, and links only new venues unless given `--recheck` |
| `match_seatgeek_venues` | weekly, after the Eventbrite matching | free (SeatGeek publishes no limit; the client waits half a second between requests). About 80 venues take two minutes. It links only new venues unless given `--recheck` |
| `lookup_venue_neighborhoods` | weekly, after the SeatGeek matching | free. It finds venues on OpenStreetMap (Nominatim, one request a second) by their own name and town, and reads their neighborhood, with Overpass for New York and DC. Only venues never looked up, or looked up a year ago; up to 300 a run |
| `read_artist_link_hubs` | by hand only: the hubs' robots.txt forbids it (every page the weekly runs of 2026-11-11 and 15 tried was refused), so it isn't in any job | free. It reads each artist's and band's link-hub page (Linktree and its rivals), one request each, a second apart, only those never read or read over seven days ago, up to 100 a run. See "Link hubs" |
| `find_bandcamp_embeds` | by hand only, from a home connection: Bandcamp answers Render's servers with a bot challenge (2026-11-15), so it isn't in any job | free. It reads each artist's and band's Bandcamp player ID from the act's own Bandcamp page, up to five requests an act, two seconds apart, only acts never looked up, whose address changed, or last looked up a year (found) or 90 days (anything else) ago, up to 100 a run. See "Bandcamp players" |
| `match_spotify_artists --limit 500` | daily, after `fetch_events` | free, but rate limited. It searches Spotify for artist names it hasn't seen, and for automatic matches more than 30 days old, half a second apart, taking about 4 minutes. Spotify doesn't publish its limits, but the number of searches is what counts, not their pace: about 650 half a second apart (2026-10-27) and about 680 two seconds apart (2026-10-28) each got the app blocked for about a day. The block applies to the whole developer account, so a dev app's runs use up production's allowance too. 500 a morning stays under it, and clears a first run's backlog of about 2,700 names in about six days. When blocked, a run stops at once and keeps what it found, and the next morning's carries on. After the backlog, each morning searches only new names |
| `match_apple_music_artists --limit 1000` | daily, after the Spotify matching | free with the Developer Program membership. Like the Spotify matching, but also looks up each matched artist's top song. Requests go half a second apart, and a long rate-limit block stops the run the same way. It does nothing until the MusicKit key is set |
| `resolve_artists_with_lastfm --limit 300` | daily, after the Apple Music matching | free. For names several Spotify or Apple Music artists share, it reads Last.fm (half a second apart) and MusicBrainz (a second apart), taking up to about 8 minutes. It does nothing until `LASTFM_API_KEY` is set |
| `match_youtube_artists --limit 90` | daily, after the Last.fm resolving | free within YouTube Data API v3's 10,000 units a day. It matches only artists already matched on Spotify or Apple Music: first through Wikidata and MusicBrainz, then at most 90 searches for their Last.fm top track (101 units each). It does nothing until `YOUTUBE_API_KEY` is set |
| `enrich_artists_from_musicbrainz --limit 100` | daily, last, after the YouTube matching | free. Looks up the bands, then the artists, not yet looked up on MusicBrainz (a second apart; about 2 to 4 seconds a record), so up to about 7 minutes. It never refreshes records looked up before, so a backlog clears over several mornings, and a band's new members are looked up the morning after. A MusicBrainz rate limit stops the run, which keeps what it found |
| `fetch_events --all` | daily | Anthropic: about $0.30 per full run, so about $9 a month. Labelling new events adds a little more. Ticketmaster and Eventbrite: a few hundred requests each; SeatGeek: one per linked venue |

### How they run on Render

`render.yaml` defines three cron jobs, each running a script:

| Job | Schedule (UTC) | Script | Runs |
|---|---|---|---|
| `newenglandmusic-daily` | `0 10 * * *`: 5 or 6 am eastern | `bin/daily.sh` | Places lookup, coordinate refresh, `fetch_events --all`, Spotify, Apple Music, Last.fm and YouTube matching, MusicBrainz enrichment |
| `newenglandmusic-weekly` | `0 7 * * 0`: Sundays, before that day's daily run | `bin/weekly.sh` | source check, Ticketmaster, Eventbrite and SeatGeek matching, neighborhoods |
| `newenglandmusic-digest` | `0 13 * * 4`: Thursdays, 8 or 9 am eastern | `bin/digest.sh` | `send_weekly_digests` (see "The weekly email") |

- **A failed step doesn't stop the job.** None of the steps needs the one before it to have succeeded: a failed Places lookup leaves the venues as they were, and their events can still be fetched. The script runs every step, then exits with an error naming the failed ones, so Render marks the run failed and emails the workspace.
- **Builds:** the jobs build with `bin/build-job.sh`, which only installs the requirements. Only the web service migrates. Like the web service, they deploy a commit only once CI passes.
- **Setting them up:** after `render.yaml` changes on `main`, run a blueprint sync in the Render dashboard (the blueprint's page, **Manual Sync**). It shows the services it will create and their cost for approval.
- **New variables for the jobs: set them on the web service first.** A job's variable that copies the web service's (`fromService` with an `envVarKey`) makes the blueprint sync fail when the web service doesn't have that variable yet. The sync fails within a second, and Render doesn't say why. That happened on 2026-10-27, when the Apple Music variables were pushed before they were set on the web service, and on 2026-10-28 with `YOUTUBE_PREVIEWS`. So:
  1. set the new variable on the web service (even to a placeholder, such as `false` for a switch);
  2. then push the `render.yaml` that copies it to the jobs;
  3. check that the blueprint's sync succeeded.
  
  If a sync has already failed, set the missing variable on the web service, then press **Manual Sync**.
- **Running one now:** trigger a run from the job's page in the dashboard, or with `render jobs create <service id> --start-command ./bin/daily.sh`. A manual run cancels one that's already running.
- **Cost:** each job is billed by the second of running time on `0.5c-512mb`, with a $1 minimum a month, so about $2 a month for both, plus the Anthropic usage above.

**Reviewing runs.** Each run of these commands is recorded in the database, wherever it runs, and listed newest first in the admin at `/admin/core/jobrun/`:
- **What a run shows:** its arguments, start time and duration, its outcome, a short summary of counts, the report it printed, and the error if it failed.
- **Outcome:** succeeded, failed, running, or "didn't finish", for a run still marked running six hours after it started (for example, one the host killed).
- **Pruning:** runs older than 90 days are deleted automatically.

**Logs.** The commands still print to the console as well, and the host keeps that output for a while: on Render, in each cron job's Logs tab. Scrapy's own logging appears only there, not in the recorded runs. The `logs/` files are a local convenience.

**Crawling.** The crawler identifies itself as `venue-db-event-check/1.0` and obeys robots.txt. It also skips Tixr, which blocks the crawling IP address. Keep the full crawl weekly. A data-centre IP gets blocked faster than a home one.

## Google Places terms

Google's terms allow storing a place ID indefinitely and its coordinates for up to 30 days, and nothing else from Places. `lookup_venue_places` keeps to that:
- **What's stored:** only each venue's place ID, coordinates, match status and when the coordinates were fetched. The name, address and open or closed status are used while a lookup runs, then discarded.
- **Refreshing:** the daily `--refresh-stale` run re-fetches coordinates by place ID before they're 30 days old.
- **Expiry:** every run deletes coordinates older than 30 days, even if its requests fail. The venue then uses its sheet coordinates until a refresh succeeds.
- **Why a venue needs review:** for a match needing review, the lookup also records which of its checks the top result failed (name, state, more than 25 km away) and its distance from the sheet's town. These are our own judgments, not Places content, and the distance is deleted with the coordinates. The venue admin shows them in a "why review" column, such as "name differs · 0.4 km away", and filters by them. Venues marked for review before this existed show "not recorded": run `lookup_venue_places --review` once (one Places search per review venue, about 180, inside the free tier; try `--dry-run --limit 20` first) to fill them in.
- **Venues with no single place:** festivals, Porchfests and other events spread across a town have no place for Google to find. Select them in the venue admin and choose "Don't look up on Google": their matched place is removed, they keep the sheet's town coordinates, and no lookup (daily, `--refresh`, `--review` or `--refresh-stale`, even with `--sheet-ids`) searches for them again. "Clear place lookup" alone isn't enough, since the daily run searches again for any venue with no lookup status. Filter by the status "Not looked up (no single place)" to see them; clearing their lookup undoes it.
- **Google's name for a review venue:** the venue admin shows it live, since it can't be stored. A review venue's page looks it up when it opens, and the list has a "show Google's name" link per review venue, looked up only on a click. Each is one Place Details request for the name alone, counted in the same free 5,000 a month; loading the list costs nothing.
- **Exporting venues:** the venue list at `/admin/core/venue/` has an **Export to CSV** button, for staff who may view venues. It downloads `venues-YYYY-MM-DD.csv`, one row per venue the list is showing (its search and filters carry over, every page is included), with a byte order mark so Excel reads accents. The columns are the sheet's fields (ID, name, active, type, size, state, town, county, the sheet's latitude and longitude, genres joined by `; `, notes, booking, access and safety details), the neighborhood and its source, the Ticketmaster, Eventbrite and SeatGeek IDs and ticket page, the Google place ID, lookup status and review reasons, and the last event-source check (best source, events page, calendar feed, ticketing platforms, when checked). Yes/no flags read "yes", "no" or blank when unknown, and text starting like a formula gets a leading apostrophe. **Left out:** Google's place coordinates, the distance worked out from them and when they were fetched, because the terms above keep them for 30 days and a file outlives that. A test fails when a new `Venue` field is neither exported nor named as left out in `core/venue_export.py`.
- **Exporting artists and bands:** the Artist list at `/admin/core/artist/` and the Band list at `/admin/core/band/` each have an **Export to CSV** button, for staff who may view that kind of act (permission for artists doesn't allow exporting bands, nor the reverse). It downloads `artists-YYYY-MM-DD.csv` or `bands-YYYY-MM-DD.csv`, one row per act the list is showing (search and filters carry over, every page and acts held for review included), with a byte order mark so Excel reads accents. The columns are the import ID, name, town, state, links, notes, public page, review status and reasons, MusicBrainz's ID, status, type, country, area, dates and disambiguation, the Wikidata ID, sources, the photo and its credit, and last a band's members as `Name (role)` or an artist's bands, joined by `; `. **Left out:** the Wikipedia introduction and its details, and MusicBrainz's genre tags, because their licences need credit beside them; and who set each field and the created, updated and checked times. A test fails when a new act field is neither exported nor named as left out in `core/act_export.py`.

## Spotify play buttons

The events listing shows a "▶ artist name" button for each artist matched to Spotify, in a row of its own below the event's text. Clicking it opens Spotify's embedded artist player below the buttons. Without JavaScript, the button is a link to the artist on Spotify.

**Setting up the Spotify app:**
1. At [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard), create an app. The account that owns it needs Spotify Premium: without it, Spotify's API stops answering, although buttons already matched keep working.
2. Tick only **Web API**. Spotify requires a redirect URI, and the play buttons don't use it; register the two that `add-spotify-followed-artists` will need: `https://newenglandmusic.onrender.com/spotify/callback` and `http://127.0.0.1:8001/spotify/callback`.
3. From the app's **Settings**, copy the Client ID and the client secret into `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET`: locally in `.env`, and on Render on the web service, then run a blueprint sync so the cron jobs get them too.
4. Run `match_spotify_artists --dry-run --limit 50` to check the matches, then a full run.

**How matching works.** `match_spotify_artists` reads the artist names from each upcoming approved music event's title and artists text (`core/artist_names.py`).
- **Signing in:** it signs in to Spotify as the app (the Client Credentials flow), so no visitor signs in, and development mode's 5-user cap doesn't apply.
- **When a name is linked:** only when exactly one Spotify artist has the same name, ignoring case, accents, punctuation and a leading "The". Names shared by several artists are marked ambiguous, and names with no match are marked not found, so neither is searched again for 30 days.

**What's stored.** Spotify's terms forbid keeping a database of its content.
- **What's kept:** `SpotifyArtistLink` keeps only each name (normalized), its status, the Spotify artist ID, who set it, and when.
- **Re-checking:** automatic matches are searched again after 30 days.
- **Deleting:** a link is deleted once no upcoming event has named the artist for 30 days.

**Correcting a match.** At `/admin/core/spotifyartistlink/`:
- **Fixing or adding a match:** paste the artist's Spotify link (Share > Copy link to artist). This also works for a name the command hasn't seen, by adding a link.
- **Hiding a button:** tick **No Spotify artist**, or use the action of the same name.
- **Finding matches to review:** filter by source "Automatic". That's where a local band sharing its name with a different Spotify artist would show up.
- **Effects:** an editor's choice is never searched again or overwritten, and saving it re-renders that artist's upcoming events.

**Terms.** The player is Spotify's own widget, shown as Spotify makes it. Nothing loads from Spotify until a visitor clicks, so a page view sets no Spotify cookies. The Widget Terms bar using the player for commercial purposes, which this site doesn't do.

## Apple Music play buttons

Next to each Spotify button, an Apple Music button opens Apple's player for the artist's most popular song: the first of the Apple Music API's top songs, which Apple documents as ordered by popularity. Under the player, a "More by <artist> on Apple Music" link goes to the artist's page.
- **Why a song:** Apple's artist player exists, but plays nothing for visitors who aren't signed in to Apple Music, which is most visitors (tested 2026-10-27). The song player plays a 30-second preview for everyone, and full songs for subscribers who are signed in.
- **Without JavaScript,** the button is a link to the artist's page on Apple Music.
- **Signing in inside the player doesn't stick** (tested 2026-10-27 in Chrome and Safari, locally and on the live site, with and without the frame's sandbox). Apple's sign-in popup signs the visitor in, but the player in our page stays signed out: browsers keep a third-party frame's cookies apart, and Apple's player doesn't request storage access. Safari also opens Apple's popup at a size Apple sets, which can't be resized. So everyone gets the 30-second preview, and full songs through "View in Apple Music" or "More by … on Apple Music", which open Apple Music where the visitor is already signed in. A visitor can make it work for themselves by allowing third-party cookies for `[*.]apple.com` in their browser.

**Setting up the MusicKit key** (needs the Apple Developer Program membership):
1. At [developer.apple.com/account](https://developer.apple.com/account), under **Certificates, Identifiers & Profiles > Identifiers**, add a **Media ID**.
2. Under **Keys**, add a key with **Media Services (MusicKit, ShazamKit, Apple Music Feed)** enabled, configured with that Media ID. Download its `.p8` file: Apple allows this only once. Note the key's **Key ID**, and your **Team ID** from the **Membership** page.
3. Set `APPLE_MUSIC_TEAM_ID`, `APPLE_MUSIC_KEY_ID` and `APPLE_MUSIC_PRIVATE_KEY` (the `.p8` file's whole text) locally in `.env`, and on Render on the web service, then run a blueprint sync so the daily job gets them too. In `.env`, write the key's newlines as `\n` on one line. Then delete the downloaded file, or keep it somewhere safe outside the repo.
4. Run `match_apple_music_artists --dry-run --limit 30`, and check a few matches and their top songs.
5. Run it for real, and review the automatic matches at `/admin/core/applemusicartistlink/`.
6. Set `APPLE_MUSIC_PREVIEWS` to `true` on the web service and in `.env`, then run `resave_all_events` so the stored event pages get their buttons.

**What's stored:** for each name, only the Apple Music artist ID, its top song's ID and that song's album ID, with the same 30-day refresh and expiry as the Spotify links. An editor's artist is never changed, but its top song is refreshed. The site signs its own short-lived developer tokens from the key, on the server, so the key never reaches a browser. If the key leaks, revoke it under **Keys** and make a new one.

**Correcting a match** works as it does for Spotify: paste the artist's Apple Music page link, or tick **No Apple Music artist**. A pasted link looks up its top song at once.

**Still to settle before going public:** whether Apple's terms for promotional use of its content cover a concert listing.

## YouTube play buttons

Next to the Spotify and Apple Music buttons, a YouTube button opens YouTube's own player, from `youtube-nocookie.com`.
- **Who gets a button:** an artist gets one only when the match is certain. They must already be matched on Spotify or Apple Music, and one of these must tie them to the YouTube channel or video:
  - a Wikidata or MusicBrainz entry that links their Spotify or Apple ID to the channel;
  - the most-played track on their Last.fm page, on their own channel or their "<artist> - Topic" channel, with the same song (and, for a Topic video, the same album).

  The song never comes from Apple Music or Spotify. Apple's developer license (§3.3.6 D) allows MusicKit calls only "for purposes … facilitating access to Your end users' Apple Music subscriptions", and forbids using its "music-related text … separately from music playback". Spotify allows its metadata to be used only with its content. Song matches made before 2026-10-28 used Apple's top songs; a migration marked them (`song_source` "apple"), and the next run matches them again with the Last.fm track.
- **What it plays:**
  - the confirmed song's video;
  - or, for a channel found through Wikidata or MusicBrainz, the channel's uploads.
- **Without JavaScript,** the button is a link to the video or the channel on YouTube.

**Which Google Cloud APIs to enable:** only **YouTube Data API v3**. `match_youtube_artists` uses it to search for videos and to check channels and videos. It's free up to 10,000 quota units a day, and nothing is charged without billing turned on. Leave these off:
- **YouTube Embedded Player API:** the player is a plain iframe, which needs no API or key.
- **YouTube oEmbed API:** we don't fetch embed codes.
- **YouTube Analytics API and YouTube Reporting API:** these are for a channel owner's own statistics.

**Setting up the key:**
1. In the Google Cloud project, under **APIs & Services > Library**, enable **YouTube Data API v3**.
2. Under **Credentials**, create an API key. Under **API restrictions**, restrict it to YouTube Data API v3. It's used only from the server, so set **Application restrictions** to None, or to Render's outbound IP addresses. Don't choose **Websites**: a server sends no referrer, so Google refuses every request with 403 "Requests from referer <empty> are blocked" (seen 2026-10-28), and `match_youtube_artists` stops with an error.
3. Set `YOUTUBE_API_KEY` locally in `.env`, and on Render on the web service, then run a blueprint sync so the daily job gets it too. The client sends the key in the `X-goog-api-key` header, never in a URL.
4. Run `match_youtube_artists --dry-run --limit 10`, and check each proposed match on YouTube.
5. Run it for real, and review the matches at `/admin/core/youtubeartistlink/`.
6. Set `YOUTUBE_PREVIEWS` to `true` on the web service and in `.env`, then run `resave_all_events` so the stored event pages get their buttons.

**Quota:** a song search with its video check costs 101 units, so the daily step makes at most 90 searches (`--limit 90`). A Wikidata or MusicBrainz match costs 1 unit to check its channel, and so does each 30-day re-check. When the quota runs out, the run stops, keeps what it found, and the next morning's run carries on.

**What's stored:** for each name, only the YouTube channel ID and video ID, and which evidence matched them. YouTube's Developer Policies require stored data to be refreshed or deleted within 30 days, so every match is re-checked after 30 days. A video that's gone, or can no longer be embedded, loses its button. Links expire like the Spotify ones.

**Correcting a match:** paste a channel URL (`https://www.youtube.com/channel/UC…`), or a video URL (`watch?v=…` or `youtu.be/…`), or tick **No YouTube**. An editor's match shows its button even for an artist not matched on Spotify or Apple Music.

**The terms:**
- YouTube's Developer Policies require a privacy policy that says the site uses YouTube API Services and links to Google's Privacy Policy, and a link to YouTube's Terms of Service. `/privacy` does this, and every page's footer links to it.
- The Required Minimum Functionality rules forbid changing the player or putting anything over it, and require it to be at least 200 × 200 px. That's why custom-skin players such as csPlayer aren't used.

## Last.fm evidence

Last.fm is read behind the scenes, and nothing from it appears on the site.

**Shared names:** `resolve_artists_with_lastfm` settles names that several Spotify or Apple Music artists share, which the matching leaves "ambiguous". It reads the name's Last.fm page for its MusicBrainz ID, then MusicBrainz for that act's Spotify and Apple Music links. It matches the name to the linked artist only when MusicBrainz names the act as we do, links exactly one artist on that service, and the act is either:
- **local:** MusicBrainz's area, or the Last.fm bio, names a state or town where the site has venues;
- **dominant:** at least 100,000 Last.fm listeners, and a bio that doesn't say several acts share the name.

**How resolved links are kept:**
- **Marked "evidence":** the Spotify and Apple Music matching then treat them like an editor's link. They don't search for them or change their artist.
- **Re-checked monthly:** each one is checked again after 30 days, and set back to ambiguous if the evidence is gone.
- **Undo:** `resolve_artists_with_lastfm --revert` sets them all back. To review them, filter the links in the admin by source.

**YouTube songs:** `match_youtube_artists` searches YouTube for the most-played track on the name's Last.fm page, and checks its album, unless the page says several acts share the name (see "YouTube play buttons").

**Setting up the key:**
1. Create an API account at [last.fm/api/account/create](https://www.last.fm/api/account/create). Only the API key is used, not the secret.
2. Set `LASTFM_API_KEY` locally in `.env`, and on Render on the web service, then run a blueprint sync so the daily job gets it too.
3. Run `resolve_artists_with_lastfm --dry-run --limit 30`, and check the proposed matches.

Last.fm takes the key only as a URL parameter, so the client never prints or logs a request URL.

**The terms (last.fm/api/tos):**
- non-commercial use only;
- Last.fm credited, with a link;
- written approval for public pages that use the API;
- at most 100 MB of its data held at any time.

Nothing from Last.fm is displayed or stored, but its data decides which buttons appear, so ask before going public (see the launch checklist).

## Distances and towns

A visitor can give a ZIP code or town, or press "Use my location". Each event at a located venue then shows how far away it is, such as "(0.5 mi away)". Events stay in time order. The location is kept only in the visitor's `near` cookie, rounded to about 100 m.

Once a metro area is chosen, the filter also offers a multi-select of the metro's towns that have venues: `?metro=…&town=Somerville, MA&town=Cambridge, MA`. Calendar feeds take the same `town` values. A metro with only one town (Downtown & Central Boston is all Boston) skips the towns and offers that town's neighborhoods.

## Areas

The regions, states and metro areas are defined in `core/geo_areas.py`, and every migrate (so every deploy) makes the stored areas match it. The filter offers State and Metro Area menus; a `region` in a link or feed still applies.

- **Massachusetts's sub-regions:** 28, in seven groups that head the Metro Area options. Each venue is in exactly one: the sub-region listing its town; for Boston, the one listing its neighborhood; otherwise its county's default (`default_counties`).
- **Changing an area:** edit its entry in `core/geo_areas.py` (add a town to `cities`, say), run the tests, and deploy. Keep an area's `key`; a new label changes its address.
- **Checking the placement:** `python manage.py report_massachusetts_regions` counts each sub-region's venues and lists those only a county default placed, so the editors can add their towns where the default is wrong.
- **Old addresses:** the metros Massachusetts had before (`ma-boston-metro-region`, `ma-cape-cod` and the rest, listed in `OLD_METRO_SLUGS`) now show all of Massachusetts, in links, saved filters and calendar feeds. `ma-north-shore` is the new North Shore's address.

**Loading the ZIP and town data:**
- **What:** the Census Bureau's Gazetteer files (public domain): ZIP Code Tabulation Areas, county subdivisions (New England's towns) and places.
- **When:** once at setup, then once a year when the Census publishes the next year's files. Run `python manage.py load_census_gazetteer --year 2026`, about 100,000 rows.
- **Before it's loaded:** the location form stays hidden until the table has rows.

PO-box-only ZIP codes aren't in the Census' ZIP areas, so the form suggests typing the town instead.

The distances use the same venue coordinates as the day maps' pins, so the open Google Places question in the launch checklist covers them too.

## Neighborhoods

Events at city venues show their neighborhood, such as "Boston (West End), MA", and once a town is chosen in the filter, visitors can narrow it to some of its neighborhoods.

**Where they come from:** `lookup_venue_neighborhoods` searches OpenStreetMap's Nominatim for each venue by its own name, town and state. It accepts a result only when the name and town match, and takes the familiar neighborhood name from its address ("suburb" or "quarter" first, skipping historic districts, boroughs and counties). Where OpenStreetMap marks neighborhoods only as points, as in New York and DC, it asks Overpass for the nearest one. No Google data is sent: the venue's location is OpenStreetMap's own.

**Running it:** the weekly job looks up venues never looked up, or looked up over a year ago, up to 300 a run. No key is needed; requests carry the contact user agent (`API_CONTACT_EMAIL`). Overpass's public servers are often busy, so a venue that needs it is retried, then left for the next week.

**Correcting one:** in the venue admin's "Neighborhood" section, type a neighborhood, or tick "no neighborhood". Lookups keep an editor's choice. Filter the list by "neighborhood source" to review them.

**The credit:** OpenStreetMap's data is ODbL, which asks for "© OpenStreetMap contributors", linked to its copyright page. It's in every page's footer, and on `/privacy`.

## SeatGeek events

SeatGeek's API fills in venues whose ticketing pages (Etix, AXS and others) refuse our crawler, and that neither Ticketmaster nor Eventbrite reaches. On 2026-10-29 it covered 21 such venues with upcoming concerts (`logs/measure_api_coverage-seatgeek-2026-10-29.log`).

- **Getting a client ID.** SeatGeek approves developer accounts by hand (it took three days in October 2026). Then register an app at seatgeek.com/account/develop, which needs a SeatGeek.com account, and set `SEATGEEK_CLIENT_ID`. The client sends it by HTTP Basic Auth, never in a URL.
- **What it gives.** Event details only: no ticket listings, no prices and no images (SeatGeek's email of 2026-10-29). Only concerts and music festivals are imported.
- **Links.** SeatGeek resells tickets, so the site never links to it; the SeatGeek page is kept only as the event's source URL, which only admins see (the event's admin page shows it, and the event list filters by source). SeatGeek's API never says where a show is sold, so each run reads the venue's own events page and homepage once each, obeying robots.txt, and a SeatGeek event links to:
  1. **the show's own page** on Etix or AXS, when exactly one show link there matches its title or headliner (about 15 of the 24 SeatGeek-only venues link their shows this way);
  2. else the venue's **ticket page** (the venue's admin page, "Event sources"): its list of shows on Etix or AXS. When blank, it's filled in from the one Etix or AXS venue link on the venue's site, such as `etix.com/ticket/v/677`. A ticket page that's already set is never changed automatically, so an editor can set or correct one, or clear it to have it found again;
  3. else the venue's website.

  Only the venue's own site is read, never Etix or AXS. A site that can't be read is a note in the report, not a problem.
- **JSON-LD.** SeatGeek replaces a venue's JSON-LD only in a run where it has more concerts than the JSON-LD found upcoming events, since some venues' JSON-LD is a single show's page (Town Ballroom: 1 against 14). Venues with good JSON-LD keep it, with its prices and descriptions (Ardmore Music Hall: 47 against 22). The report gives both counts.
- **Linking venues.** Run `match_seatgeek_venues --dry-run`, then without `--dry-run`. Venues it can't link with certainty are listed with their candidates; set the SeatGeek venue ID on the venue's admin page by hand. Matching is by name and distance, as for Ticketmaster.
- **Precedence.** A venue is fetched from one API only: Ticketmaster, then Eventbrite, then SeatGeek. Like Eventbrite, SeatGeek replaces a venue's ticketing pages and AI extraction, but not its iCal feed, and its JSON-LD only as above.
- **Affiliate program.** SeatGeek's partner program would add an `aid` to its links. Held off on 2026-10-29, and moot while the site doesn't link to SeatGeek.

## Artists and bands

`Artist` (a person or solo act) and `Band` records, with memberships, are admin-only for now, at `/admin/core/artist/` and `/admin/core/band/`: nothing is shown to visitors, and events still name artists by text. Neither command runs on a schedule.

**Importing.** Make a CSV file, or a Google Sheet tab, with this header row:

```
Act_ID,Name,Kind,Members,Town,State,Website,Bandcamp,Instagram,YouTube,MusicBrainz_ID,Notes
```

- `Act_ID` (required, such as A0001) keys the row, so never change it.
- `Kind` is `artist` or `band`.
- A band's `Members` are separated by semicolons, each with an optional role in parentheses: `Jonah Furman (bass, vocals); Aaron Mendelsohn (guitar)`.
- `State` is a two-letter code; `Bandcamp` must be a `bandcamp.com` page; `MusicBrainz_ID`, if known, saves a search.

```sh
venv/bin/python manage.py import_artists --csv acts.csv --dry-run
venv/bin/python manage.py import_artists --sheet <sheet id> --tab "Acts"
```

**Importing a curated list** (Sooz's Oh Hello Boston tabs, or the next editor's list), in its own columns (`Artist`, `City`, `State` as a name or code, `Website`, `Bandcamp`, `Instagram`, `YouTube`, `Kind`, `MusicBrainz ID`):

```sh
venv/bin/python manage.py import_act_list --source ohb --sheet 1a6D3uMv5U_yoA02K0YCh9BpsnkZHquP2xBD2BkgwGRk --tab "In Rotation" --tab "2026 backlog" --dry-run
venv/bin/python manage.py enrich_artists_from_musicbrainz
```

Add a new list's key and label to `core/act_sources.py` first. Rows naming the same act, on one tab or across tabs, become one act (the first tab winning where they differ). MusicBrainz decides each act's kind; an act already on the site is found and marked with the source, never duplicated. Every act on the list becomes a record, and one MusicBrainz can't settle cleanly (not found, several, a different name, placed outside the states the site has venues in) is **held for review**: it has no public page and no event links until an editor selects it under **Needs review** in the band or artist admin and runs **Mark ready**, which also links the events that name it. Filter the admin by **source** to see a list's acts. The run ends by linking approved events to the live acts.

A sheet is read like the venue sheet: with `gog` locally, and with the service account on Render (share the sheet with its email). The import never deletes a record or a membership, and never overwrites a field an editor changed or MusicBrainz filled in.

**Enriching from MusicBrainz.**

```sh
venv/bin/python manage.py enrich_artists_from_musicbrainz --limit 20 --dry-run
```

It finds each record's MusicBrainz artist and stores its ID, type, country, area, dates, genres, links (official site, Bandcamp, Wikidata, Discogs) and a band's members. It accepts a search only for an exact name of the right kind; a name several acts share needs evidence (a covered state, or Last.fm's page naming the MusicBrainz ID), else it's marked "ambiguous". About 2 seconds a record, at MusicBrainz's one request a second. In the admin, set a record's MusicBrainz ID by hand to settle it (later runs keep it), or use "Clear MusicBrainz match" to search again.

**Introductions.** Enrichment also keeps MusicBrainz's short disambiguation note ("Boston indie rock band"), and, for an act MusicBrainz links to Wikidata, the opening paragraph of its English Wikipedia article (two more requests: Wikidata for the article's title, Wikipedia's summary for its text). It's accepted only when it's an ordinary article of that Wikidata item, and a later run that finds no article removes it. Most small local acts have none.

**From the events' Artists column.** `import_artists_from_events` makes records from the names approved events give, and links the events to them:

```sh
venv/bin/python manage.py import_artists_from_events --limit 50 --dry-run
venv/bin/python manage.py import_artists_from_events
venv/bin/python manage.py enrich_artists_from_musicbrainz
```

Each name is searched on MusicBrainz as a person and as a group; one that's exactly one kind becomes that record with its MusicBrainz ID, and the enrichment fills in the rest. Every other name (both kinds, several with no evidence, or not on MusicBrainz) is written to `logs/artists-from-events-review-<date>.csv` instead, in the import layout with `Act_ID` and `Kind` blank: fill those in and run `import_artists --csv` with it, then this command again to link the events. Names already a record, and placeholders, are skipped, most-named first; about two searches a name.

**Event performers.** An event's page in the admin lists its artists and bands in billing order, under "performers". They're linked from the Artists text, by this command and by `fetch_events` for each event it saves, when exactly one artist or band has the name. Add, remove or reorder them there; what an editor adds stays. A link from the text comes back while its name is in the text, so take the name out to unlink it. The text itself stays, and nothing visitors see reads the performers yet.

**Band and artist pages.** Every band has a public page at `/bands/<slug>` and every artist at `/artists/<slug>` (the slug is made from the name; a clash gets `-2`). The page is an index card: the name on a purple tab, the next show under it, then members or bands, links (website, Bandcamp, Instagram, YouTube), a photo, the bio and every upcoming show. Only what an act has is drawn; a page missing a photo, bio or links invites the act to email them to `API_CONTACT_EMAIL`. Every live act's page is open to search engines and listed in the sitemap, with or without a show; held acts have no page. On the calendar, a performer's name in a listing links to its page.

**The index and search.** `/bands` lists every live band and artist A to Z, set like a book's index in pages of 40 with guide words, under letters ("#" for digits and symbols; a leading "The" is ignored), with each act's kind, town and next show; `/artists` redirects there. Its rendered page is kept in each web process's memory for 10 minutes (`ACT_INDEX_CACHE_SECONDS`), as rendering its ~3,750 entries took about a second; an act added, edited or marked inactive shows there within that time, and the next shows' dates roll over at midnight. Migration 0102 adds it to the header and footer menus as "Bands & artists" (edit or hide it under Menu items in the admin). Search (`/?s=`) lists matching bands and artists (with each one's next show), then venues, then the shows it finds (upcoming first, then past ones, as compact rows with their icons, matching words anywhere or part of a title or the artists), then pages. Names match ignoring case, accents and punctuation, and held acts and inactive venues are never listed. A venue links to a search for its shows until venues have pages. As you type two or more letters, the search box suggests up to five bands and artists, five venues and five upcoming shows from `/search/suggest`, each tagged with its kind. It uses GOV.UK's [accessible-autocomplete](https://github.com/alphagov/accessible-autocomplete) 3.0.2 (MIT), kept in `core/static/core/vendor/` with its licence rather than loaded from a CDN. Without JavaScript the box is the plain search form.

**Discover bands.** `/discover` is a swipeable deck of cards, one for each live band or artist with an upcoming approved, uncancelled show and something to play (a YouTube, Apple Music or Spotify match; acts with none are left out, and cards show no photo), ordered by each act's next show, soonest first, with a random order only among acts playing the same New York day (so it is never cached). It takes the listing's Region, State and Metro Area filters and the same `geo_filter` cookie (a bare `/discover` redirects to the remembered filter), and a card and its picker list only the shows in the chosen areas. Swiping left, the Skip button or the left arrow passes an act and stores nothing; swiping right, Add or the right arrow opens a picker of the act's shows, and Save writes them into the same `saved_shows` cookie as the listings. The top card alone loads a player (YouTube, else Apple Music, else Spotify) from the links the listings use and the same switches, and the card's buttons run YouTube, Apple Music, Spotify. The first card waits for a Start press, laid over its video's thumbnail (an image request to YouTube's image address, for the top card only) or a plain box; after that each top card's player is loaded by the visitor's swipe, button or key, with YouTube's `autoplay=1`, while Apple Music and Spotify load ready, with their own play control (no Spotify iFrame API script). Nothing is called on the server. Without JavaScript the page is a list of cards, each with its shows and the save bookmark. **Deploy note:** migration 0103 adds a "Discover bands" item to the header and footer menus (edit or hide it under Menu items in the admin); no data command is needed.

- **Photos** come only from Wikimedia Commons under a free licence (public domain, CC0, CC BY or CC BY-SA), found through the act's Wikidata image. Only the file name, author, licence and licence link are kept; the page loads Commons' own thumbnail and credits it. To set one by hand, give the Commons file name and its credit in the venue admin's "Photo" section, and enrichment keeps it.
- **Instagram and YouTube** come from MusicBrainz's links, then Wikidata; an editor's link always stays.
- After deploying this, run `enrich_artists_from_musicbrainz --refresh` (photos and links for existing records, about two more requests each for those with a Wikidata item) and `resave_all_events` (the listings' performer links).

**What may be kept:**
- **Wikipedia:** its text is CC BY-SA 4.0. It's kept word for word, with the article's link and revision, and must be credited wherever it's shown: "From the Wikipedia article <link>, under CC BY-SA 4.0 <licence link>", as the admin does. Don't edit it, and don't keep the summary's images, which have their own licences.
- **MusicBrainz:** its core data (artists, areas, dates, relationships and URLs) is public domain (CC0). Its genre tags are supplementary data under CC BY-NC-SA: kept, admin-only, credited.
- **Last.fm:** nothing. Its answer only helps choose between MusicBrainz artists, as its terms require.
- **Wikimedia Commons photos:** only a freely licensed file's name and credit; the image stays on Commons and is credited wherever it's shown.
- **Bandcamp:** a link, and a player's album or track ID. It has no public API (only labels and merch partners get one), and its acceptable use policy forbids scraping, so the only thing requested from it is, by `find_bandcamp_embeds`, an act's own page and player, to read that ID (see "Bandcamp players"); never through a scraping service or a proxy.

### Bandcamp players

Acts with a Bandcamp page get a Bandcamp button beside the play buttons on listings, and a "Listen on Bandcamp" section on their page, which open Bandcamp's own embedded player only when pressed. The player needs a numeric album or track ID, which `find_bandcamp_embeds` reads from the act's page.

- **Run it:** `venv/bin/python manage.py find_bandcamp_embeds [--limit 100] [--refresh] [--dry-run]`, logged to `logs/find_bandcamp_embeds-YYYY-MM-DD.log`. Try `--limit 25 --dry-run` first. It isn't scheduled: Bandcamp answers requests from Render's servers with a "Client Challenge" page, which the command counts as blocked (three in a row stop it). On 2026-11-15 it was run from the owner's machine against a copy of production, and the 773 players it found were copied in; editors set players by hand in the admin for acts added since.
- **What is requested:** an act's Bandcamp page; its `/music` page when the front page shows no music tile; and Bandcamp's player page for up to three releases, to skip one that isn't available (a physical-only release). Up to five requests an act.
- **Pacing and politeness:** two seconds between requests, robots.txt obeyed (asked for once per host a run), the user agent `venue-db-event-check/1.0`, no proxy, no JavaScript, and a redirect off bandcamp.com is refused. Three acts in a row answered "blocked" (403, 406 or 429) stop the run.
- **When an act is looked up:** never looked up, or its address changed; a found player after a year; any other result after 90 days. Acts an editor set a player for or declined are skipped. A failed refresh keeps a found player and is listed on the run's page at `/admin/core/jobrun/`.
- **What is kept:** the kind, ID, status, time and the address it was read from; nothing else from the page.
- **Editors:** the admin's "Bandcamp player" section sets the kind and number by hand (from Bandcamp's Share / Embed screen), which shows at once and is never overwritten; clearing both lets the lookup fill it again. The "Declined" action turns the player off for an act that asks, and "Lift a Bandcamp decline" turns it back on. The status filter lists the acts by result.

### Link hubs

Small acts often keep all their links on one Linktree-style page. `read_artist_link_hubs` reads those pages and fills the links an artist's or band's record lacks. **It isn't scheduled:** the hubs' robots.txt forbids it, and the command obeys robots.txt wherever it runs, so on 2026-11-11 and 15 the weekly job read no page at all. Editors fill links by hand from a hub page meanwhile.

- **Where the address comes from:** a hub address in the record's website (the command copies it to the record's link-hub address, leaving the website alone), a link on a hub in MusicBrainz's URL relations (taken by enrichment), or an editor in the admin's "Link hub" section. Nothing searches for or guesses a hub page.
- **Which hubs:** the `HUBS` list in `core/link_hubs.py`: Linktree, Beacons, Bio.link, Lnk.Bio, Linkin.bio, Solo.to, Hoo.be, AllMyLinks, Campsite and Taplink. A hub whose links are built by JavaScript is marked address-only: its address is kept and its page is never requested, and the record's status says "unreadable".
- **What it takes:** a Bandcamp, Instagram or YouTube link recognised by its address, and a website only from a link the hub labels "website", "site", "homepage" or "official". A link for an empty field fills it, marked "link hub"; one that differs from the record's is saved as a finding, which an editor accepts or dismisses with the admin actions "Accept link-hub findings" and "Dismiss link-hub findings". The value an editor, the import, MusicBrainz or Wikidata set is never overwritten. A value the hub filled is replaced by a later read, by MusicBrainz or Wikidata, or by an import row or curated list.
- **Politeness:** robots.txt is obeyed (and asked for once per hub a run), the request carries the user agent `venue-db-event-check/1.0`, there is at most one request a second, no JavaScript runs, and a redirect off the hub's host isn't followed. The links found are never requested, so the link hub reader requests nothing from Bandcamp.
- **Problems:** a blocked, gone or failed page is listed by act on the run's page at `/admin/core/jobrun/`.

## Analytics

The site measures its own use with PostHog and GoatCounter, both in the browser only.

- **PostHog** (account `nate@stagehopper.app`, project 735651, US cloud) loads on every public page when `POSTHOG_PROJECT_TOKEN` (the project token, PostHog's public browser-side key) is set, sending to `POSTHOG_HOST` (`https://us.i.posthog.com`). It never loads in the admin. It records pageviews, autocaptured clicks, and these named events (`core/static/core/js/analytics.js`, called from the scripts that own each action):
  - `search` (`query`) and `search_suggestion_chosen` (`kind`, `query`);
  - `show_saved` / `show_unsaved` (`event_id`);
  - `preview_played` (`service`: spotify, apple_music or youtube);
  - `ticket_link_opened` (`event_id`), `show_added_to_calendar` (`how`: ics or google, `event_id`) and `calendar_feed_subscribed` (`how`), sent with the beacon so leaving the page doesn't lose them;
  - `deck_act_passed` and `deck_shows_saved` (`count`).
- **What it never gets:** names, email addresses, the location a visitor gives for distances (or the distances), form fields other than the search words, session recordings, surveys (`disable_surveys: true`: PostHog can run on-page surveys, switched off until we want one), or person profiles (`person_profiles: "identified_only"`, and nothing is ever identified). In the PostHog project's settings, keep "Discard client IP data" on and session replay off. Discarding IPs keeps the geography: PostHog's GeoIP transformation runs before the IP is dropped, so each event still has `$geoip_country_name`, `$geoip_subdivision_1_name` (the state) and `$geoip_city_name`, which show which parts of New England visitors come from. Its one first-party cookie recognises a returning browser; the privacy page says so and has a button that turns PostHog off in that browser (PostHog's own opt-out).
- **The PostHog wizard** (`npx @posthog/wizard`) set up a server-side integration (the Python SDK, OpenTelemetry log export, identifying logged-in users by email, LLM analytics on the AI extraction); it was reverted (commits `8cc9e9b` and its revert) because it sends what the site mustn't. Don't re-run it on this codebase without reviewing its diff.
- **The dashboard** "StageHopper: how the site is used" (seventeen charts: audience, search, acts, shows, the discovery deck) is defined in `core/analytics_dashboard.py`. To change a chart, edit it there and run `venv/bin/python manage.py sync_posthog_dashboard --dry-run`, then without `--dry-run`: it creates, updates or deletes only the charts it made (tagged `stagehopper-dashboard`, with a "chart key:" line), and deletes the wizard's empty dashboard. Changes made to those charts in PostHog are overwritten by the next run. It needs `POSTHOG_PERSONAL_API_KEY` in the local `.env`: a personal API key (PostHog → Settings → Personal API keys) scoped to project 735651 with insight and dashboard read and write only. Keep it out of Render and the scheduled jobs. `POSTHOG_PROJECT_ID` (735651) and `POSTHOG_APP_HOST` (`https://us.posthog.com`) have those defaults.
- **Two page events** feed it: `search_results_viewed` (`query`, and how many `acts`, `venues`, `upcoming` and `past` shows and `pages` matched, with their `total`; 0 for a search that found nothing) and `act_page_viewed` (`name`, `kind`, `has_upcoming_show`). The show events carry the show's `show` name (its title and artists as listed) beside its `event_id`.
- **GoatCounter** counts pages when `GOATCOUNTER_CODE` is set (`stagehopper`, for `https://stagehopper.goatcounter.com`), and sets no cookie.
- **Tests** never reach either service: they read the rendered html, and a browser test stubs `window.posthog` in the page (`core/tests/test_site_analytics_browser.py`).

## Calendar feeds

`/calendar.ics` is an iCalendar feed that people can subscribe to in Google Calendar, Apple Calendar or Outlook. It takes the listing's `region`, `state` and `metro` parameters (for example `/calendar.ics?state=vermont`), and with none it covers the whole Northeast. It never uses a visitor's remembered filter.
- **What's in it:** approved shows from the past week through the next 90 days, with cancelled ones marked cancelled. Each show keeps the same ID in every feed and download (`event-<id>@newenglandmusic`), so a calendar app's refresh updates shows instead of duplicating them. That ID doesn't depend on the site's address, so moving to a custom domain is safe.
- **Refreshing:** the feed asks apps to refresh every six hours. Apple honours that; Google refreshes on its own schedule, up to about a day.
- **Caching:** responses carry an `ETag` and `Cache-Control: public, max-age=3600`, and an unchanged feed answers 304.
- **Subscribing:** a "Subscribe to this calendar" panel under the area filter offers a `webcal://` link, a Google Calendar link and the plain URL, all built from `SITE_URL`. Apple Calendar fetches `webcal://` over HTTPS, so locally (plain HTTP) subscribe to the `http://localhost:8001/calendar.ics?...` address instead. Set `SITE_URL` to the public address once there's a custom domain, or the links keep pointing at the `onrender.com` one.

## What the site lists

The public site lists only events at venues in Massachusetts, Connecticut, Rhode Island, New Hampshire, Maine and Vermont, and offers only the regions, states and metro areas inside them. Events at other venues, and events with no venue, are hidden from the listings, search, calendar feeds, saved shows, act pages, the discover page and the sitemap, but nothing is deleted: the admin shows them under "All areas", and the artist matching still reads them. An event opened by its own link still works.

- **The admin opens on New England.** The event list, the review queue and the venue list leave out what's at a venue whose state is set to somewhere else; venues with no state and events with no venue stay in. The sidebar's "Area" filter has "All areas" for the rest, and choosing a Region, State or Metro shows that area wherever it is.
- **The daily fetch skips venues outside New England** (and inactive venues): on 2026-11-16 that took it from 568 venues to 435. A venue with no state is still fetched, and `fetch_events --sheet-ids` fetches any venue it names. Widening `NEW_ENGLAND_STATES` brings both back.

The states are one list, `NEW_ENGLAND_STATES` in `core/geo_filters.py`; widening the scope is a change to that list. A venue whose state is blank in the sheet is hidden too, so an editor should fix its state there.

## Saved shows and the event icons

Each event has a row of link icons below its text: calendar file, Google Calendar, map, share, and a bookmark to save the show. `/saved` lists a visitor's upcoming saved shows by date. Saved shows live only in the visitor's browser, in a `saved_shows` cookie of event IDs, so there are no accounts and nothing is stored on the server. The bookmark works without JavaScript too: it posts to `/saved/toggle/<id>`, which updates the cookie and goes back to the event.

The icon row is built when a page is rendered (`core/event_actions.py`), not stored with the event, so changing it needs no re-render. The stored HTML only holds a placeholder for it. After the deploy that introduced the placeholder (2026-10-27), run `resave_all_events` once on Render. Until then, stored events show no icon row.

## Event pages

Each approved event has its own page at `/event/<id>` (`core/views/event_page.py`): the date, the headliner and openers linked to their band and artist pages, the venue, price, ages and access, the ticket and venue links, the description and the play buttons. The address used to redirect into the month's listing, so every share link, calendar feed entry, weekly email and act page link now opens the page. An unapproved event's address answers 404; a past event's page stays, asks search engines not to index it, and says the show has passed.

A listing row has one link, its headline, to that page (the tix badge still goes straight to tickets); act names in a listing aren't links. `core/artist_names.billing` reads the headliner, openers and the title line for both. The listing is stored HTML, so **after deploying run `resave_all_events` on Render** (a one-off job; about 5,200 events, half a minute). Until it runs, old rows keep their old links.

## Venue pages

Each New England venue that isn't marked inactive has a page at `/venues/<slug>` (`core/views/venue_page.py`): its fact line, every upcoming approved show as "The bill", then "Playing here" for musicians and "Getting here" for fans. Venues elsewhere and inactive venues answer 404. The event page links its venue's name there, and the venue admin has "View on site".

`Venue.slug` was filled from each venue's name by the migration (the town added when two venues share a name) and is set when a venue is first saved. It never changes on a rename, so links keep working; an editor can change it in the admin, and the sheet import leaves it alone. No map is drawn: the location is text plus a link out to Google Maps, as the Google Places display terms aren't settled. Nothing to run after deploying beyond the migration.

## The venue list and the artist views

`/venues` (`core/views/venue_list.py`) lists every New England venue not marked inactive, A to Z (a leading "The" ignored), with its town, kind and size of room and genres. It narrows by place with the homepage's own form and remembered cookie (so a visitor's area is the same on both), by genre (a venue listing "ALL" matches every genre; the choices are the sheet's own genres, case folded), and, under "For artists", to venues marked as taking open bookings, whose entries then link to their artist views. Genre and open booking live only in the address. Migration 0111 adds "Venues" to the header and footer menus. The list is open to search engines; it isn't in the sitemap yet.

Each venue's artist view, `/venues/<slug>/booking` (`core/views/venue_booking.py`), says whether it takes open bookings, its booking type with a plain-words meaning (`BOOKING_MEANINGS`), how to apply (the booking link, else the website), the booking notes as the sheet has them, and open mic, size and genres. The fan page and the artist view share "For fans / For artists" tabs; booking details are only on the artist view. Artist views ask search engines not to index them. To keep a contact detail off the site, edit the venue's booking notes in the admin.

## Reading the sheet on a server

The sheet sync now runs only by hand, for a one-off import; venues are kept in the admin. Locally, `sync_venues_from_gsheets` reads the sheet with the `gog` CLI, which signs in to Google as you through a browser. A server can't do that, so there it reads the sheet with a **Google Cloud service account** instead. The account can only read, and only sheets shared with it, so the sheet stays private. Set it up once:

1. **Create the account.** In the Google Cloud console, pick or create a project and enable the **Google Sheets API** for it. Under **IAM & Admin > Service Accounts**, create a service account; it needs no roles.
2. **Create its key.** On the account's **Keys** tab, add a key of type **JSON**. A file downloads; keep it out of the repo.
3. **Share the sheet.** Share the venue sheet copy ("Northeastern US Music Venues - v3 (venue-db copy)") with the account's email address, which ends in `iam.gserviceaccount.com`, as a **Viewer**. Don't share the original sheet.
4. **Give Render the key.** In the web service's **Environment** settings, set `GOOGLE_SERVICE_ACCOUNT_JSON` to the whole contents of the JSON file, then delete the downloaded file.
5. **Check it.** In the service's **Shell** tab, run `python manage.py sync_venues_from_gsheets --dry-run`. It should report the venues with no errors. An error names the tab and what to fix, such as sharing the sheet with the account's email.

If the key ever leaks, delete it on the account's **Keys** tab and create a new one.


## The weekly email

Visitors sign up at `/digest` for one email a week of the next eight days' shows (the send day and the seven after) that match their choices (areas, a distance from a place, followed towns and venues). Signing up needs only an address, confirmed by a link and a Confirm button. Signing in later uses a 6-digit emailed code, never a password. Subscribers are not Django users.

- **Amazon SES sends it.** Mail goes through the SES region `us-east-2`, with `DEFAULT_FROM_EMAIL` as the sender and an IAM user's keys in `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. Set all three on the web service (it sends the confirmation and code emails) and the digest job copies them. Nothing is sent from the placeholder sender `webmaster@localhost`, or while `SITE_URL` is blank, localhost or not `https://`: the job logs why and fails.
- **What's set up in AWS (us-east-2):** the domain identity `stagehopper.app` (Easy DKIM, with a DMARC record at `p=none`, reports to `hello@stagehopper.app`, which Cloudflare Email Routing forwards to the owner); the IAM user `stagehopper-ses-sender`, allowed only SendRawEmail and SendEmail from `hello@stagehopper.app`, whose keys are the web service's `AWS_*` variables; and the configuration set `stagehopper`, the domain's default (so the code names none), which sends bounce, complaint and reject events to the SNS topic `stagehopper-ses-feedback`, emailing the owner. While the account is in the SES sandbox, mail reaches only verified addresses, and the sending user's policy covers every identity (SES checks the recipient's too) and the configuration set.
- **A bounced address is suppressed account-wide.** SES drops later mail to it silently; remove it with `aws sesv2 delete-suppressed-destination --email-address ...` once its mailbox works.
- **`SITE_URL` must be set on the web service before the job is enabled.** Render sets `RENDER_EXTERNAL_URL` only on the web service, so a job that copied a blank value would email dead links.
- **The command:** `python manage.py send_weekly_digests [--dry-run] [--limit N]`. It sends each confirmed, unpaused subscriber one email per week (the Monday on or before the send day, New York time), claims a subscriber before sending and releases the claim when the send fails, so a rerun the same week only retries failures. It sends nobody an empty email, and deletes sign-ups unconfirmed after 7 days and old sign-in codes. Try `--dry-run` first. Runs are listed at `/admin/core/jobrun/`; its logs name subscribers by id, never address. To test one subscriber's email without waiting for Thursday, run `python manage.py send_weekly_digests --to their@address` in the job's Shell (add `--dry-run` to preview): it sends only theirs, now, and doesn't count it as the week's, so Thursday's run still sends it. While SES is in its sandbox, the address must be verified in SES.
- **Rate limits:** at most 3 confirmation, already-subscribed or code emails an hour to one address, and 10 signup or sign-in requests an hour from one client, counted in `MailRequest` (deleted after a day). The client is the last `X-Forwarded-For` entry.
- **Before launch:**
  1. Verify the sender address or domain in SES, and take the SES account out of its sandbox (production access), or only verified addresses receive mail.
  2. Set up SPF, DKIM (SES's Easy DKIM) and DMARC for the sender's domain, aligned with the From address.
  3. Check SES's bounce and complaint rates in its console (SES suspends accounts with high rates). This version relies on SES's own suppression list; there is no bounce webhook.
  4. Deploy with the cron job suspended, run `send_weekly_digests --dry-run` from the job's shell, then enable the job.
  5. **Check the client address from two networks:** sign up once from each of two networks (a phone off wifi, and a computer) with different addresses, then in the shell compare `MailRequest.objects.filter(kind="request").values_list("client_hash", flat=True)`. The two hashes must differ. If they match, Render's proxy isn't adding the visitor's address as the last `X-Forwarded-For` entry, and the per-client limit would count everyone as one client; fix `client_address()` in `core/digest_tokens.py` before launch.
- **Privacy:** the privacy page says what is kept (the address, the choices, a "near a place" choice's rounded coordinates), that SES sends the email and that opens and clicks aren't tracked. Delete-account removes it all. The old `EmailSubscriber` addresses are never emailed.

## Pull request previews

Each pull request that changes code gets its own copy of the site, so a change can be looked at before it merges (openspec `preview-environments`). A preview runs the pull request's code, merged into `main` as it is that moment, on Google Cloud Run, on its own Neon branch of a cleaned copy of the live data. GitHub shows it as a deployment of the environment `preview-pr-<number>`, and intentable's bridge posts its address on the issue.

- **What makes them:** `.github/workflows/preview.yml`, on every pull request against `main` from a branch of this repository. `bin/preview` decides (`core/preview_plan.py`): pull requests from forks, Dependabot's, and ones that change only `openspec/` or `docs/` get none.
- **What a preview holds:** the live site's venues, acts, events and pages, as of last night. It has no subscribers, sign-in codes, mail requests, sessions, admin change log or live accounts, no submitter emails, and no job output. `core/preview_data.py` lists every table as copied, left out or cleaned, and the tests fail when a new table is on no list: add it there, with the migration.
- **What a preview can't do:** send email, call an outside API, count analytics, or run a scheduled job. Its player settings are placeholders that only switch the play buttons on. `/internal-api/db` answers 404, and every response asks search engines not to index it.
- **Signing in to a preview's admin:** as `preview-admin`, with the password Nate keeps. GitHub holds only its hash (`PREVIEW_ADMIN_PASSWORD_HASH`). To change it, make a new hash with Django's `make_password` and set the secret again; previews pick it up on their next deploy.
- **How long a preview lives:**
  - merging the pull request removes it;
  - an open pull request's preview is removed after 7 days without a push;
  - a pull request closed without merging keeps its preview until its slot is needed for an open one.

  At most 9 previews exist at once, since Neon's free plan allows 10 branches and the cleaned copy is one. With every slot held by an open pull request, a new one's check fails saying so.
- **Rebuilding one by hand:** Actions → Preview → Run workflow, with the pull request's number.
- **The nightly copy:** `.github/workflows/preview-base.yml`, at 08:30 UTC, runs `bin/preview-base`. It reads the live database as the role `preview_reader`, which can only read, into a Postgres on the job's own runner, cleans it there (`scrub_preview_data`), and loads the result into Neon's `base` branch in one transaction. Data that hasn't been cleaned never reaches Neon, and a failure leaves `base` as it was. The same workflow then sweeps old previews. Run it by hand from the Actions tab to refresh the data sooner.
- **Turning previews off:** disable the two workflows, then run "Preview base" by hand with "Remove every preview" ticked.

### The accounts

- **Google Cloud:** the project `stagehopper-previews` (Nate's account, checked 18 November 2026), holding nothing but previews.
  - Cloud Run and Artifact Registry are on, in `us-east1`. Images go to the registry `previews`, one tag for each pull request.
  - `preview-deployer` is the service account GitHub Actions acts as: `roles/run.admin` and `roles/artifactregistry.repoAdmin` on the project, and `roles/iam.serviceAccountUser` on `preview-runtime`.
  - `preview-runtime` is what each preview runs as. It has no roles.
  - GitHub Actions signs in without a key, through the workload identity pool `github` and its provider `newenglandmusic`, which accepts only this repository.
  - A budget of $10 a month on the project emails Nate. It doesn't stop anything.
- **Neon:** the project `stagehopper-previews` in an account used for nothing else, Postgres 17 in `aws-us-east-1`. `base` holds the cleaned copy, and each preview is a branch `pr-<number>` of it, on the smallest compute, which sleeps after 5 idle minutes.
- **The production database:** the role `preview_reader`, made on 18 November 2026:

  ```sql
  CREATE ROLE preview_reader LOGIN PASSWORD '<a long random password>';
  GRANT CONNECT ON DATABASE newenglandmusic TO preview_reader;
  GRANT USAGE ON SCHEMA public TO preview_reader;
  GRANT SELECT ON ALL TABLES IN SCHEMA public TO preview_reader;
  GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO preview_reader;
  ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO preview_reader;
  ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON SEQUENCES TO preview_reader;
  ```

  The copy refuses to run as a role that may write. To retire the role: `DROP OWNED BY preview_reader; DROP ROLE preview_reader;`.
- **GitHub secrets:**
  - `PREVIEW_SOURCE_DATABASE_URL`, the live database as `preview_reader`. It is a secret of the environment `preview-base`, whose only deployment branch is `main`, so a pull request's workflow can't read it.
  - `NEON_API_KEY` and `PREVIEW_ADMIN_PASSWORD_HASH`, repository secrets, which the pull request workflow uses. A pull request's code can read these two: they reach the Neon project and a preview's admin, never the live site.

### What it costs

Checked on the vendors' pages on 18 November 2026:
- **Cloud Run** bills a preview only while it serves a request, and its free monthly allowance (180,000 vCPU-seconds, 360,000 GiB-seconds, 2 million requests) covers ordinary reviewing. Each preview is capped at one instance. A preview kept busy all month, by a crawler for instance, could cost tens of dollars.
- **Neon's free plan:** 10 branches, 100 compute-hours a month shared by all previews, and 1 GB of storage. When the hours run out, previews' databases stop until the month ends.
- **Artifact Registry** bills stored images by the gigabyte, a few cents a month for a handful of previews. A preview's image is deleted with it.

## Launch checklist

- [ ] Postgres created, and `DATABASE_URL` set
- [ ] the required variables set, with `DJANGO_SETTINGS_MODULE=nycnoise.settings.prod` and a fresh secret key
- [ ] CI passes on `main`, and the Render build (static files) and pre-deploy (migrations) succeed
- [ ] the local database restored into Render's, and the site checked at its `onrender.com` address
- [ ] an admin user created: `python manage.py createsuperuser`
- [ ] the domain pointed at the host, and HTTPS working
- [ ] `ALLOWED_HOSTS` and `SITE_URL` match the domain
- [ ] the API keys restricted: Places to its API, YouTube to YouTube Data API v3, Protomaps to the domain
- [ ] Last.fm asked (partners@last.fm) whether using its data only as matching evidence, with nothing displayed, needs its written approval or a credit, under its non-commercial terms.
- [ ] YouTube's Developer Policies met: `/privacy` linked from every page. The policies also say users must agree to the privacy policy before using the site. Decide whether a footer link is enough for a public listing.
- [x] the scheduled jobs added (the sheet's service account set up first): running on Render since 2026-10-26
- [ ] Eventbrite's API terms checked for attribution and caching rules, since events imported from it are shown on the site
- [ ] SeatGeek's API terms checked for attribution and caching rules; its developer docs say nothing about them. The ticket pages of SeatGeek-linked venues checked, and filled in where the venue's site doesn't link one
- [ ] the weekly email set up (see "The weekly email"): sender verified in SES, SES out of its sandbox, SPF, DKIM and DMARC, `SITE_URL` set on the web service, and the client-address check from two networks done
- [ ] the first `fetch_events` run checked in `/admin/core/alleventproxy/` before events are approved
- [ ] **before announcing or sharing the site:** Google Places terms met. Until then, keep the site unshared. As of 2026-10-25 it was deployed but kept private for this reason.
  - **Stored content:** done. Only place IDs and coordinates are stored, and coordinates are refreshed or deleted within 30 days (see Google Places terms above). The daily `--refresh-stale` job has to be running for pins to stay exact.
  - **Maps and distances (still open):** "Places API results displayed on a map must be shown on a Google Map". The day maps use Protomaps. The options: switch the day maps to the Google Maps JavaScript API, which has its own cost; pin venues from a geocoder whose results may be stored (US Census or OpenStreetMap) and use Places only for matching and the MAP link; or get a reading of the terms that allows the current maps. Each is a separate change.
