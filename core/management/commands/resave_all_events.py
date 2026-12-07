"""
re-renders the stored listing html of every event, after a change to core/event.html:

    python manage.py resave_all_events
    python manage.py resave_all_events --upcoming   # today's and later shows only

--upcoming re-renders without saving each event (one update a row), which is what a pull
request's preview runs: its data is a copy of the live site's, and only upcoming shows list.
"""

from django.core.management.base import BaseCommand
from tqdm import tqdm

from core.models import Event
from core.utils_datemath import beginning_of_day, get_current_new_york_datetime
from core.utils_event_caching import bake_event_html


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--upcoming", action="store_true", help="only today's and later events, rendered without a full save")

    def handle(self, *args, **options):
        if options["upcoming"]:
            events = Event.all_objects.select_related("venue").filter(starttime__gte=beginning_of_day(get_current_new_york_datetime()))
            count = 0
            for event in tqdm(events, total=events.count()):
                Event.all_objects.filter(pk=event.pk).update(baked_html_template=bake_event_html(event))
                count += 1
            print(f"done: {count} upcoming events")
            return
        # all_objects, not objects: unapproved events need fresh html for when they are approved
        for event in tqdm(Event.all_objects.all()):
            event.save()
        print("done")
