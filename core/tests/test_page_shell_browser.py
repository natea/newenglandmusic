"""
the shared header and the listing on a phone and from the keyboard, in a real browser
(site-layout: "The layout folds on smaller screens", "Keyboard and screen reader use"; saved-shows:
"Nothing saved"). needs the built stylesheet (core/test_runner.py builds it)
"""

from datetime import timedelta

from core.models import Event, Venue
from core.tests.browser import BrowserTestCase
from core.utils_datemath import beginning_of_day, get_current_new_york_datetime

PHONE = {"width": 390, "height": 844}
LINKS = ["Submit a show", "Saved", "Venues", "Bands"]


class PageShellBrowserTestCase(BrowserTestCase):
    def setUp(self):
        super().setUp()
        today = beginning_of_day(get_current_new_york_datetime())
        venue = Venue.objects.create(
            name="The Middle East Downstairs and Upstairs Rooms", city_town="Cambridge", state="MA",
            latitude=42.3633, longitude=-71.1013,
        )
        for days, title in ((0, "Brookelen"), (1, "A Very Long Headliner Name That Has To Wrap On A Phone")):
            Event.objects.create(
                title=title, artists="Leila Lamb, Husbands, Paper Lady, Kitchen", venue=venue,
                starttime=today + timedelta(days=days, hours=23), price="$15",
                ticket_hyperlink="https://tickets.example/1",
            )

    def phone_page(self, path="/"):
        context = self.browser.new_context(viewport=PHONE)
        self.addCleanup(context.close)
        context.route("**/*", self.only_the_test_server)
        _, page = self.open_page(path, context=context)
        return page

    def scrolls_sideways(self, page):
        return page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")

    def test_a_phone(self):
        page = self.phone_page()
        self.assertFalse(self.scrolls_sideways(page))
        # the four links show icons alone, and a screen reader still names each
        for name in LINKS:
            link = page.locator("header").get_by_role("link", name=name, exact=True)
            self.assertTrue(link.is_visible(), name)
            self.assertLess(link.bounding_box()["width"], 48, name)
        # the search box takes a row of its own, under the name and the links
        name_box = page.locator("header .site-name").bounding_box()
        search_box = page.locator("header .site-search").bounding_box()
        self.assertGreaterEqual(search_box["y"], name_box["y"] + name_box["height"])
        # the rail is closed behind "Filters"; the week strip scrolls within itself
        self.assertFalse(page.evaluate("() => document.querySelector('details[data-rail]').open"))
        self.assertTrue(page.locator("details[data-rail] > summary").is_visible())
        strip = page.locator("nav.week-strip")
        self.assertIn(strip.evaluate("e => getComputedStyle(e).overflowX"), ("auto", "scroll"))

    def test_a_row_stacks_on_a_phone(self):
        page = self.phone_page()
        row = page.locator(".event").first
        time, venue, ticket = (row.locator(part).bounding_box() for part in (".event-time", ".event-venue", ".event-ticket"))
        self.assertLess(time["y"], venue["y"])
        self.assertLess(venue["y"], ticket["y"])

    def test_opening_the_filters(self):
        page = self.phone_page()
        page.click("details[data-rail] > summary")
        self.assertTrue(page.locator('form.geoFilter select[name="state"], .location-rail').first.is_visible())
        self.assertFalse(self.scrolls_sideways(page))

    def test_a_months_page_on_a_phone(self):
        month = beginning_of_day(get_current_new_york_datetime())
        page = self.phone_page(f"/{month:%Y-%m}/")
        self.assertEqual(page.locator("nav.week-strip").count(), 0)
        self.assertFalse(self.scrolls_sideways(page))

    def test_other_pages_on_a_phone(self):
        for path in ("/privacy", "/submit-event", "/digest", "/saved"):
            with self.subTest(path=path):
                self.assertFalse(self.scrolls_sideways(self.phone_page(path)), path)

    def test_nothing_saved(self):
        _, page = self.open_page("/")
        link = page.locator("header a.saved-link")
        self.assertEqual(link.get_attribute("aria-label"), "Saved")
        self.assertFalse(link.locator(".saved-count").is_visible())

    def test_tabbing_through_the_header(self):
        _, page = self.open_page("/")
        reached = []
        for _ in range(6):
            page.keyboard.press("Tab")
            reached.append(page.evaluate(
                """() => {
                  const e = document.activeElement;
                  const style = getComputedStyle(e);
                  return {
                    name: e.getAttribute('aria-label') || e.innerText.trim(),
                    mark: style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0,
                  };
                }"""
            ))
        self.assertEqual(
            [r["name"] for r in reached],
            ["StageHopper", "Search bands, artists, venues and shows", *LINKS],
        )
        for r in reached:
            self.assertTrue(r["mark"], r["name"])
