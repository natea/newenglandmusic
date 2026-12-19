from datetime import timedelta

from core.models import Artist, Band, Event, EventPerformer, Venue
from core.views.act_index import letter_of, sort_name
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone


class FilingTestCase(SimpleTestCase):
    def test_sort_name_and_letter(self):
        self.assertEqual(sort_name("The Atlantics"), "Atlantics")
        self.assertEqual([letter_of(n) for n in ("The Atlantics", "28 Degrees Taurus", "Élan", "'Til Tuesday", "Belly")], ["A", "#", "E", "#", "B"])


class ActIndexTestCase(TestCase):
    def setUp(self):
        self.belly = Band.objects.create(name="Belly", city_town="Providence", state="RI")
        self.anjimile = Artist.objects.create(name="Anjimile", city_town="Boston", state="MA")

    def page(self):
        response = self.client.get("/bands")
        self.assertEqual(response.status_code, 200)
        return response

    def entries(self, response):
        return {letter: [act.name for act in acts] for letter, acts in response.context["groups"]}

    def acts(self, response):
        return {act.name: act for _, acts in response.context["groups"] for act in acts}

    def test_bands_and_artists_together(self):
        response = self.page()
        self.assertEqual(self.entries(response), {"A": ["Anjimile"], "B": ["Belly"]})
        self.assertContains(response, '<a class="index-name" href="/bands/belly">Belly</a>', html=True)
        self.assertContains(response, '<a class="index-name" href="/artists/anjimile">Anjimile</a>', html=True)
        self.assertContains(response, ">band · Providence, RI</span>")
        self.assertContains(response, ">artist · Boston, MA</span>")

    def test_the_names_filed_without_the_printed_with_it(self):
        band = Band.objects.create(name="The Atlantics")
        response = self.page()
        # filed under A, printed as the act's own name (redesign-screens-with-tailwind)
        self.assertEqual(self.entries(response)["A"], ["Anjimile", "The Atlantics"])
        self.assertContains(response, f'<a class="index-name" href="{band.get_absolute_url()}">The Atlantics</a>', html=True)
        self.assertNotContains(response, "Atlantics, The")
        # the act's own page and search keep its name
        self.assertContains(self.client.get(band.get_absolute_url()), "The Atlantics")
        self.assertContains(self.client.get("/", {"s": "atlantics"}), ">The <mark>Atlantics</mark></a>")

    def test_a_leading_the_and_digits(self):
        Band.objects.create(name="The Atlantics")
        Band.objects.create(name="28 Degrees Taurus")
        entries = self.entries(self.page())
        self.assertEqual(entries["#"], ["28 Degrees Taurus"])
        self.assertEqual(entries["A"], ["Anjimile", "The Atlantics"])
        # "#" comes first in the rail and the page
        self.assertEqual(list(entries)[0], "#")

    def test_the_next_show(self):
        venue = Venue.objects.create(sheet_id="V0001", name="Paradise", state="MA")
        when = timezone.now() + timedelta(days=14)
        event = Event.all_objects.create(title="", artists="Belly", starttime=when, venue=venue, is_approved=True)
        EventPerformer.objects.create(event=event, band=self.belly, order=0)
        response = self.page()
        acts = self.acts(response)
        self.assertEqual(acts["Belly"].next_show, when)
        self.assertIsNone(acts["Anjimile"].next_show)
        self.assertContains(response, f'<time class="index-next" datetime="{timezone.localtime(when).isoformat()}">', count=1)

    def test_a_show_next_year_carries_its_year(self):
        venue = Venue.objects.create(sheet_id="V0001", name="Paradise", state="MA")
        when = timezone.now() + timedelta(days=400)
        event = Event.all_objects.create(title="", artists="Belly", starttime=when, venue=venue, is_approved=True)
        EventPerformer.objects.create(event=event, band=self.belly, order=0)
        local = timezone.localtime(when)
        self.assertContains(self.page(), f"{local:%b} {local.day}, {local.year}</time>")

    def test_an_unapproved_show_isnt_a_next_show(self):
        venue = Venue.objects.create(sheet_id="V0001", name="Paradise", state="MA")
        event = Event.all_objects.create(title="", artists="Belly", starttime=timezone.now() + timedelta(days=3), venue=venue, is_approved=False)
        EventPerformer.objects.create(event=event, band=self.belly, order=0)
        self.assertIsNone(self.acts(self.page())["Belly"].next_show)

    def test_held_acts_left_out(self):
        Band.objects.create(name="3 1/2 Girls", needs_review=True, review_reasons=["not_found"])
        response = self.page()
        self.assertNotIn("#", self.entries(response))
        self.assertNotContains(response, "3 1/2 Girls")

    def test_inactive_acts_left_out_and_not_counted(self):
        Band.objects.create(name="The Cars", is_inactive=True)
        Artist.objects.create(name="Greg Humphreys", is_inactive=True)
        response = self.page()
        self.assertEqual(self.entries(response), {"A": ["Anjimile"], "B": ["Belly"]})
        self.assertEqual(response.context["count"], 2)
        self.assertNotContains(response, "Cars")
        self.assertNotContains(response, "Humphreys")

    def test_inactive_acts_keep_their_pages_links_search_and_sitemap(self):
        from core.tests.discover_fixture import show

        cars = Band.objects.create(name="The Cars", is_inactive=True)
        event = show(cars, timezone.now() + timedelta(days=3))
        self.assertEqual(self.client.get("/bands/the-cars").status_code, 200)
        self.assertContains(self.client.get("/", {"s": "cars"}), "<mark>Cars</mark>")
        self.assertContains(self.client.get("/sitemap.xml"), "/bands/the-cars")
        self.assertEqual(EventPerformer.objects.get(event=event).band, cars)

    def test_inactive_and_held_are_independent(self):
        inactive = Band.objects.create(name="Dormant", is_inactive=True)
        held = Band.objects.create(name="Held Band", needs_review=True)
        self.assertEqual(self.client.get(inactive.get_absolute_url()).status_code, 200)
        self.assertEqual(self.client.get(held.get_absolute_url()).status_code, 404)
        self.assertNotIn("D", self.entries(self.page()))
        self.assertNotIn("H", self.entries(self.page()))

    def test_a_letters_guide_line(self):
        # no 40-entry pages: each letter is one run of entries under one guide line
        for n in range(45):
            Band.objects.create(name=f"Bellwether {n:02d}")
        response = self.page()
        self.assertEqual(len(dict(response.context["groups"])["B"]), 46)
        self.assertContains(response, ">46 acts · Bellwether 00 to Belly</p>", count=1)
        self.assertContains(response, '<h2 class="index-initial', count=2)
        # a letter of one act names it once
        self.assertContains(response, ">1 act · Anjimile</p>", count=1)

    def test_the_count_line(self):
        venue = Venue.objects.create(sheet_id="V0001", name="Paradise", state="MA")
        event = Event.all_objects.create(title="", artists="Belly", starttime=timezone.now() + timedelta(days=14), venue=venue, is_approved=True)
        EventPerformer.objects.create(event=event, band=self.belly, order=0)
        self.assertContains(self.page(), '<span class="font-semibold text-ink">2 acts</span> · 1 with upcoming shows')

    def test_a_show_within_the_week_is_on_the_accent(self):
        venue = Venue.objects.create(sheet_id="V0001", name="Paradise", state="MA")
        for act, n in ((self.belly, 2), (self.anjimile, 20)):
            event = Event.all_objects.create(title="", artists=act.name, starttime=timezone.now() + timedelta(days=n), venue=venue, is_approved=True)
            EventPerformer.objects.create(event=event, **({"band": act} if isinstance(act, Band) else {"artist": act}), order=0)
        html = self.page().content.decode()
        belly, anjimile = html[html.index(">Belly<"):], html[html.index(">Anjimile<"):]
        self.assertIn("bg-accent", belly[:belly.index("</li>")])
        self.assertNotIn("bg-accent", anjimile[:anjimile.index("</li>")])
        self.assertIn("text-link", anjimile[:anjimile.index("</li>")])

    def test_the_breadcrumb_and_heading(self):
        response = self.page()
        self.assertContains(response, '<a href="/" class="link">Home</a>', html=True)
        self.assertContains(response, '<li aria-current="page">Bands &amp; artists</li>', html=True)
        self.assertContains(response, ">Bands &amp; artists</h1>")
        self.assertContains(response, 'href="/discover"')
        self.assertContains(response, "Not sure who to see?")

    def test_countries_shortened(self):
        Artist.objects.create(name="Béla Fleck", area="United States")
        self.assertContains(self.page(), ">artist · US</span>")

    def test_the_artists_address(self):
        response = self.client.get("/artists")
        self.assertEqual((response.status_code, response["Location"]), (301, "/bands"))

    def test_a_trailing_slash(self):
        for typed, page in (("/bands/", "/bands"), ("/artists/", "/artists"), ("/bands/belly/", "/bands/belly"),
                            ("/artists/anjimile/?ref=x", "/artists/anjimile?ref=x")):
            response = self.client.get(typed)
            self.assertEqual((response.status_code, response["Location"]), (301, page), typed)
        # and on to the index, from /artists
        self.assertRedirects(self.client.get("/bands/", follow=True), "/bands", status_code=301)

    def test_the_singular_address(self):
        for typed, page in (("/band", "/bands"), ("/band/", "/bands"), ("/artist/", "/artists"),
                            ("/band/belly", "/bands/belly"), ("/artist/anjimile/", "/artists/anjimile")):
            response = self.client.get(typed)
            self.assertEqual((response.status_code, response["Location"]), (301, page), typed)

    def test_the_rail_links_only_letters_with_acts(self):
        response = self.page()
        self.assertRegex(response.content.decode(), r'<a class="[^"]*" href="#letter-A">A</a>')
        self.assertNotContains(response, 'href="#letter-Q"')
        self.assertRegex(response.content.decode(), r'<span class="[^"]*" aria-hidden="true">Q</span>')


