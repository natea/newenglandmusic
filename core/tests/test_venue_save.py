"""
Venue.save() re-renders events only when a field the stored event HTML shows changed.
link ids used to be written with update() and a copied comment, because save() re-rendered
every event whatever had changed (match_ticketmaster_venues, match_eventbrite_organizers,
match_seatgeek_venues, fetch_events, lookup_venue_places).
"""

from datetime import timedelta

from core.models import Event, Venue
from django.test import TestCase
from django.utils import timezone


class VenueSaveRebakeTestCase(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(
            name="The Sinclair", city_town="Cambridge", state="MA"
        )
        self.event = Event.objects.create(
            venue=self.venue,
            title="a show",
            artists="Krill",
            starttime=timezone.now() + timedelta(days=1),
        )

    def stored(self):
        return Event.objects.get(pk=self.event.pk).baked_html_template

    def test_an_unshown_field_leaves_the_stored_html(self):
        Event.objects.filter(pk=self.event.pk).update(baked_html_template="STALE")
        self.venue.ticketmaster_venue_id = "tm1"
        self.venue.eventbrite_organizer_id = "eb1"
        self.venue.seatgeek_venue_id = "sg1"
        self.venue.ticket_page_url = "https://tickets.example/sinclair"
        self.venue.place_id = "places/abc"
        self.venue.save()
        self.assertEqual(self.stored(), "STALE")

        self.venue.save(update_fields=["ticketmaster_venue_id"])
        self.assertEqual(self.stored(), "STALE")

    def test_every_shown_field_rebakes_the_stored_html(self):
        samples = {
            "name": "Middle East",
            "city_town": "Somerville",
            "neighborhood": "Central Square",
            "state": "RI",
            "age_policy": "21+",
            "accessibility_notes": "step-free entrance",
            "latitude": 42.35,
            "longitude": -71.11,
            "place_latitude": 42.36,
            "place_longitude": -71.12,
            "place_lookup_status": Venue.PlaceLookupStatus.CONFIDENT,
        }
        self.assertEqual(set(samples), set(Venue.EVENT_HTML_FIELDS))
        for field, value in samples.items():
            with self.subTest(field):
                Event.objects.filter(pk=self.event.pk).update(
                    baked_html_template="STALE"
                )
                setattr(self.venue, field, value)
                self.venue.save()
                html = self.stored()
                self.assertNotEqual(html, "STALE")
                if field == "name":
                    self.assertIn("Middle East", html)
                    self.assertNotIn("Sinclair", html)
