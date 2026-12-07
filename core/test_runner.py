"""
runs the tests without the developer's api keys from .env, as ci runs them: tests mock
every service, and a key left set would send a test to the real one (a set
GOOGLE_SERVICE_ACCOUNT_JSON reads the sheet with the sheets api instead of the mocked gog).

it also builds the stylesheet the browser tests need (redesign-screens-with-tailwind): once, when
tailwind's program is there and the built file is older than its sources. tests never download
the program. without it and without a built stylesheet, the browser tests are skipped with the
command to run (core/tests/browser.py), and every other test runs.
"""

import os
import subprocess
from pathlib import Path

from django.conf import settings
from django.test.runner import DiscoverRunner

KEYS = (
    "ANTHROPIC_API_KEY",
    "TICKETMASTER_API_KEY",
    "EVENTBRITE_API_KEY",
    "SEATGEEK_CLIENT_ID",
    "SEATGEEK_CLIENT_SECRET",
    "GOOGLE_PLACES_API_KEY",
    "GOOGLE_SERVICE_ACCOUNT_JSON",
    "SPOTIFY_CLIENT_ID",
    "SPOTIFY_CLIENT_SECRET",
    "APPLE_MUSIC_TEAM_ID",
    "APPLE_MUSIC_KEY_ID",
    "APPLE_MUSIC_PRIVATE_KEY",
    "APPLE_MUSIC_PREVIEWS",
    "YOUTUBE_API_KEY",
    "YOUTUBE_PREVIEWS",
    "LASTFM_API_KEY",
    "LASTFM_API_SECRET",
    "POSTHOG_PERSONAL_API_KEY",
    "RC_DEVELOPER_INTERNAL_TOKEN",
    "RENDER_DATABASE_URL",
    "RENDER_SPOTIFY_CLIENT_ID",
    "RENDER_SPOTIFY_CLIENT_SECRET",
)

# set when the browser tests can't have a stylesheet: an environment variable, so test
# processes started for --parallel see it too
NO_STYLESHEET = "STYLESHEET_UNAVAILABLE"
BUILD_COMMAND = "venv/bin/python manage.py tailwind build"


def stylesheet_sources():
    """
    the files tailwind reads: the two stylesheets, and where class names are (the @source
    lines in styles/site.css)
    """
    root = Path(settings.BASE_DIR).parent
    core = root / "core"
    yield from (root / "styles").glob("*.css")
    yield from (core / "templates").rglob("*.html")
    yield from core.glob("*.py")
    yield from (core / "templatetags").glob("*.py")
    yield from (core / "static" / "core" / "js").glob("*.js")


def is_stale(built, sources):
    if not built.exists():
        return True
    built_at = built.stat().st_mtime
    return any(source.stat().st_mtime > built_at for source in sources)


def ensure_stylesheet(run=subprocess.run):
    """
    builds the stylesheet when it's missing or older than its sources and the program is
    there; returns why the browser tests can't run, or None when they can
    """
    from django_tailwind_cli.config import get_config

    config = get_config()
    entry = config.css_entries[0]
    if not Path(config.cli_path).exists():
        if entry.dist_css.exists():
            # built before, by hand or by an earlier run: maybe stale, but better than nothing
            return None
        return f"the stylesheet isn't built and tailwind's program isn't installed: run `{BUILD_COMMAND}`"
    if is_stale(entry.dist_css, list(stylesheet_sources())):
        run(config.get_build_cmd(entry), check=True, capture_output=True)
    return None


class TestRunner(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        for key in KEYS:
            os.environ.pop(key, None)
        super().setup_test_environment(**kwargs)
        reason = ensure_stylesheet()
        if reason:
            os.environ[NO_STYLESHEET] = reason
            print(f"skipping the browser tests: {reason}")
        else:
            os.environ.pop(NO_STYLESHEET, None)
