Issue: [#167 make a "friends of stagehopper" page on the site](https://github.com/natea/newenglandmusic/issues/167)

Issue: [#167 make a friends of stagehopper page on the site](https://github.com/natea/newenglandmusic/issues/167)

## Why

StageHopper wants to point visitors to other organizations and initiatives it likes and wants to support. The site has no place for that. The thread chose three to start with, The Burren, Beehive and Oh Hello Boston, each with a name, a link and a short blurb.

## What Changes

- **A "Friends of StageHopper" page** at `/friends-of-stagehopper/`, listing each friend with its name, a link to its own site and a short blurb. It starts with The Burren, Beehive and Oh Hello Boston.
- **Editable in the admin.** The page is one of the site's existing editor-written pages (`StaticPage`), so editors add, remove, reorder or reword friends in the admin with no code change. A data migration creates the page with the three friends, so production gets it on deploy.
- **A "Friends" footer link.** A footer-only menu item (`MenuItem`) links to the page, also created by the migration; editors can move, rename or hide it in the admin.
- **Drafted text.** The design gives draft blurbs and web addresses for each friend, unconfirmed, for the owner to adjust (see its open questions).

## Capabilities

### New Capabilities
- `friends-page`: the Friends of StageHopper page, its starting list, and the footer link to it.

### Modified Capabilities
None. The page is ordinary static-page content; no existing spec describes static pages.

## Impact

- **Code:** one data migration (a `StaticPage` row and a `MenuItem` row, following `0111_venues_menu_item.py`, idempotent, with a reverse). No model, view, template or URL change: the existing static page view, template, search bits and sitemap entry already serve it.
- **No schema change, new data source, API or paid call.** The links are plain outbound links.
- **Screens:** none new. The page uses the existing static page layout, so no design sketch is needed.
