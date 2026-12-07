"""
a venue's own page at /venues/<slug> (add-venue-pages): the room's show bill. the name, one
line of facts (room, place, sub-region, distance, ages), its genres, "Website" and
"Directions", then every upcoming approved show night by night beside what musicians and fans
need to know.

only new england's venues have pages, as only their shows are listed; a closed one (marked
inactive) answers 404. no map is drawn: the google places display terms aren't settled, so
the location is text and a link out to google maps.
"""

import datetime

from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from core.artist_names import billing
from core.geo_filters import area_q, new_england_q
from core.location import format_miles, location_from_request, miles
from core.models import Event, GeoArea, Venue
from core.opengraph import get_meta
from core.utils_datemath import beginning_of_day, get_current_new_york_datetime


def sub_region(venue):
    """the massachusetts sub-region the venue is in (each venue is in one), or None"""
    if venue.state.upper() != "MA":
        return None
    for area in GeoArea.objects.filter(kind=GeoArea.Kind.METRO).exclude(group=""):
        if Venue.objects.filter(pk=venue.pk).filter(area_q(area)).exists():
            return area
    return None


def nights(venue):
    """the bill: each upcoming approved show with its headliner and openers, in order"""
    today = beginning_of_day(get_current_new_york_datetime())
    shows = Event.objects.filter(venue=venue, starttime__gte=today).order_by("starttime", "same_time_order_override", "pk")
    tomorrow = today + datetime.timedelta(days=1)
    bill = []
    for event in shows:
        _, headliner, openers = billing(event)
        bill.append({"event": event, "headliner": headliner, "openers": openers, "tonight": event.starttime < tomorrow})
    return bill


def yes_no(value):
    """a yes-or-no fact, drawn only when it's known"""
    return {True: "Yes", False: "No"}.get(value, "")


def playing_here(venue):
    """
    [(label, value, url)] for musicians: only the fields the venue has. how to book it is on
    its artist view (core/views/venue_booking.py, add-venue-list), not here
    """
    fields = [
        ("Open mic", yes_no(venue.open_mic), ""),
        ("Books", venue.genre_notes, ""),
        ("Niche", venue.niche_notes, ""),
        ("Size", venue.get_size_display() if venue.size else "", ""),
    ]
    return [field for field in fields if field[1]]


def getting_here(venue):
    """[(label, value, url)] for fans: only the fields the venue has"""
    fields = [
        ("Where", venue.location, ""),
        ("Ages", venue.age_policy, ""),
        ("Access", venue.accessibility_notes, ""),
        ("Family-friendly", yes_no(venue.family_friendly), ""),
        ("LGBTQ+-friendly", yes_no(venue.lgbtq_friendly), ""),
        ("Website", venue.website.split("//", 1)[-1].rstrip("/") if venue.website else "", venue.website),
    ]
    return [field for field in fields if field[1]]


def distance_from(venue, location):
    """"4.6 mi away" from the visitor's location, or "" without one or a located venue"""
    if location is None:
        return ""
    latitude, longitude = venue.exact_location
    if latitude is None or longitude is None:
        return ""
    return format_miles(miles(location.point, (latitude, longitude)))


def genre_pills(venue):
    """the genres the venue lists, as pills, without the sheet's "ALL" """
    return [g.strip() for g in venue.genres if g.strip() and g.strip().casefold() != "all"]


def head_context(request, venue):
    """
    what the head both views share needs (core/venue_head.html): the room, the place and its
    sub-region, the genres and the distance from the visitor
    """
    area = sub_region(venue)
    return {
        "venue": venue,
        "room": " ".join(bit for bit in (venue.get_size_display().split(" (")[0] if venue.size else "", venue.venue_type.lower() if venue.size else venue.venue_type) if bit),
        "place": ", ".join(bit for bit in (venue.neighborhood, venue.city_town, venue.state) if bit),
        "area": area,
        # "MA: North of the Charles": the state is already in the line
        "area_label": area.label.split(": ", 1)[-1] if area else "",
        "genre_pills": genre_pills(venue),
        "distance": distance_from(venue, location_from_request(request)),
    }


def venue_with_a_page(slug):
    """the venue at this slug, or 404: only new england's, and not one marked inactive"""
    venue = get_object_or_404(Venue.objects.filter(new_england_q()), slug=slug)
    # a venue marked inactive (closed, or not a music room) has no page; unknown status does
    if venue.is_active is False:
        raise Http404("no such venue")
    return venue


def venue_page(request, slug):
    venue = venue_with_a_page(slug)
    bill = nights(venue)
    head = head_context(request, venue)
    # booking itself is on the artist view, one tab away
    booking_link = reverse("venue_booking", kwargs={"slug": venue.slug}) if venue.open_booking else ""
    description = f"{venue.name}, {head['place']}: upcoming shows" + (", and how to book it." if venue.open_booking else ".")
    return render(
        request,
        "core/venue.html",
        {
            **head,
            "tab": "fans",
            "booking_link": booking_link,
            "bill": bill,
            "playing_here": playing_here(venue),
            "getting_here": getting_here(venue),
            "canonical": settings.SITE_URL.rstrip("/") + request.path,
            "meta": get_meta(title=f"{venue.name}, {venue.city_town or venue.state} | {settings.SITE_NAME}", description=description, url=request.build_absolute_uri()),
        },
    )
