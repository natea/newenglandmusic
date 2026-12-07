from datetime import timedelta

from django.test import TestCase, override_settings

from core.models import Event, Venue
from core.tests.geo_fixture import load_geo_fixture
from core.tests.page_parts import header, one, select, text
from core.utils_datemath import beginning_of_day, get_current_new_york_datetime


@override_settings(SITE_NAME="StageHopper")
class IndexPageTestCase(TestCase):
    def test_index_page(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/index.html")
        self.assertEqual(text(one(response.content.decode(), "header .site-name")), "StageHopper")
        self.assertNotContains(response, "always incomplete")


class HeaderTestCase(TestCase):
    """site-layout: every page has the same header"""

    def test_the_headers_parts_in_order(self):
        for path in ("/", "/privacy", "/venues"):
            with self.subTest(path=path):
                top = header(self.client.get(path).content.decode())
                parts = [element for element in top.iter() if element.get("class") and (
                    "site-name" in element.get("class").split()
                    or "site-search" in element.get("class").split()
                    or "site-nav" in element.get("class").split()
                )]
                self.assertEqual([element.get("class").split()[0] for element in parts], ["site-name", "site-search", "site-nav"])

    def test_four_links_each_an_icon_over_its_label(self):
        nav = one(self.client.get("/").content.decode(), "header .site-nav")
        found = []
        for link in select(nav, "a"):
            # each an icon, hidden from screen readers, and a label kept for them below 640px
            self.assertEqual(len(select(link, 'svg[aria-hidden="true"]')), 1)
            label = [span for span in select(link, "span") if "max-sm:sr-only" in (span.get("class") or "")]
            found.append((link.get("href"), text(label[0])))
        self.assertEqual(
            found, [("/submit-event", "Submit a show"), ("/saved", "Saved"), ("/venues", "Venues"), ("/bands", "Bands")]
        )

    def test_no_burger_menu(self):
        html = self.client.get("/").content.decode()
        self.assertNotIn("burgerMenu", html)
        self.assertEqual(select(header(html), "details, button"), [])

    def test_the_search_box(self):
        search = one(self.client.get("/").content.decode(), "header form.site-search")
        self.assertEqual((search.get("action"), search.get("method")), ("/", "GET"))
        box = one(search, 'input[name="s"]')
        self.assertEqual(box.get("aria-label"), "Search bands, artists, venues and shows")
        self.assertIsNotNone(box.get("data-suggest"))


class OpensWithTodayTestCase(TestCase):
    """site-layout: the home page opens with today, and a week strip shows the next seven days"""

    def setUp(self):
        load_geo_fixture()
        self.today = beginning_of_day(get_current_new_york_datetime())
        self.boston = Venue.objects.create(name="Boston venue", state="MA", county="Suffolk", city_town="Boston")
        self.providence = Venue.objects.create(
            name="Providence venue", state="RI", county="Providence", city_town="Providence"
        )

    def show(self, days, venue, hour=21):
        return Event.objects.create(title="a show", starttime=self.today + timedelta(days=days, hours=hour), venue=venue)

    def strip(self, path="/"):
        html = self.client.get(path).content.decode()
        days = []
        for day in select(html, "nav.week-strip > *"):
            spans = [text(span) for span in day.findall("span")]
            days.append({"tag": day.tag, "href": day.get("href"), "current": day.get("aria-current"), "text": spans})
        return html, days

    def test_tonight_and_the_count(self):
        self.show(0, self.boston, hour=23)
        self.show(0, self.providence, hour=23)
        html = self.client.get("/").content.decode()
        self.assertEqual(text(one(html, "h1")), "Tonight")
        self.assertIn(f"{self.today:%A, %B} {self.today.day}", text(select(html, "section.day")[0]))
        self.assertIn("2 shows across New England", text(select(html, "section.day")[0]))

    def test_in_an_area(self):
        self.show(0, self.providence, hour=23)
        html = self.client.get("/?state=rhode-island").content.decode()
        self.assertIn("1 show in Rhode Island", text(select(html, "section.day")[0]))

    def test_seven_days_with_counts(self):
        self.show(0, self.boston, hour=23)
        self.show(2, self.boston)
        self.show(2, self.providence)
        _, days = self.strip()
        self.assertEqual(len(days), 7)
        first, empty, third = days[0], days[1], days[2]
        self.assertEqual(first["current"], "date")
        self.assertEqual([day["current"] for day in days[1:]], [None] * 6)
        self.assertEqual(first["text"], [f"{self.today:%a}", str(self.today.day), "1 show"])
        # each day with shows a link to its day's heading; a day with none says so, unlinked
        self.assertEqual((third["tag"], third["href"], third["text"][2]), ("a", f"#{self.today + timedelta(days=2):%m%d%y}", "2 shows"))
        self.assertEqual((empty["tag"], empty["href"], empty["text"][2]), ("span", None, "No shows"))
        html = self.client.get("/").content.decode()
        self.assertEqual(len(select(html, f'a[name="{self.today + timedelta(days=2):%m%d%y}"]')), 1)

    def test_counts_follow_the_filters(self):
        self.show(2, self.boston)
        self.show(2, self.providence)
        self.show(3, self.boston)
        _, days = self.strip("/?state=rhode-island")
        self.assertEqual([day["text"][2] for day in days[2:4]], ["1 show", "No shows"])

    def test_no_strip_on_a_months_page(self):
        month = self.today + timedelta(days=40)
        html = self.client.get(f"/{month:%Y-%m}/").content.decode()
        self.assertEqual(select(html, "nav.week-strip"), [])
