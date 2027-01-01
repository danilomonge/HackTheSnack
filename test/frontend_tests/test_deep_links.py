"""A link or reload of one page of the web app opens that page."""

import importlib
import sys
import types

import flet as ft
import pytest


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(ft, "app", lambda *args, **kwargs: None)
    return importlib.import_module("main")


@pytest.mark.parametrize("url, route", [
    ("https://example.org/app/#/statistics", "/statistics"),
    ("https://example.org/app/?v=1#/recipes", "/recipes"),
    ("https://example.org/app/", "/"),
    ("https://example.org/app/#/nowhere", "/"),
])
def test_web_route_comes_from_the_address(app, monkeypatch, url, route):
    monkeypatch.setitem(sys.modules, "flet_js", types.SimpleNamespace(documentUrl=url))
    assert app.initial_route("/") == route


def test_desktop_uses_the_page_route(app, monkeypatch):
    monkeypatch.setitem(sys.modules, "flet_js", None)  # not importable
    assert app.initial_route("/about") == "/about"
    assert app.initial_route("") == "/"


def test_every_page_has_its_own_title(app):
    titles = [app.page_title(route) for route in app.ROUTES]
    assert len(set(titles)) == len(app.ROUTES)
    assert app.page_title("/") == "Hack The Snack"
