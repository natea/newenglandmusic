"""an event's own page at /event/<id> (add-event-pages, event-pages)"""

from django.test import TestCase, override_settings
from django.utils import timezone

from core.event_performers import link_from_names
from core.models import Artist, Band, Event, EventPerformer, Venue
from core.tests.page_parts import links, one, select, text
from core.views.event_page import outbound_links, same_link


def days(n, hour=20):
    return timezone.localtime(timezone.now() + timezone.timedelta(days=n)).replace(hour=hour, minute=0, second=0, microsecond=0)


@override_settings(SITE_URL="https://stagehopper.app")
class EventPageTestCase(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(
            sheet_id="V1", name="AS220", city_town="Providence", state="RI", neighborhood="Downcity",
            accessibility_notes="Step-free entrance",
        )

    def event(self, **fields):
        fields.setdefault("starttime", days(3))
        fields.setdefault("venue", self.venue)
        return Event.all_objects.create(**fields)

    def page(self, event, **headers):
        return self.client.get(f"/event/{event.pk}", **headers)


class WhichEventsHaveAPageTestCase(EventPageTestCase):
    def test_an_approved_event(self):
        response = self.page(self.event(title="Zipper"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/event_page.html")

    def test_an_event_with_no_performers(self):
        html = self.page(self.event(title="Some Night", artists="Nobody Here, Somebody Else")).content.decode()
        self.assertIn("Nobody Here", html)
        self.assertNotIn('href="/bands/', html)

    def test_unapproved_or_unknown(self):
        self.assertEqual(self.page(self.event(title="Hidden", is_approved=False)).status_code, 404)
        self.assertEqual(self.client.get("/event/999999").status_code, 404)

    def test_a_past_event(self):
        response = self.page(self.event(title="Zipper", starttime=days(-3)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This show has passed.")

    def test_tonights_show_isnt_past(self):
        self.assertNotContains(self.page(self.event(title="Zipper", starttime=timezone.now() - timezone.timedelta(minutes=5))), "has passed")

    def test_no_user_agent(self):
        # some clients send no user agent at all; that was once a server error
        self.assertEqual(self.page(self.event(title="Zipper")).status_code, 200)


class WhatThePageShowsTestCase(EventPageTestCase):
    def test_a_full_event(self):
        event = self.event(
            title="Halloween Show", artists="Disko Lunatics, Miss Chief", price="$15", age_policy_override="21+",
            description="Costumes encouraged.", starttime=days(3, hour=19),
        )
        html = self.page(event).content.decode()
        when = timezone.localtime(event.starttime)
        self.assertEqual(text(one(html, ".event-page-when")), f"{when:%A, %B} {when.day} · 7:00 PM")
        self.assertEqual(text(one(html, ".event-page-title-line")), "Halloween Show")
        self.assertEqual(text(one(html, "h1#event-headliner")), "Disko Lunatics")
        self.assertEqual(text(one(html, ".event-page-openers")), "with Miss Chief")
        # the facts: each a label and its value
        facts = {text(row.cssselect("dt")[0]): text(row.cssselect("dd")[0]) for row in select(html, ".event-page-facts > div")}
        self.assertEqual(facts["Venue"], "AS220Providence (Downcity), RI")
        self.assertEqual(links(one(html, ".event-page-facts"))[0], ("/venues/as220", "AS220"))
        self.assertEqual(facts["Price"], "$15")
        self.assertEqual(facts["Ages"], "21+")
        self.assertIn("Step-free entrance", facts["Access"])
        self.assertIn("Costumes encouraged.", html)
        # the calendar file, google calendar and share as text links, and the save toggle
        self.assertEqual(
            [(a.get("class").split()[0], text(a)) for a in select(html, "a.ical, a.gcal, a.share")],
            [("ical", "Add to calendar"), ("gcal", "Google Calendar"), ("share", "Share")],
        )
        save = one(html, f"#event-{event.pk} button.save")
        self.assertEqual((save.get("data-event-id"), save.get("aria-pressed")), (str(event.pk), "false"))

    def test_play_buttons(self):
        from unittest import mock

        preview = [{"label": "Zipper", "spotify": "abc", "apple": None, "youtube": None, "bandcamp": {"link": "https://zipper.bandcamp.com/", "kind": "album", "id": "1", "page": "https://zipper.bandcamp.com/"}}]
        with mock.patch("core.views.event_page.event_artist_previews", return_value=preview):
            html = self.page(self.event(title="Zipper")).content.decode()
        self.assertIn('class="spotify-play"', html)
        self.assertIn('class="bandcamp-play"', html)

    def test_nothing_drawn_empty(self):
        html = self.page(self.event(title="Zipper")).content.decode()
        for label in (">Price</dt>", ">Ages</dt>", ">Distance</dt>", "event-page-title-line", "event-page-description", "artist-previews", "event-page-next", "Tonight</span>"):
            self.assertNotIn(label, html)

    def test_a_cancelled_event(self):
        self.assertContains(self.page(self.event(title="Zipper", is_cancelled=True)), "This show is cancelled.")

    def test_tonight(self):
        tonight = timezone.localtime(timezone.now()).replace(hour=23, minute=0)
        self.assertContains(self.page(self.event(title="Zipper", starttime=tonight)), "Tonight</span>")
        self.assertNotContains(self.page(self.event(title="Zipper")), "Tonight</span>")

    def test_directions(self):
        self.venue.latitude, self.venue.longitude = 41.82, -71.41
        self.venue.save()
        html = self.page(self.event(title="Zipper")).content.decode()
        directions = one(html, ".event-page-facts a.map")
        self.assertTrue(directions.get("href").startswith("https://www.google.com/maps/"))


class BreadcrumbsTestCase(EventPageTestCase):
    def crumbs(self, event):
        nav = one(self.page(event).content.decode(), 'nav[aria-label="Breadcrumb"]')
        return links(nav), text(one(nav, '[aria-current="page"]'))

    def test_through_the_venue(self):
        event = self.event(title="Zipper", starttime=days(3))
        when = timezone.localtime(event.starttime)
        self.assertEqual(
            self.crumbs(event),
            ([("/", "Home"), ("/venues", "Venues"), ("/venues/as220", "AS220")], f"Zipper, {when:%b} {when.day}"),
        )

    def test_a_venue_without_a_page(self):
        bowery = Venue.objects.create(sheet_id="V8", name="Bowery Ballroom", city_town="New York", state="NY")
        event = self.event(title="Zipper", venue=bowery)
        self.assertEqual(self.crumbs(event)[0], [("/", "Home")])


class NextAtTheVenueTestCase(EventPageTestCase):
    def test_the_next_three_shows(self):
        event = self.event(title="Zipper", starttime=days(2))
        later = [self.event(title=f"show {n}", starttime=days(3 + n), price="$12") for n in range(4)]
        # not listed: an earlier show, an unapproved one, one elsewhere
        self.event(title="earlier", starttime=days(1))
        self.event(title="hidden", starttime=days(4), is_approved=False)
        self.event(title="elsewhere", starttime=days(4), venue=Venue.objects.create(sheet_id="V2", name="Elsewhere", state="RI"))
        html = self.page(event).content.decode()
        section = one(html, ".event-page-next")
        self.assertEqual(text(one(section, "h2")), "Next at AS220")
        shows = [(a.get("href"), text(a)) for a in select(section, "li a")]
        self.assertEqual(shows, [(f"/event/{e.pk}", e.title) for e in later[:3]])
        self.assertIn("$12", text(select(section, "li")[0]))
        # every show to come there but this one: the earlier, these four
        self.assertEqual(links(section.cssselect("div")[0]), [("/venues/as220", "All 5 shows")])

    def test_nothing_next(self):
        self.assertNotIn("event-page-next", self.page(self.event(title="Zipper")).content.decode())


class ActsLinkToTheirPagesTestCase(EventPageTestCase):
    def setUp(self):
        super().setUp()
        for name in ("Axe Collector", "Phantom Rider", "Built To Spill", "Pixies"):
            Band.objects.create(name=name)

    def linked(self, **fields):
        event = self.event(**fields)
        link_from_names(event)
        return self.page(event).content.decode()

    def test_performers_and_a_plain_name(self):
        html = self.linked(title="Axe Collector", artists="Phantom Rider, Anthropocene")
        self.assertEqual(links(one(html, "h1#event-headliner")), [("/bands/axe-collector", "Axe Collector")])
        openers = one(html, ".event-page-openers")
        self.assertEqual(text(openers), "with Phantom Rider, Anthropocene")
        self.assertEqual(links(openers), [("/bands/phantom-rider", "Phantom Rider")])

    def test_a_linked_performer_in_the_artists(self):
        html = self.linked(title="show night", artists="Pixies, Dana and Alden")
        self.assertIn('<a href="/bands/pixies">Pixies</a>', html)
        self.assertIn("Dana and Alden", html)
        self.assertNotIn('href="/bands/dana', html)

    def test_a_name_at_the_start_of_a_longer_title(self):
        html = self.linked(title="Built to Spill 3rd Annual Benefit Concert")
        self.assertIn('<a href="/bands/built-to-spill">Built to Spill</a> 3rd Annual Benefit Concert', html)

    def test_a_presenters_prefix_stays_plain(self):
        html = self.linked(title="AS220 Presents: Pixies")
        self.assertEqual(links(one(html, "h1#event-headliner")), [("/bands/pixies", "Pixies")])
        self.assertNotIn('href="/bands/as220', html)

    def test_a_performer_awaiting_review(self):
        held = Band.objects.create(name="Glass Halo", needs_review=True, review_reasons=["not_found"])
        event = self.event(title="Glass Halo")
        EventPerformer.objects.create(event=event, band=held, order=0, source=EventPerformer.Source.EDITOR)
        html = self.page(event).content.decode()
        headliner = one(html, "h1#event-headliner")
        self.assertEqual((text(headliner), links(headliner)), ("Glass Halo", []))


class TheLineupTestCase(EventPageTestCase):
    """The facts name who plays and link each act's page, as they link the venue's"""

    def acts(self, event):
        html = self.page(event).content.decode()
        row = select(html, ".event-page-lineup")
        if not row:
            return None
        return text(one(html, ".event-page-lineup dt")), links(row[0]), text(one(html, ".event-page-lineup dd"))

    def test_a_band_named_inside_a_presenters_title(self):
        # "... Presents Tito Puente Jr." doesn't start with the name, so the headline can't
        # link it: the lineup does
        band = Band.objects.create(name="Tito Puente Jr.")
        event = self.event(title="Arts at the Armory Spotlight Series Presents Tito Puente Jr.")
        EventPerformer.objects.create(event=event, band=band, order=0, source=EventPerformer.Source.EDITOR)
        self.assertEqual(self.acts(event), ("Band", [(band.get_absolute_url(), "Tito Puente Jr.")], "Tito Puente Jr."))

    def test_several_acts_in_billing_order(self):
        first, second = Band.objects.create(name="Pixies"), Band.objects.create(name="Built To Spill")
        event = self.event(title="Pixies", artists="Built To Spill")
        EventPerformer.objects.create(event=event, band=second, order=1, source=EventPerformer.Source.EDITOR)
        EventPerformer.objects.create(event=event, band=first, order=0, source=EventPerformer.Source.EDITOR)
        label, found, _ = self.acts(event)
        self.assertEqual((label, found), ("Lineup", [("/bands/pixies", "Pixies"), ("/bands/built-to-spill", "Built To Spill")]))

    def test_an_act_awaiting_review_has_no_link(self):
        held = Band.objects.create(name="Glass Halo", needs_review=True, review_reasons=["not_found"])
        event = self.event(title="Glass Halo")
        EventPerformer.objects.create(event=event, band=held, order=0, source=EventPerformer.Source.EDITOR)
        self.assertEqual(self.acts(event), ("Band", [], "Glass Halo"))

    def test_no_performers_no_row(self):
        self.assertIsNone(self.acts(self.event(title="Jazz Jam")))

    def buttons(self, event):
        html = self.page(event).content.decode()
        return [(a.get("href"), text(a)) for a in select(html, "a.act-page")]

    def test_one_act_has_a_button_beside_the_venues(self):
        artist = Artist.objects.create(name="Tito Puente Jr.")
        event = self.event(title="Tito Puente Jr.")
        EventPerformer.objects.create(event=event, artist=artist, order=0, source=EventPerformer.Source.EDITOR)
        self.assertEqual(self.buttons(event), [(artist.get_absolute_url(), "Artist's page")])

    def test_a_lineup_has_a_button_per_act(self):
        first, second = Band.objects.create(name="Pixies"), Band.objects.create(name="Built To Spill")
        event = self.event(title="Pixies", artists="Built To Spill")
        EventPerformer.objects.create(event=event, band=first, order=0, source=EventPerformer.Source.EDITOR)
        EventPerformer.objects.create(event=event, band=second, order=1, source=EventPerformer.Source.EDITOR)
        self.assertEqual(self.buttons(event), [("/bands/pixies", "Pixies"), ("/bands/built-to-spill", "Built To Spill")])

    def test_no_button_for_an_act_awaiting_review_or_no_acts(self):
        held = Band.objects.create(name="Glass Halo", needs_review=True, review_reasons=["not_found"])
        event = self.event(title="Glass Halo")
        EventPerformer.objects.create(event=event, band=held, order=0, source=EventPerformer.Source.EDITOR)
        self.assertEqual(self.buttons(event), [])
        self.assertEqual(self.buttons(self.event(title="Jazz Jam")), [])


class OutboundLinksTestCase(EventPageTestCase):
    def test_two_different_links(self):
        html = self.page(self.event(title="Zipper", ticket_hyperlink="https://tix.example/1", hyperlink="https://as220.org/zipper")).content.decode()
        tickets = one(html, "a.ticket")
        self.assertEqual((tickets.get("href"), tickets.get("target"), text(tickets)), ("https://tix.example/1", "_blank", "Tickets ↗ (opens another site)"))
        self.assertIn('<a href="https://as220.org/zipper" target="_blank" rel="noopener" class="rounded-pill', html)
        self.assertIn("Venue&#x27;s page", html)

    def test_the_same_link_twice(self):
        html = self.page(self.event(title="Zipper", ticket_hyperlink="https://as220.org/zipper", hyperlink="https://AS220.org/zipper/?utm_source=x")).content.decode()
        self.assertIn(">Tickets<", html)
        self.assertNotIn("Venue&#x27;s page", html)

    def test_no_ticket_link(self):
        html = self.page(self.event(title="Zipper", hyperlink="https://as220.org/zipper")).content.decode()
        self.assertIn("Venue&#x27;s page", html)
        self.assertNotIn(">Tickets<", html)

    def test_the_comparison(self):
        self.assertTrue(same_link(" https://Example.org/a/ ", "https://example.org/a?utm_medium=email"))
        self.assertFalse(same_link("https://example.org/a", "https://example.org/b"))
        self.assertEqual(outbound_links(Event(ticket_hyperlink="", hyperlink="")), [])


class SharingAndSearchTestCase(EventPageTestCase):
    def test_share_preview(self):
        event = self.event(title="Zipper", artists="Anthropocene", starttime=days(3, hour=19))
        html = self.page(event).content.decode()
        when = timezone.localtime(event.starttime)
        self.assertIn(f'content="{when.month}/{when.day} 7pm @ AS220 - Zipper: Anthropocene"', html)
        self.assertIn('property="og:description"', html)
        self.assertNotIn('http-equiv="refresh"', html)

    def test_an_upcoming_event_can_be_indexed(self):
        event = self.event(title="Zipper")
        html = self.page(event).content.decode()
        self.assertNotIn("noindex", html)
        self.assertIn(f'<link rel="canonical" href="https://stagehopper.app/event/{event.pk}">', html)

    def test_a_past_event_isnt_indexed(self):
        html = self.page(self.event(title="Zipper", starttime=days(-2))).content.decode()
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertNotIn('rel="canonical"', html)

    def test_the_weekly_email_and_search_link_here(self):
        from django.urls import reverse

        event = self.event(title="Zipper")
        self.assertEqual(reverse("event_page", args=[event.pk]), f"/event/{event.pk}")
        self.assertEqual(self.client.get(reverse("event_page", args=[event.pk])).status_code, 200)
