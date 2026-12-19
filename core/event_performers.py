"""
links an event to the artists and bands its Artists text names (EventPerformer), for
import_artists_from_events and fetch_events:

    records = names_to_records()          # once per run
    link_from_names(event, records)

a name links only when exactly one artist or band has it (compared normalized). the
event's links from names are replaced; an editor's are kept, and keep their order.
"""

from collections import defaultdict

from django.db import transaction
from django.db.models import Q

from core.artist_matching import normalize
from core.artist_names import billing, clean_name, event_artist_names, name_parts, occasion_prefix
from core.models import Artist, Band, Event, EventPerformer

Source = EventPerformer.Source


def names_to_records():
    """
    {name_key: the one artist or band with it}; a key two records share maps to none. an act
    held for review links to nothing until it's marked ready
    """
    found = defaultdict(list)
    for model in (Artist, Band):
        for record in model.objects.filter(needs_review=False).only("pk", "name", "name_key"):
            found[record.name_key].append(record)
    return {key: records[0] for key, records in found.items() if len(records) == 1}


def performers_named(event, records):
    """
    the records the event names, in order, without repeats: its title's names first (where
    every source puts the headliner, leaving it out of the artists text), then its artists
    text's, as the spotify matching reads them (core/artist_names.event_artist_names)
    """
    named, seen = [], set()
    for name in event_artist_names(event):
        for record in records_named(name, records):
            if (type(record), record.pk) not in seen:
                seen.add((type(record), record.pk))
                named.append(record)
    return named


def records_named(name, records):
    """
    the records one name is: itself; a known name then words naming an occasion ("Built to
    Spill Fall 2026 Tour"); or, when it's neither, the acts of a duo billing ("Louis Cole &
    Chiquita Magic"), those that are records
    """
    key = normalize(name)
    record = records.get(key) or records.get(occasion_prefix(key, records) or "")
    if record is not None:
        return [record]
    return [records[normalize(part)] for part in name_parts(name) if normalize(part) in records]


def performer_keys(event):
    return {(p.artist_id, p.band_id) for p in event.performers.all()}


def link_piece(piece, pages):
    """
    [(text, url or None)] for one name-sized piece of text: the name it is, when that's a
    performer's ("Pixies (DJ Set)"), or the performer's name it starts with ("Built to Spill
    Fall 2026 Tour"), linked; the rest plain
    """
    clean = clean_name(piece)
    start = piece.find(clean) if clean else -1
    if start < 0:
        return [(piece, None)]
    key = normalize(clean)
    url = pages.get(key)
    if url is None:
        prefix = occasion_prefix(key, pages)
        words = clean.split(" ")
        for n in range(1, len(words)) if prefix else ():
            if normalize(" ".join(words[:n])) == prefix:
                clean, url = " ".join(words[:n]), pages[prefix]
                break
    if url is None:
        return duo_parts(piece, clean, start, pages)
    end = start + len(clean)
    return [part for part in ((piece[:start], None), (piece[start:end], url), (piece[end:], None)) if part[0]]


def duo_parts(piece, clean, start, pages):
    """"Louis Cole & Chiquita Magic": each act of a duo billing linked, when it's a performer"""
    parts, cursor = [], start
    for part in name_parts(clean):
        at = piece.find(part, cursor)
        url = pages.get(normalize(part))
        if at < 0 or url is None:
            continue
        parts += [(piece[cursor:at], None), (part, url)]
        cursor = at + len(part)
    if not parts:
        return [(piece, None)]
    return [part for part in [(piece[:start], None), *parts, (piece[cursor:], None)] if part[0]]


def performer_pages(event):
    """
    {name_key: page} for the event's performers that have a page: an act awaiting an editor's
    review has none. {} for an unsaved event
    """
    if not event.pk:
        return {}
    pages = {}
    for performer in event.performers.select_related("artist", "band"):
        if not performer.act.needs_review:
            pages[performer.act.name_key] = performer.act.get_absolute_url()
    return pages


