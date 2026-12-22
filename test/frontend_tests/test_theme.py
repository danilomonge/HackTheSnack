"""The app is light only, whatever the system theme."""

import importlib
from unittest.mock import MagicMock

import flet as ft


def test_page_ignores_a_dark_system_theme(monkeypatch):
    monkeypatch.setattr(ft, "app", lambda *args, **kwargs: None)
    app = importlib.import_module("main")
    monkeypatch.setattr(app.api_client, "warm_up", lambda *urls: None)
    page = MagicMock()
    page.route = "/"
    page.width = 1200
    page.views = []

    app.main(page)

    assert page.theme_mode == ft.ThemeMode.LIGHT
