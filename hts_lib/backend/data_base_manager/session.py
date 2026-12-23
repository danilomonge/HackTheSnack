"""The logged-in account. Reading is public; the API needs the token to change anything."""

from __future__ import annotations

_token = ""
_username = ""
#: Called after the API rejected the stored login (set by main.py).
on_expired = None


class LoginRequired(Exception):
    """The API refused a write because nobody is logged in (or the session expired)."""


class NotOwner(Exception):
    """The API refused a write because the product belongs to another account."""


def start(token: str, username: str) -> None:
    global _token, _username
    _token, _username = token, username


def clear() -> None:
    start("", "")


def expire() -> None:
    """Forgets a login the API no longer accepts and tells the app about it."""
    was_logged_in = bool(_token)
    clear()
    if was_logged_in and on_expired:
        on_expired()


def token() -> str:
    return _token


def username() -> str:
    return _username