def lineup(event):
    """
    (label, [(name, page or None)]) for the event page's facts: the performers in billing
    order, each linked to its page as the venue is; an act awaiting an editor's review shows
    its name without one. the label names the kind when there's one act ("Band", "Artist")
    """
    if not event.pk:
        return "", []
    acts = [performer.act for performer in event.performers.select_related("artist", "band")]
    acts = [act for act in acts if act is not None]
    if not acts:
        return "", []
    label = ("Band" if isinstance(acts[0], Band) else "Artist") if len(acts) == 1 else "Lineup"
    return label, [(act.name, None if act.needs_review else act.get_absolute_url()) for act in acts]


def linked_billing(event):
    """
    (title line, headliner parts, [opener parts]) for the event's page, each a list of
    (text, url or None): the billing the listing shows (core/artist_names.billing), with each
    name that is a performer's, or starts with one ("Built to Spill Fall 2026 Tour"), linked
    """
    title_line, headliner, openers = billing(event)
    pages = performer_pages(event)
    if not pages:
        return title_line, [(headliner, None)], [[(name, None)] for name in openers]
    return title_line, link_piece(headliner, pages), [link_piece(name, pages) for name in openers]


def rebake(event):
    """the event's stored listing, rendered again with its performers' links"""
    from core.utils_event_caching import bake_event_html

    Event.all_objects.filter(pk=event.pk).update(baked_html_template=bake_event_html(event))


def rebake_events_of(acts):
    """
    re-renders the upcoming events these artists and bands perform in, whose listings bake in
    the act's play buttons: after an act's Bandcamp player or address changes, or it's held
    or marked ready. one place for every change that alters a button. returns how many
    """
    from django.utils import timezone

    artists = [act.pk for act in acts if isinstance(act, Artist)]
    bands = [act.pk for act in acts if isinstance(act, Band)]
    if not artists and not bands:
        return 0
    events = Event.all_objects.filter(starttime__gte=timezone.now()).filter(
        Q(performers__artist__in=artists) | Q(performers__band__in=bands)
    ).distinct()
    count = 0
    for event in events:
        rebake(event)
        count += 1
    return count


def link_from_names(event, records=None):
    """
    replaces the event's links from names, re-rendering its listing when they change;
    returns the records it's linked to
    """
    records = names_to_records() if records is None else records
    named = performers_named(event, records)
    before = performer_keys(event)
    with transaction.atomic():
        event.performers.filter(source=Source.NAMES).delete()
        editors = {(p.artist_id, p.band_id) for p in event.performers.all()}
        linked = []
        for position, record in enumerate(named):
            key = (record.pk, None) if isinstance(record, Artist) else (None, record.pk)
            if key in editors:
                continue
            EventPerformer.objects.create(
                event=event, order=position, source=Source.NAMES,
                artist=record if isinstance(record, Artist) else None,
                band=record if isinstance(record, Band) else None,
            )
            linked.append(record)
    if performer_keys(event) != before:
        rebake(event)
    return linked


def remember_events(sender, instance, **kwargs):
    """before an artist or band is deleted, the events whose listings link to it"""
    instance._performed_event_ids = list(instance.performances.values_list("event_id", flat=True))


def rebake_remembered_events(sender, instance, **kwargs):
    """after the deletion, those listings without the dead link"""
    for event in Event.all_objects.filter(pk__in=getattr(instance, "_performed_event_ids", [])):
        rebake(event)


def connect_signals():
    """called from CoreConfig.ready: deleting an act, one or many, re-renders its events"""
    from django.db.models.signals import post_delete, pre_delete

    for model in (Artist, Band):
        pre_delete.connect(remember_events, sender=model, dispatch_uid=f"remember-events-{model.__name__}")
        post_delete.connect(rebake_remembered_events, sender=model, dispatch_uid=f"rebake-events-{model.__name__}")


def relink_events_naming(acts):
    """
    links the approved events that name any of these acts (by their names, as listings read
    them): after an act held for review is marked ready. returns how many events link to one
    """
    keys = {act.name_key for act in acts}
    if not keys:
        return 0
    records, linked = names_to_records(), 0
    for event in Event.objects.all():
        if keys & {normalize(name) for name in event_artist_names(event)}:
            link_from_names(event, records)
            linked += event.performers.filter(Q(artist__in=[a for a in acts if isinstance(a, Artist)]) | Q(band__in=[a for a in acts if isinstance(a, Band)])).exists()
    return linked
