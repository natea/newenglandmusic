## ADDED Requirements

### Requirement: A Friends of StageHopper page
The site SHALL have a public page at `/friends-of-stagehopper/` titled "Friends of StageHopper", listing organizations and initiatives the site likes and supports. Each friend SHALL show its name as a link to its own site, and a short blurb. The page SHALL start with The Burren, Beehive and Oh Hello Boston.

#### Scenario: The starting list
- **WHEN** a visitor opens `/friends-of-stagehopper/` on a freshly migrated site
- **THEN** the page is titled "Friends of StageHopper" and lists The Burren, Beehive and Oh Hello Boston, each name linking to that friend's own site and followed by a blurb

#### Scenario: Outbound links
- **WHEN** the freshly seeded page is shown
- **THEN** each friend's link points to an external address and carries `rel="noopener"`

### Requirement: Editors change the list in the admin
The page SHALL be an ordinary editor-written static page, so editors SHALL be able to add, remove, reorder and reword friends, or hide the page, in the admin without a code change. The seeding migration SHALL never overwrite an existing page or menu item.

#### Scenario: An editor adds a friend
- **WHEN** an editor adds a friend to the page's content in the admin and saves
- **THEN** the page shows it, and the site's search finds the new text

#### Scenario: An editor hides the page
- **WHEN** an editor makes the page not public
- **THEN** `/friends-of-stagehopper/` returns 404 and the sitemap omits it

#### Scenario: An existing page is kept
- **WHEN** the migration runs on a site that already has a page at `friends-of-stagehopper` or a menu item for it
- **THEN** that page and menu item are unchanged and no duplicate is made

### Requirement: A footer link to the page
Every page's footer SHALL link to the Friends page through a "Friends" menu item, which editors can rename, move or hide in the admin. It SHALL be a footer item and not a header item.

#### Scenario: The footer link
- **WHEN** a visitor opens any page
- **THEN** the footer has a "Friends" link to `/friends-of-stagehopper`, and the header menu doesn't

#### Scenario: Reversing the migration
- **WHEN** the migration is reversed with the seeded page unchanged
- **THEN** the seeded page and menu item are removed, and any other rows are left alone
