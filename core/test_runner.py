"""
runs the tests without the developer's api keys from .env, and refuses any connection
that isn't to this machine.

a key left set used to send a test to the real service (a set
GOOGLE_SERVICE_ACCOUNT_JSON read the sheet with the sheets api instead of the mocked
gog, 8a4c8f4). the names to drop were a list each new service had to remember, and
youtube (385883d) and last.fm (35c5e16) never joined it. a name is dropped when it
looks like a credential, so the next key is dropped too.
"""

import ipaddress
import os
import socket

from django.test.runner import DiscoverRunner

# a name ending in one of these is a credential or a switch that turns a real
# service on. django's own secret key does not match any of them.
CREDENTIAL_SUFFIXES = (
    "_API_KEY",
    "_CLIENT_ID",
    "_CLIENT_SECRET",
    "_PRIVATE_KEY",
    "_ACCESS_KEY_ID",
    "_SECRET_ACCESS_KEY",
    "_PREVIEWS",
    "_SERVICE_ACCOUNT_JSON",
)


def is_credential(name):
    return name.endswith(CREDENTIAL_SUFFIXES)


def drop_credentials(environ=None):
    """removes credential-shaped names. returns the names it removed."""
    environ = os.environ if environ is None else environ
    removed = [name for name in list(environ) if is_credential(name)]
    for name in removed:
        environ.pop(name, None)
    return removed


def _host_is_local(host):
    if isinstance(host, bytes):
        try:
            host = host.decode()
        except UnicodeDecodeError:
            return False
    if host in ("localhost", "127.0.0.1", "::1", ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _guarded(original):
    def connect(self, address):
        # a unix-socket address is a path, not a host
        host = address[0] if isinstance(address, tuple) and address else None
        if not isinstance(address, tuple) or _host_is_local(host):
            return original(self, address)
        raise AssertionError(
            f"a test tried to connect to {host}. tests never touch the network: "
            "mock the client, or replay a fixture with the keys stripped."
        )

    return connect


def install_offline_guard():
    """refuses socket.connect to anything but this machine. idempotent."""
    current = socket.socket.connect
    if getattr(current, "_offline_guard", False):
        return
    guarded = _guarded(current)
    guarded._offline_guard = True
    socket.socket.connect = guarded


class TestRunner(DiscoverRunner):
    # the name matches pytest's test classes, and this module matches test_*.py
    __test__ = False

    def setup_test_environment(self, **kwargs):
        drop_credentials()
        install_offline_guard()
        super().setup_test_environment(**kwargs)