class MenuItemTestCase(TestCase):
    def test_the_menu_links_to_the_index(self):
        from core.models import MenuItem

        item = MenuItem.objects.get(url="/bands")
        self.assertEqual((item.name, item.show_in_header), ("Bands & artists", True))
        self.assertContains(self.client.get("/bands"), 'href="/bands"')


@override_settings(ACT_INDEX_CACHE_SECONDS=600)
class CachedIndexTestCase(TestCase):
    """the rendered index is kept for a while: it took about a second to render in production"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)
        Band.objects.create(name="Belly")

    def test_a_second_visit_is_served_from_the_cache(self):
        self.assertContains(self.client.get("/bands"), "Belly")
        Band.objects.create(name="Krill")
        with self.assertNumQueries(0):
            response = self.client.get("/bands")
        self.assertContains(response, "Belly")
        self.assertNotContains(response, "Krill")

    def test_a_new_day_renders_afresh(self):
        from unittest import mock
        import datetime

        from core.utils_datemath import NYCTZ

        self.client.get("/bands")
        Band.objects.create(name="Krill")
        tomorrow = datetime.datetime.now(NYCTZ) + datetime.timedelta(days=1)
        with mock.patch("core.views.act_index.get_current_new_york_datetime", return_value=tomorrow):
            self.assertContains(self.client.get("/bands"), "Krill")

    @override_settings(ACT_INDEX_CACHE_SECONDS=0)
    def test_off(self):
        self.client.get("/bands")
        Band.objects.create(name="Krill")
        self.assertContains(self.client.get("/bands"), "Krill")
