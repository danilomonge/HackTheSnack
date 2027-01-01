"""Photo and description of a recipe."""

from types import SimpleNamespace

import pytest

from backend.data_base_manager import api_client, session
from backend.data_base_manager.product_details_manager import ProductDetailsManager
from frontend.src.views.recipe_details_ui import MAX_PHOTO_BYTES, RecipeDetailsUI
from frontend.src.views.recipes_view import RecipesView


class Page:
    width = 1200

    def __init__(self):
        self.overlay = []

    def update(self):
        pass


@pytest.fixture
def api(monkeypatch):
    """The details the API holds, and the calls that change them."""
    state = SimpleNamespace(details={"description": "", "photoVersion": None, "editable": True}, calls=[])
    monkeypatch.setattr(ProductDetailsManager, "find", staticmethod(lambda id_: dict(state.details)))
    monkeypatch.setattr(ProductDetailsManager, "describe", staticmethod(lambda id_, text: state.calls.append(text)))
    monkeypatch.setattr(ProductDetailsManager, "upload_url", staticmethod(lambda id_: "http://api.test/ticket"))
    monkeypatch.setattr(ProductDetailsManager, "photo_url", staticmethod(lambda id_, v: f"photo-{id_}-{v}"))
    return state


def opened(on_photo_change=None):
    ui = RecipeDetailsUI(Page(), 7, "SPREAD", on_photo_change)
    ui.load()
    return ui


def texts(control):
    for child in getattr(control, "controls", None) or []:
        yield getattr(child, "text", None) or getattr(child, "value", None) or getattr(child, "src", None)
        yield from texts(child)


def test_visitors_see_the_details_but_no_buttons(api):
    api.details = {"description": "Good on toast.", "photoVersion": 3, "editable": False}
    assert list(texts(opened().column)) == ["photo-7-3", "Good on toast."]
    api.details = {"description": "", "photoVersion": None, "editable": False}
    assert not opened().column.visible


def test_a_recipe_opens_without_details_if_they_cannot_be_loaded(monkeypatch):
    def fail(id_):
        raise ConnectionError

    monkeypatch.setattr(ProductDetailsManager, "find", staticmethod(fail))
    assert not opened().column.visible


def test_the_owner_writes_a_description(api):
    ui = opened()
    ui.edit()
    ui.field.value = "  Stir well. "
    ui.save_description()
    assert api.calls == ["Stir well."]
    assert "Stir well." in texts(ui.column) and "Edit description" in texts(ui.column)


def test_a_failed_save_keeps_the_text(api, monkeypatch):
    def refuse(id_, text):
        raise session.LoginRequired

    monkeypatch.setattr(ProductDetailsManager, "describe", staticmethod(refuse))
    ui = opened()
    ui.edit()
    ui.field.value = "Stir well."
    ui.save_description()
    assert ui.field.value == "Stir well." and "log in" in ui.message


def test_a_photo_is_uploaded_and_shown_in_the_list(api):
    changes = []
    ui = opened(lambda id_, version: changes.append((id_, version)))
    uploads = []
    ui._picker().upload = uploads.extend
    ui.on_photo_chosen(SimpleNamespace(files=[SimpleNamespace(name="a.jpg", size=5, id=1)]))
    assert (uploads[0].name, uploads[0].upload_url, uploads[0].method) == ("a.jpg", "http://api.test/ticket", "PUT")

    api.details["photoVersion"] = 1
    ui.on_upload(SimpleNamespace(error=None, progress=0.5))
    assert changes == []
    ui.on_upload(SimpleNamespace(error=None, progress=1.0))
    assert changes == [(7, 1)] and "photo-7-1" in texts(ui.column) and ui.message == ""


def test_unusable_photos_are_explained(api):
    ui = opened()
    ui.on_photo_chosen(SimpleNamespace(files=[SimpleNamespace(name="a.jpg", size=MAX_PHOTO_BYTES + 1, id=1)]))
    assert "too large" in ui.message
    ui.on_upload(SimpleNamespace(error="415", progress=None))
    assert "JPEG or PNG" in ui.message


def test_cards_show_the_photo_or_the_general_picture(api):
    view = RecipesView(Page())
    view.recipe_titles = {"SPREAD": 7, "BREAD": 8}
    view.filtered_titles = ["SPREAD"]
    view.on_photo_change(7, 2)
    assert view.card_image("SPREAD").src == "photo-7-2"
    assert view.card_image("BREAD").src == "recipe_img.webp"
    view.on_photo_change(7, None)
    assert view.card_image("SPREAD").src == "recipe_img.webp"


def test_only_details_are_requested_with_the_login(monkeypatch):
    seen = []

    def fake_get(url, params=None, timeout=None, headers=None):
        seen.append(headers)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"data": {"5": 2}})

    monkeypatch.setattr(api_client.httpx, "get", fake_get)
    session.start("secret", "maria")
    try:
        assert ProductDetailsManager.photo_versions() == {5: 2}
        ProductDetailsManager.find(5)
    finally:
        session.clear()
    assert seen == [None, {"Authorization": "Bearer secret"}]
