"""
the test runner drops credential-shaped environment variables and refuses an
outside connection. youtube and last.fm were left out of the old hand-kept list.
"""

import socket

from core.test_runner import drop_credentials, install_offline_guard, is_credential
from django.test import SimpleTestCase

# example.com, so the refusal doesn't depend on dns
OUTSIDE = "93.184.216.34"


class CredentialNamesTestCase(SimpleTestCase):
    def test_a_new_api_key_is_a_credential_without_being_listed(self):
        self.assertTrue(is_credential("YOUTUBE_API_KEY"))
        self.assertTrue(is_credential("LASTFM_API_KEY"))
        self.assertTrue(is_credential("FUTURE_SERVICE_API_KEY"))
        self.assertTrue(is_credential("GOOGLE_SERVICE_ACCOUNT_JSON"))
        self.assertTrue(is_credential("APPLE_MUSIC_PREVIEWS"))
        self.assertFalse(is_credential("DJANGO_SECRET_KEY"))
        self.assertFalse(is_credential("DATABASE_URL"))
        self.assertFalse(is_credential("PATH"))

    def test_drop_removes_the_keys_the_old_list_missed(self):
        env = {
            "YOUTUBE_API_KEY": "yt",
            "LASTFM_API_KEY": "lf",
            "FUTURE_SERVICE_API_KEY": "new",
            "DJANGO_SECRET_KEY": "keep",
            "PATH": "/usr/bin",
        }
        removed = drop_credentials(env)
        self.assertCountEqual(
            removed, ["YOUTUBE_API_KEY", "LASTFM_API_KEY", "FUTURE_SERVICE_API_KEY"]
        )
        self.assertEqual(env["DJANGO_SECRET_KEY"], "keep")
        self.assertEqual(env["PATH"], "/usr/bin")


class OfflineGuardTestCase(SimpleTestCase):
    def test_an_outside_connection_is_refused(self):
        install_offline_guard()
        with self.assertRaises(AssertionError) as raised:
            socket.create_connection((OUTSIDE, 80), timeout=3)
        message = str(raised.exception)
        self.assertIn(OUTSIDE, message)
        self.assertIn("mock the client", message)

    def test_localhost_is_not_refused_by_the_guard(self):
        install_offline_guard()
        with self.assertRaises(OSError) as raised:
            socket.create_connection(("127.0.0.1", 1), timeout=2)
        self.assertNotIsInstance(raised.exception, AssertionError)
