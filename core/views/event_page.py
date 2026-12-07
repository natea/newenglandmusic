"""
an event's own page at /event/<id> (add-event-pages), from the paper artboard "Event — page"
(redesign-screens-with-tailwind): breadcrumbs through the venue, the date and time, the
headliner large with "Tonight" when it is, the openers linked to their pages, a bar of
tickets, save, the venue's page and the calendar and share links, the play buttons, the
description, the facts, and the venue's next shows. it used to redirect into the month's
listing; the share preview's title and description are the same as before.
"""

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.conf import settings
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.template.defaultfilters import date as django_date_format

from core.artist_previews import event_artist_previews
from core.event_actions import save_label
from core.event_performers import lineup, linked_billing
from core.geo_filters import NEW_ENGLAND_STATES
from core.location import format_miles, location_from_request, miles
from core.models import Event
from core.opengraph import get_meta
from core.saved_shows import COOKIE_NAME, parse_saved
from core.utils_datemath import NYCTZ, beginning_of_day, get_current_new_york_datetime


def share_title(event):
    """"7pm @ Paradise - Belly: Anjimile", the title shared links have always previewed"""
    venue = event.venue_override if event.venue_override else event.venue
    # django's "f" format: the 12-hour time with zero minutes left off ("7pm", not "7:00pm")
    when = event.starttime_override or django_date_format(event.starttime.astimezone(NYCTZ), "n/j fA").lower()
    return f"{when} @ {venue} - {event.title_and_artists or ''}"


def same_link(first, second):
    """
    whether two links go to the same page: equal once trimmed, with the scheme and host
    lowercased, a trailing slash dropped, and utm_ tracking taken out of the query
    """

    def normal(url):
        parts = urlsplit(url.strip())
        query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.lower().startswith("utm_")])
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), query, parts.fragment))

    return normal(first) == normal(second)


def outbound_links(event):
    """[(label, url)]: "Tickets" and "Venue's page", or one "Tickets" when they're the same"""
    tickets, page = (event.ticket_hyperlink or "").strip(), (event.hyperlink or "").strip()
    if tickets and page and same_link(tickets, page):
        return [("Tickets", tickets)]
    return [(label, url) for label, url in (("Tickets", tickets), ("Venue's page", page)) if url]


def venue_page_url(venue):
    """the venue's page, when it has one: an active-or-unknown new england venue (add-venue-pages)"""
    if venue is None or not venue.slug or venue.is_active is False or venue.state.upper() not in NEW_ENGLAND_STATES:
        return ""
    return venue.get_absolute_url()


# how many of the venue's next shows the page lists
NEXT_AT_VENUE = 3


def next_at_venue(event, today):
    """(the venue's next few approved shows after this one, how many it has to come in all)"""
    if event.venue is None or event.venue_override:
        return [], 0
    upcoming = Event.objects.filter(venue=event.venue, starttime__gte=today).exclude(pk=event.pk)
    shows = list(upcoming.filter(starttime__gte=event.starttime).order_by("starttime", "pk")[:NEXT_AT_VENUE])
    return shows, upcoming.count()


def distance(event, location):
    """"4.6 mi from Medford", or "" without the visitor's location or a located venue"""
    venue = event.venue
    if location is None or venue is None or event.venue_override:
        return ""
    latitude, longitude = venue.exact_location
    if latitude is None or longitude is None:
        return ""
    away = format_miles(miles(location.point, (latitude, longitude)))
    return away.replace(" away", f" from {location.label.split(',')[0]}")


def listing_host(event):
    """the site the listing came from, "obrienspubboston.com", from the show's own page"""
    host = urlsplit((event.hyperlink or "").strip()).netloc.lower()
    return host.removeprefix("www.")


def event_page(request, event_id):
    # Event.objects holds approved events only, so an unapproved one is a 404
    event = get_object_or_404(Event.objects.select_related("venue"), pk=event_id)
    title_line, headliner, openers = linked_billing(event)
    lineup_label, acts = lineup(event)
    saved = set(parse_saved(request.COOKIES.get(COOKIE_NAME)))
    # a show is past from the day after it, in new york: tonight's is still on
    today = beginning_of_day(get_current_new_york_datetime())
    is_past = event.starttime < today
    venue = event.venue
    venue_url = venue_page_url(venue) if not event.venue_override else ""
    location = location_from_request(request)
    next_shows, venue_show_count = next_at_venue(event, today)
    when = event.starttime.astimezone(NYCTZ)
    # home, then the venues and the venue when it has a page, then this show
    breadcrumbs = [("Home", "/")]
    if venue_url:
        breadcrumbs += [("Venues", reverse("venue_list")), (venue.name, venue_url)]
    name = "".join(text for text, _ in headliner) or event.title_and_artists
    breadcrumbs.append((f"{name}, {when:%b} {when.day}", None))
    description = " · ".join(
        bit for bit in (
            event.title_and_artists,
            django_date_format(event.starttime.astimezone(NYCTZ), "l, F j"),
            str(event.venue_override or venue or ""),
        ) if bit
    )
    return render(
        request,
        "core/event_page.html",
        {
            "event": event,
            "venue": venue,
            "venue_url": venue_url,
            "breadcrumbs": breadcrumbs,
            "is_tonight": when.date() == today.date(),
            "is_saved": event.pk in saved,
            "save_label": save_label(event.pk in saved),
            "distance": distance(event, location),
            "maps_link": venue.google_maps_link if venue and not event.venue_override else "",
            "listing_host": listing_host(event),
            "next_shows": next_shows,
            "venue_show_count": venue_show_count,
            "title_line": title_line,
            "headliner": headliner,
            "openers": openers,
            "lineup_label": lineup_label,
            "acts": acts,
            "links": outbound_links(event),
            "artist_previews": event_artist_previews(event),
            "is_past": is_past,
            "canonical": settings.SITE_URL.rstrip("/") + request.path,
            "meta": get_meta(title=share_title(event), description=description, url=request.build_absolute_uri()),
        },
    )
