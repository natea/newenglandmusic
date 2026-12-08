Issue: [#167 make a friends of stagehopper page on the site](https://github.com/natea/newenglandmusic/issues/167)

## Context

`StaticPage` (`core/models.py`) holds an editor-written page: `url_path`, `title`, rich-text `content` and `is_public`. `core/views/static_page.py` renders it with `core/static_page.html` at `/<url_path>/`; saving it refreshes its search bits, and `core/sitemap.py` lists public pages. `MenuItem` rows feed the header, the burger menu and the footer (`core/templates/core/base.html`); `0111_venues_menu_item.py` shows how a migration adds one idempotently so production gets it on deploy.

## Goals / Non-Goals

**Goals:** a page of friends with name, link and blurb, editable by editors, linked from the footer, live on deploy with three friends.

**Non-Goals:** logos, grouping under headings (the thread chose name, link and blurb only), a dedicated model or admin screen for friends, header placement.

## Decisions

- **Reuse `StaticPage`, not a new `Friend` model.** The thread wants editors to change the list in the admin, and the rich-text editor already allows that. A model would add a schema change, a view, a template and admin code for three entries. If the list grows or needs ordering, filtering or logos, a model can replace the page later.
- **Content shape:** the page's HTML is a short intro sentence, then a list in which each friend is a linked name followed by its blurb, with `rel="noopener"` on the outbound links.
- **URL:** `url_path` is `friends-of-stagehopper`, so the page is at `/friends-of-stagehopper/`. The migration must not collide with an existing path.
- **Footer only.** `show_in_footer` true, `show_in_header` false, so the burger menu (which lists all items) also shows it but the crowded header doesn't. Named "Friends".
- **Migration is idempotent and never overwrites.** If a page at that path or a menu item with that URL already exists (an editor made one first), it does nothing. Reverse deletes only the rows it created, matched by path and URL and, for the page, only if its content is unchanged from the seed.
- **Drafted text (unconfirmed, for Nate to adjust):** one sentence each, linking to the friend's own site. The web addresses are best guesses and must be checked before apply. Intro: "Organizations and initiatives we love and want to support."
  - **The Burren** (`https://www.burren.com`): "The Somerville music pub that has hosted live Irish and local music for years."
  - **Beehive** (`https://www.beehiveboston.com`): "A South End Boston restaurant and club with live music most nights."
  - **Oh Hello Boston** (`https://www.ohhelloboston.com`): "A radio show and playlist featuring the best of local New England music."
  - Assumptions to check: that The Burren is in Somerville (it is in the venue database) and that Beehive is in Boston's South End; the site holds neither fact for Beehive beyond its listings. The blurbs are written from general knowledge, not from site data.
- **Seed is compared exactly.** The seed HTML is a module constant; the reverse removes the page only if its content equals it exactly. Any editor save that changes the HTML, even whitespace only, makes the reverse leave the page in place, which is the safe direction.
- **`rel="noopener"` on seeded content only.** The editor (TinyMCE) may rewrite or drop `rel` on the first save, so the spec promises it for the seeded page only; browsers imply it for new-tab links anyway.
- **Menu URL has no trailing slash,** like `/venues` in 0111, and works through Django's slash redirect to the page route.
- **Migration number:** set the dependency to the latest core migration at apply time, since other open changes may add migrations.

## Tests and mocks

Django `TestCase`s on the migration's effect and the served page. No outside service is called, so nothing is mocked and the suite stays clean with the network blocked. Tests run the migration's functions directly against an empty database and a database with existing rows, as other menu-item migrations are tested.

## Open Questions

- **Exact blurbs and links.** The thread gave names only. The drafts above and the web addresses are to be confirmed or reworded by Nate before apply; they are not settled.
- **Footer only, or header too?** Assumed footer only; the thread said "menu or footer".
- **Page title and intro.** "Friends of StageHopper" with a one-sentence intro is assumed.
