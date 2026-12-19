"""how an event's row reads in a listing (add-event-pages, event-listing)"""

from django.test import TestCase
from django.utils import timezone

from core.event_performers import link_from_names
from core.models import Band, Event, Venue
from core.tests.page_parts import one, select, text


class ListingRowTestCase(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(sheet_id="V1", name="Paradise", city_town="Boston", state="MA")

    def row(self, **fields):
        fields.setdefault("starttime", timezone.now() + timezone.timedelta(days=3))
        event = Event.all_objects.create(venue=self.venue, **fields)
        link_from_names(event)
        event = Event.all_objects.get(pk=event.pk)
        return event, event.baked_html_template

    def headline(self, html):
        """the row's one link: its href, the headliner, and the openers line under it"""
        link = one(html, "a.event-headline")
        openers = select(html, ".event-openers")
        return link.get("href"), text(one(link, ".event-headliner")), text(openers[0]) if openers else None

    def test_one_link_to_the_event_page(self):
        Band.objects.create(name="Disko Lunatics")
        event, html = self.row(title="Disko Lunatics", artists="Miss Chief", hyperlink="https://paradise.example/show")
        self.assertEqual(self.headline(html), (f"/event/{event.pk}", "Disko Lunatics", "with Miss Chief"))
        self.assertNotIn('href="/bands/', html)
        self.assertNotIn("info ↗", html)
        self.assertNotIn('target="_blank"', html.split("event-ticket")[0])

    def test_an_event_with_no_performers(self):
        event, html = self.row(title="Some Night", artists="Nobody", hyperlink="https://paradise.example/show")
        self.assertEqual(self.headline(html)[0], f"/event/{event.pk}")
        self.assertNotIn('href="https://paradise.example/show"', html)

    def test_a_headliner_and_openers(self):
        _, html = self.row(title="Disko Lunatics", artists="Miss Chief, Trading Tombstones")
        self.assertEqual(self.headline(html)[1:], ("Disko Lunatics", "with Miss Chief, Trading Tombstones"))

    def test_no_act_in_the_title(self):
        _, html = self.row(title="Bluegrass Jam", artists="Frank Drake")
        self.assertEqual(self.headline(html)[1], "Frank Drake")
        _, html = self.row(title="Bluegrass Jam")
        self.assertEqual(self.headline(html)[1], "Bluegrass Jam")

    def test_a_title_that_adds_something(self):
        _, html = self.row(title="Halloween Show", artists="Disko Lunatics, Miss Chief")
        title_line = one(html, ".event-title-line")
        self.assertEqual(text(title_line), "Halloween Show")
        # the title line comes just before the link
        self.assertIn("event-headline", title_line.getnext().get("class"))

    def test_a_title_that_is_only_the_names(self):
        _, html = self.row(title="Dev Lemons, Venus & the Flytraps", artists="Dev Lemons, Venus & the Flytraps")
        self.assertNotIn("event-title-line", html)
        self.assertEqual(text(one(html, ".event-content")).count("Venus & the Flytraps"), 1)
        self.assertEqual(self.headline(html)[2], "with Venus & the Flytraps")

    def test_the_headliner_in_both(self):
        _, html = self.row(title="Kim Deal", artists="Kim Deal, Pile")
        self.assertEqual(self.headline(html)[1:], ("Kim Deal", "with Pile"))

    def test_ticket_badge(self):
        _, html = self.row(title="Zipper", ticket_hyperlink="https://tix.example/9")
        ticket = one(html, ".event-ticket a.ticket")
        self.assertEqual((ticket.get("href"), ticket.get("target"), text(ticket)), ("https://tix.example/9", "_blank", "Tix"))
        self.assertIn("bg-accent", ticket.get("class"))

    def test_a_price_on_the_accent_and_free_without(self):
        _, html = self.row(title="Zipper", ticket_hyperlink="https://tix.example/9", price="$15")
        self.assertEqual(text(one(html, ".event-ticket .price")), "Tix $15")
        _, html = self.row(title="Zipper", price="free")
        free = one(html, ".event-ticket .price")
        self.assertEqual(text(free), "Free")
        self.assertNotIn("bg-accent", free.get("class"))

    def test_a_cancelled_show_is_struck_through(self):
        _, html = self.row(title="Zipper", is_cancelled=True)
        self.assertIn("cancelled", one(html, ".event").get("class").split())
        self.assertIn("Cancelled", text(one(html, ".event-content")))

    def test_map_attributes_kept(self):
        event, html = self.row(title="Zipper", artists="Pile")
        self.assertIn(f'id="event-{event.pk}"', html)
        self.assertIn('data-title-and-artists="Zipper: Pile"', html)
        self.assertIn(f'data-venue-id="{self.venue.pk}"', html)
