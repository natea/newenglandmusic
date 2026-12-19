from io import StringIO

from core.models import Event
from core.tests.new_england_fixture import new_england_venue
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone


class ResaveAllEventsTestCase(TestCase):
    def test_unapproved_events_are_rebaked_too(self):
        approved = Event.objects.create(title="approved", starttime=timezone.now())
        pending = Event.objects.create(title="pending", starttime=timezone.now(), is_approved=False)
        Event.all_objects.update(baked_html_template="stale")

        call_command("resave_all_events", stdout=StringIO(), stderr=StringIO())

        for event in (approved, pending):
            html = Event.all_objects.get(pk=event.pk).baked_html_template
            self.assertNotEqual(html, "stale", event.title)
            self.assertIn(event.title, html)

    def test_a_row_stored_before_the_redesign_takes_the_new_markup(self):
        # redesign-screens-with-tailwind: rows are stored html, so the deploy re-renders them
        event = Event.objects.create(title="old row", starttime=timezone.now(), venue=new_england_venue())
        old_row = (
            f'<div class=\'event\' id="event-{event.pk}"><span class=\'time\'>8pm</span>'
            "<b>old row</b><!--event-actions--></div>"
        )
        Event.all_objects.filter(pk=event.pk).update(baked_html_template=old_row)

        call_command("resave_all_events", stdout=StringIO(), stderr=StringIO())

        html = Event.all_objects.get(pk=event.pk).baked_html_template
        self.assertNotIn("<!--event-actions-->", html)
        for part in ("event-time", "event-headline", "event-ticket", "<!--event-icons-->", "<!--event-save-->"):
            self.assertIn(part, html)
        # and the page fills the new row's places: the bookmark after the price, the icons under the show
        page = self.client.get("/").content.decode()
        row = page[page.index(f'id="event-{event.pk}"'):]
        self.assertLess(row.index('class="event-actions"'), row.index('class="event-ticket'))
        self.assertLess(row.index('class="event-ticket'), row.index('class="save-form"'))


class UpcomingOnlyTestCase(TestCase):
    """A preview re-renders only the shows it lists, today's and later, without saving each"""

    def test_upcoming_rebaked_and_past_left(self):
        from datetime import timedelta

        upcoming = Event.objects.create(title="upcoming", starttime=timezone.now() + timedelta(days=2))
        pending = Event.objects.create(title="pending", starttime=timezone.now() + timedelta(days=3), is_approved=False)
        past = Event.objects.create(title="past", starttime=timezone.now() - timedelta(days=30))
        Event.all_objects.update(baked_html_template="stale")

        out = StringIO()
        call_command("resave_all_events", "--upcoming", stdout=out, stderr=StringIO())

        for event in (upcoming, pending):
            self.assertIn(event.title, Event.all_objects.get(pk=event.pk).baked_html_template)
        self.assertEqual(Event.all_objects.get(pk=past.pk).baked_html_template, "stale")
