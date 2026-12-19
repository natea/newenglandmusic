"""
the a–z index of bands and artists at /bands (add-act-index-and-search): every live act,
bands and artists together, grouped by first letter ("#" for digits and symbols, a leading
"The" ignored), each with its kind, home town and next upcoming show. acts held for review
aren't listed, nor are acts marked inactive, which keep their pages; /artists redirects here.
"""

import unicodedata
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import Min, Q
from django.http import HttpResponse
from django.shortcuts import redirect, render

from core.geo_filters import new_england_q
from core.models import Artist, Band
from core.opengraph import get_meta
from core.utils_datemath import beginning_of_day, get_current_new_york_datetime
from core.views.act_page import origin_of

LETTERS = ["#", *"ABCDEFGHIJKLMNOPQRSTUVWXYZ"]

# the countries musicbrainz gives as an act's area, shortened for the index's narrow columns
SHORT_AREAS = {"United States": "US", "United Kingdom": "UK"}


def sort_name(name):
    """the name as it's filed: "The Atlantics" under A"""
    name = name.strip()
    return name[4:].lstrip() if name.lower().startswith("the ") else name


def letter_of(name):
    """the index letter: the first letter, accents dropped ("É" under E), else "#" """
    first = unicodedata.normalize("NFKD", sort_name(name)[:1]).encode("ascii", "ignore").decode().upper()
    return first if first in LETTERS[1:] else "#"


def short_origin(act):
    """the act's town, or its musicbrainz area with "United States" as "US" """
    origin = origin_of(act)
    return SHORT_AREAS.get(origin, origin)


def live_acts():
    """every live band and artist, with next_show (its next upcoming approved show's start, or None)"""
    today = beginning_of_day(get_current_new_york_datetime())
    upcoming = Q(performances__event__is_approved=True, performances__event__starttime__gte=today)
    upcoming &= new_england_q(prefix="performances__event__venue__")
    acts = []
    for model in (Band, Artist):
        acts.extend(
            model.objects.filter(needs_review=False, is_inactive=False)
            .annotate(next_show=Min("performances__event__starttime", filter=upcoming))
            .only("name", "slug", "city_town", "state", "area")
        )
    acts.sort(key=lambda act: sort_name(act.name).casefold())
    return acts


def act_index(request):
    """
    the index, cached for ACT_INDEX_CACHE_SECONDS: its 3,750 entries took about a second to
    render on render.com (2026-11-16), and it holds nothing particular to a visitor. the key
    carries the new york date, so the next shows' dates roll over at midnight; an editor's
    change shows within the cache's lifetime
    """
    seconds = settings.ACT_INDEX_CACHE_SECONDS
    key = f"act-index:{get_current_new_york_datetime():%Y-%m-%d}"
    html = cache.get(key) if seconds else None
    if html is None:
        html = render_act_index(request).content
        if seconds:
            cache.set(key, html, seconds)
    return HttpResponse(html)


def render_act_index(request):
    groups = {letter: [] for letter in LETTERS}
    for act in live_acts():
        act.kind = "band" if isinstance(act, Band) else "artist"
        act.place = short_origin(act)
        groups[letter_of(act.name)].append(act)
    return render(
        request,
        "core/act_index.html",
        {
            # each letter is one run of entries under one guide line, its first and last names
            # as they're printed (redesign-screens-with-tailwind)
            "groups": [(letter, acts) for letter, acts in groups.items() if acts],
            "rail": [(letter, bool(acts)) for letter, acts in groups.items()],
            "count": sum(len(acts) for acts in groups.values()),
            "with_shows": sum(1 for acts in groups.values() for act in acts if act.next_show),
            # a next show within the week is set on the accent
            "soon_before": beginning_of_day(get_current_new_york_datetime()) + timedelta(days=7),
            # a show in another year carries its year
            "this_year": str(get_current_new_york_datetime().year),
            "meta": get_meta(
                url=request.path, title=f"Bands & artists | {settings.SITE_NAME}",
                description="Every band and artist on the site, A to Z, with their next show in the Northeast.",
            ),
        },
    )


def artists_index(request):
    # one index for both kinds: a visitor looks for a name, not a kind
    return redirect("act_index", permanent=True)


def without_trailing_slash(request):
    # /bands/ and /bands/pixies/ are common to type or paste; the pages live without the slash
    path = request.path.rstrip("/")
    query = request.META.get("QUERY_STRING")
    return redirect(f"{path}?{query}" if query else path, permanent=True)


def plural_address(request, kind, slug=None):
    # /band, /artist/pixies and /venue/obriens are natural guesses at the plural addresses
    return redirect(f"/{kind}s/{slug}" if slug else f"/{kind}s", permanent=True)
