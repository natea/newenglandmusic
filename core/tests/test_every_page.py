"""
every public page is in the new look (redesign-screens-with-tailwind, task 9.2): each of the
site's url patterns is either requested here, and must load the tailwind stylesheet and the
shared header and footer with no old scss, or listed as not a page (a feed, a redirect, json, a
form's post). a new pattern fails the test until it's added to one or the other
"""

from datetime import timedelta

from django.test import TestCase
from django.urls import URLPattern, URLResolver, get_resolver
from django.utils import timezone

from core.models import Artist, Band, Event, StaticPage, Subscriber, Venue
from core.tests.census_fixture import census_places
from core.tests.new_england_fixture import new_england_venue
from core.tests.page_parts import footer, header, links, select

# url patterns that aren't pages, by their pattern's text
NOT_PAGES = {
    "health",
    "location/suggest",
    "search/suggest",
    "digest/sign-out",
    "digest/suggest",
    "saved/toggle/<int:event_id>",
    "calendar.ics",
    "event/<int:event_id>/gcal",
    "event/<int:event_id>/ics",
    "venue-autocomplete/",
    "internal-api/db",
    "artists",
    "discover/",
    "sitemap.xml",
    "^(?:bands|artists)(?:/[-\\w]+)?/$",
    "^(?P<kind>band|artist|venue)(?:/(?P<slug>[-\\w]+))?/?$",
    "^venues(?:/[-\\w]+(?:/booking)?)?/$",
}


def site_patterns(resolver=None, prefix=""):
    """the text of every url pattern, the admin's and tinymce's left out"""
    resolver = resolver or get_resolver()
    for entry in resolver.url_patterns:
        text = prefix + str(entry.pattern)
        if isinstance(entry, URLResolver):
            if text.startswith(("admin/", "tinymce/")):
                continue
            yield from site_patterns(entry, text)
        elif isinstance(entry, URLPattern):
            yield text


class EveryPageTestCase(TestCase):
    def setUp(self):
        census_places()
        # the states whose places the location form offers are those with venues
        for state in ("VT", "NJ"):
            Venue.objects.create(name=f"a venue in {state}", state=state)
        self.venue = new_england_venue()
        self.event = Event.objects.create(
            title="a show", venue=self.venue, starttime=timezone.now() + timedelta(days=1)
        )
        self.band = Band.objects.create(name="Belly")
        self.artist = Artist.objects.create(name="Tanya Donelly")
        StaticPage.objects.create(url_path="about", title="About", content="<p>about us</p>")
        self.subscriber = Subscriber.objects.create(email="reader@example.org", confirmed_at=timezone.now())

    def sign_in(self):
        session = self.client.session
        session["subscriber_id"] = self.subscriber.pk
        session.save()
        self.client.cookies["sessionid"] = session.session_key

    def pages(self):
        """{pattern: (path, the status it answers)} for every pattern that's a page"""
        return {
            "": ("/", 200),
            "^(?P<year>\\d{4})-(?P<month>\\d{2})/$": (f"/{timezone.now():%Y-%m}/", 200),
            "digest": ("/digest", 200),
            "digest/check-email": ("/digest/check-email", 200),
            "digest/confirm/<str:token>": ("/digest/confirm/not-a-token", 200),
            "digest/sign-in": ("/digest/sign-in", 200),
            "digest/preferences": ("/digest/preferences", 200),
            "digest/delete": ("/digest/delete", 200),
            "digest/unsubscribe/<str:token>": ("/digest/unsubscribe/not-a-token", 400),
            "submit-event": ("/submit-event", 200),
            # a town several states share: the page of choices
            "location": ("/location?q=Springfield&next=/", 200),
            "privacy": ("/privacy", 200),
            "terms": ("/terms", 200),
            "saved": ("/saved", 200),
            "bands": ("/bands", 200),
            "discover": ("/discover", 200),
            "bands/<slug:slug>": (self.band.get_absolute_url(), 200),
            "artists/<slug:slug>": (self.artist.get_absolute_url(), 200),
            "email-subscribe": ("/email-subscribe", 200),
            "event/<int:event_id>": (f"/event/{self.event.pk}", 200),
            "venues": ("/venues", 200),
            "venues/<slug:slug>": (self.venue.get_absolute_url(), 200),
            "venues/<slug:slug>/booking": (self.venue.get_absolute_url() + "/booking", 200),
            "^(?P<url_path>.*)/$": ("/about/", 200),
        }

    def test_every_pattern_is_accounted_for(self):
        listed = set(self.pages()) | NOT_PAGES
        self.assertEqual(set(site_patterns()) - listed, set(), "a new url: add it to pages() or NOT_PAGES")
        self.assertEqual(listed - set(site_patterns()), set(), "a url that's gone: take it off")

    def test_every_page_has_the_new_look(self):
        for pattern, (path, status) in self.pages().items():
            with self.subTest(path=path):
                # the account pages need someone signed in; the sign-in page needs nobody
                if path.startswith(("/digest/preferences", "/digest/delete")):
                    self.sign_in()
                response = self.client.get(path)
                self.assertEqual(response.status_code, status)
                html = response.content.decode()
                stylesheets = [link.get("href") for link in select(html, 'link[rel="stylesheet"]')]
                self.assertIn("/static/css/site.css", stylesheets)
                self.assertNotIn("scss", html)
                top = header(html)
                self.assertEqual(
                    [href for href, _ in links(top)],
                    ["/", "/submit-event", "/saved", "/venues", "/bands"],
                )
                self.assertEqual(len(select(top, "form.site-search")), 1)
                bottom = [href for href, _ in links(footer(html))]
                for href in ("/privacy", "/terms", "https://www.openstreetmap.org/copyright"):
                    self.assertIn(href, bottom)
