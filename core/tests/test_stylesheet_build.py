"""
the test runner builds the stylesheet the browser tests need, and skips them without it
(core/test_runner.py, redesign-screens-with-tailwind task 2.7). tailwind's program is never run
here: get_config and the build are stand-ins
"""

import os
import shutil
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import SkipTest, mock

from django.test import SimpleTestCase

from core import test_runner
from core.tests.browser import BrowserTestCase


class EnsureStylesheetTestCase(SimpleTestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.source = self.folder / "site.css"
        self.source.write_text("@import 'tailwindcss';")
        self.program = self.folder / "tailwindcss"
        self.built = self.folder / "out.css"
        self.runs = []

    def ensure(self, program_exists=True):
        if program_exists:
            self.program.write_text("")
        entry = SimpleNamespace(dist_css=self.built)
        config = SimpleNamespace(
            cli_path=self.program, css_entries=[entry], get_build_cmd=lambda entry: ["tailwindcss", "build"]
        )
        with mock.patch("django_tailwind_cli.config.get_config", return_value=config), mock.patch.object(
            test_runner, "stylesheet_sources", return_value=iter([self.source])
        ):
            return test_runner.ensure_stylesheet(run=lambda command, **kwargs: self.runs.append(command))

    def age(self, path, seconds):
        when = time.time() - seconds
        os.utime(path, (when, when))

    def test_built_when_missing(self):
        self.assertIsNone(self.ensure())
        self.assertEqual(self.runs, [["tailwindcss", "build"]])

    def test_built_when_older_than_a_source(self):
        self.built.write_text("")
        self.age(self.built, 60)
        self.assertIsNone(self.ensure())
        self.assertEqual(len(self.runs), 1)

    def test_not_rebuilt_when_up_to_date(self):
        self.age(self.source, 60)
        self.built.write_text("")
        self.assertIsNone(self.ensure())
        self.assertEqual(self.runs, [])

    def test_no_program_and_nothing_built(self):
        reason = self.ensure(program_exists=False)
        self.assertIn("manage.py tailwind build", reason)
        self.assertEqual(self.runs, [])

    def test_no_program_but_built_before(self):
        self.built.write_text("")
        self.assertIsNone(self.ensure(program_exists=False))
        self.assertEqual(self.runs, [])


class BrowserTestsSkippedTestCase(SimpleTestCase):
    def test_skipped_with_the_command_to_run(self):
        reason = "the stylesheet isn't built: run `venv/bin/python manage.py tailwind build`"
        with mock.patch.dict(os.environ, {test_runner.NO_STYLESHEET: reason}):
            with self.assertRaisesRegex(SkipTest, "manage.py tailwind build"):
                BrowserTestCase.setUpClass()

    def test_the_sources_are_the_ones_tailwind_reads(self):
        sources = {path.name for path in test_runner.stylesheet_sources()}
        for name in ("site.css", "tokens.css", "base.html", "event.html", "event_actions.py", "saved_shows.js"):
            self.assertIn(name, sources)
