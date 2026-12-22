"""
each play button names its own analytics service. preview_played used to fall through
to "spotify" for anything that wasn't apple music or youtube, so bandcamp plays were
counted as spotify (9013127).
"""

import re
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "core" / "templates"
PREVIEW_JS = ROOT / "core" / "static" / "core" / "js" / "artist_preview.js"

# the class on the anchor, and the service preview_played must record for it
SERVICES = {
    "spotify-play": "spotify",
    "apple-play": "apple_music",
    "youtube-play": "youtube",
    "bandcamp-play": "bandcamp",
}

ANCHOR = re.compile(r"<a\b[^>]*\bclass=\"([^\"]*)\"[^>]*>", re.DOTALL)


class PlayButtonServiceTestCase(SimpleTestCase):
    def test_every_play_button_names_its_service(self):
        found = []
        for path in sorted(TEMPLATES.rglob("*.html")):
            for match in ANCHOR.finditer(path.read_text()):
                classes = match.group(1).split()
                play = [name for name in classes if name in SERVICES]
                if not play:
                    continue
                tag = match.group(0)
                service = SERVICES[play[0]]
                found.append((path.name, play[0]))
                self.assertIn(
                    f'data-service="{service}"',
                    tag,
                    f'{path.relative_to(ROOT)} {play[0]} must say data-service="{service}", '
                    "not leave the click handler to guess",
                )
        self.assertCountEqual(
            {item[1] for item in found},
            set(SERVICES),
            "a play class disappeared from the templates",
        )

    def test_the_click_handler_does_not_guess_spotify(self):
        js = PREVIEW_JS.read_text()
        self.assertIn("button.dataset.service", js)
        self.assertNotIn(': "spotify"', js)
        self.assertNotIn(": 'spotify'", js)
