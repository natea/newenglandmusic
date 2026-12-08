Issue: [#167 make a "friends of stagehopper" page on the site](https://github.com/natea/newenglandmusic/issues/167)

Issue: [#167 make a friends of stagehopper page on the site](https://github.com/natea/newenglandmusic/issues/167)

## 1. Confirm the text

- [ ] 1.1 Get Nate's confirmation or edits of the draft blurbs and web addresses in the design for The Burren, Beehive and Oh Hello Boston (design, open questions) before applying.

## 2. The page and its link

- [ ] 2.1 Add a data migration, following `0111_venues_menu_item.py`, that creates the public `StaticPage` at `friends-of-stagehopper` with the intro and three friends, and a footer-only "Friends" `MenuItem` linking to `/friends-of-stagehopper`; idempotent, never overwriting existing rows, with a reverse that removes only unchanged seeded rows. Number it when applying, depending on the latest core migration then.
- [ ] 2.2 Test the starting list and outbound links: the page returns 200 with the title, the three names linking out with `noopener` on the seeded content, and blurbs.
- [ ] 2.3 Test editor changes: adding text and saving shows it and updates search bits; making it not public gives 404 and drops it from the sitemap.
- [ ] 2.4 Test the migration functions directly: a second run makes no duplicates, an existing page or menu item is kept, and the reverse removes only unchanged seeded rows.
- [ ] 2.5 Test the footer link: any page's footer links to `/friends-of-stagehopper` and the header menu doesn't; requesting `/friends-of-stagehopper` follows the redirect to a 200.

## 3. Finish

- [ ] 3.1 Run the whole suite with the network blocked and verify every scenario in `specs/friends-page/spec.md` has a passing test.
- [ ] 3.2 Note the page and its admin editing in `PRODUCTION.md` if it lists the site's pages, and verify `makemigrations --check` is clean.
