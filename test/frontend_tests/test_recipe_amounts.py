"""The recipe dialog: amounts for a chosen total, and one dialog for all recipes."""

import pytest

from backend.data_base_manager.product_details_manager import ProductDetailsManager
from frontend.src.views import recipes_view
from frontend.src.views.recipes_view import RecipesView, parse_total, scaled_amount

@pytest.fixture(autouse=True)
def no_details(monkeypatch):
    monkeypatch.setattr(ProductDetailsManager, "find", staticmethod(lambda id_: {}))


RECIPE = {"SUGAR": {"mean": 73.0, "variation": 0}, "SALT": {"mean": 27.0, "variation": 1.5}}


class Page:
    width = 1200

    def __init__(self):
        self.overlay = []

    def update(self):
        pass


@pytest.mark.parametrize("text, total", [
    ("250", 250.0), (" 1,5 ", 1.5), ("0", None), ("-5", None), ("", None), ("abc", None),
    ("nan", None), ("inf", None), ("100001", None),
])
def test_total_amount_is_checked(text, total):
    assert parse_total(text) == total


def test_amounts_are_scaled_to_the_total():
    assert scaled_amount(73.0, 100) == "73.0g"
    assert scaled_amount(12.34, 100) == "12.34g"
    assert scaled_amount(12.34, 1000) == "123.4g"


def _amounts(controls):
    return [row.content.controls[1].value for row in controls]


def test_typing_a_total_recalculates_the_ingredients(monkeypatch):
    monkeypatch.setattr(
        recipes_view.Translation, "get_all_evaluations", staticmethod(lambda *a, **k: {"2026-01-01": RECIPE})
    )
    page = Page()
    view = RecipesView(page)
    view.recipe_titles = {"PEANUT BUTTER": 1}
    view.open_recipe_overlay(1)
    main = view.recipe_overlay.content.content.content.controls[1].content.controls[0].content
    field, amounts = main.controls[2], main.controls[3]
    assert _amounts(amounts.controls) == ["73.0g", "27.0g (±1.5g)"]

    field.value = "500"
    field.on_change(None)
    assert _amounts(amounts.controls) == ["365.0g", "135.0g (±7.5g)"]

    field.value = "x"
    field.on_change(None)
    assert field.error_text and _amounts(amounts.controls)[0] == "365.0g"


def test_the_recipe_dialog_is_reused(monkeypatch):
    monkeypatch.setattr(
        recipes_view.Translation, "get_all_evaluations", staticmethod(lambda *a, **k: {"2026-01-01": RECIPE})
    )
    page = Page()
    view = RecipesView(page)
    view.open_recipe_overlay(1)
    view.close_overlay()
    view.open_recipe_overlay(1)
    assert len(page.overlay) == 1 and view.recipe_overlay.open
