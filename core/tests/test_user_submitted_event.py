import uuid
from http import HTTPStatus

from core.models import Event, Venue
from core.tests.page_parts import one, text
from core.views.event_submission import UserSubmittedEventForm
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone


class UserSubmittedEventTestCase(TestCase):
    endpoint = reverse("submit_event")

    def setUp(self):
        self.venue = Venue.objects.create(name=f"venue {uuid.uuid4()}", state="MA")

    def test_get(self):
        response = self.client.get(self.endpoint)

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(text(one(response.content.decode(), "h1")), "Submit a show")

    def test_post_success(self):
        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(),
                title="brutal prog matinée",
                artists="grand ulena",
                venue=self.venue.pk,
            )
        )

        response = self.client.post(
            self.endpoint, data=form.data, follow=True
        )  # follow redirect so we can use assertContains on content

        self.assertContains(response, "event is submitted for approval")

    def test_links_without_a_scheme_get_https(self):
        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(),
                title="brutal prog matinée",
                venue=self.venue.pk,
                hyperlink="example.com/show",
                ticket_hyperlink="tickets.example.com/123",
            )
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["hyperlink"], "https://example.com/show")
        self.assertEqual(
            form.cleaned_data["ticket_hyperlink"], "https://tickets.example.com/123"
        )

    def test_explicit_http_link_is_kept(self):
        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(),
                title="brutal prog matinée",
                venue=self.venue.pk,
                hyperlink="http://example.com/show",
            )
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["hyperlink"], "http://example.com/show")

    def test_link_fields_accept_text_without_a_scheme(self):
        response = self.client.get(self.endpoint)
        for name in ("hyperlink", "ticket_hyperlink"):
            self.assertContains(
                response,
                f'<input type="text" name="{name}" inputmode="url" id="id_{name}">',
                html=True,
            )

    def test_invalid_link_is_rejected(self):
        response = self.client.post(
            self.endpoint,
            data=dict(
                starttime=timezone.now(),
                title="brutal prog matinée",
                venue=self.venue.pk,
                hyperlink="not a link",
            ),
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertContains(response, "Enter a valid URL.")
        self.assertFalse(Event.all_objects.filter(title="brutal prog matinée").exists())

    def test_unapproved_events_are_hidden(self):
        admin_event = Event(title=uuid.uuid4(), starttime=timezone.now(), venue=self.venue)
        admin_event.save()

        unapproved_event = UserSubmittedEventForm(
            dict(starttime=timezone.now(), title=uuid.uuid4(), venue=self.venue.pk)
        ).save()
        response = self.client.get("/")
        self.assertContains(response, admin_event.title)
        self.assertNotContains(response, unapproved_event.title)

    def test_approved_events_are_shown(self):
        admin_event = Event(title=uuid.uuid4(), starttime=timezone.now(), venue=self.venue)
        admin_event.save()

        submitted_event = UserSubmittedEventForm(
            dict(starttime=timezone.now(), title=uuid.uuid4(), venue=self.venue.pk)
        ).save()
        submitted_event.is_approved = True
        submitted_event.save()

        response = self.client.get("/")
        self.assertContains(response, admin_event.title)
        self.assertContains(response, submitted_event.title)

    def test_post_error(self):
        form = UserSubmittedEventForm(
            dict(starttime=timezone.now(), venue=self.venue.pk)
        )

        response = self.client.post(self.endpoint, data=form.data)

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertContains(response, "event must include title or artists")

    def test_user_cant_submit_empty_event(TestCase):
        """user must include at least a time and either a title or artist info"""
        form = UserSubmittedEventForm()
        assert not form.is_valid()

        form = UserSubmittedEventForm(dict(starttime=timezone.now()))
        assert not form.is_valid()

    def test_user_must_include_some_details(self):
        """user must include title or artist data"""
        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(), title="brutal prog matinée", venue=self.venue
            )
        )
        assert form.is_valid(), form.errors
        form.save()

        form = UserSubmittedEventForm(
            dict(starttime=timezone.now(), artists="grand ulena", venue=self.venue)
        )
        assert form.is_valid(), form.errors
        form.save()

        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(),
                title="brutal prog matinée",
                artists="grand ulena",
                venue=self.venue,
            )
        )
        assert form.is_valid(), form.errors
        form.save()

        form = UserSubmittedEventForm(dict(starttime=timezone.now(), venue=self.venue))
        assert not form.is_valid()

    def test_user_must_include_venue(self):
        """user must include venue in submission"""
        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(),
                title="brutal prog matinée",
                artists="grand ulena",
                venue=self.venue,
            )
        )
        assert form.is_valid(), form.errors
        form.save()

        form = UserSubmittedEventForm(
            dict(starttime=timezone.now(), artists="some artists", title="some show")
        )
        assert not form.is_valid()

    def test_admin_created_events_are_approved(self):
        """events created directly in the admin backend are approved by
        default"""
        event = Event()
        event.save()
        assert event.user_submitted is False
        assert event.is_approved

    def test_user_submitted_events_are_unapproved(self):
        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(),
                title="brutal prog matinée",
                artists="grand ulena",
                venue=self.venue,
            )
        )
        event = form.save()
        assert event.user_submitted is True
        assert event.is_approved is False

        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(),
                title="brutal prog matinée",
                artists="grand ulena",
                venue=self.venue,
                is_approved=True,
            )
        )
        event = form.save()
        assert event.user_submitted is True
        assert event.is_approved is False

    def test_inactive_venues_not_shown_in_list(self):
        open_venue = Venue(name=uuid.uuid4().hex)
        closed_venue = Venue(name=uuid.uuid4().hex, is_active=False)
        open_venue.save()
        closed_venue.save()

        response = self.client.get(reverse('venue-autocomplete'))
        self.assertContains(response, open_venue.name)
        self.assertNotContains(response, closed_venue.name)

    def test_does_not_xss(self):
        # submit html in description, see that it's escaped once event is approved
        event_title = uuid.uuid4().hex
        form = UserSubmittedEventForm(
            dict(
                starttime=timezone.now(),
                title=event_title,
                artists="grand ulena",
                venue=self.venue,
                description="<script>alert('xss')</script>",
            )
        )
        event = form.save()
        # approve event
        event.is_approved = True
        event.save()

        response = self.client.get("/")
        # find title
        self.assertContains(response, event_title)
        # don't find xss
        self.assertNotContains(response, "<script>alert('xss')</script>")
