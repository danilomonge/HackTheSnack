"""Stored nutrition facts in the list of recipes."""

from types import SimpleNamespace

import pytest

from backend.data_base_manager import api_client
from backend.data_base_manager.product_details_manager import ProductDetailsManager
from frontend.src.views import recipes_view
from frontend.src.views.recipe_nutrition_ui import RecipeNutritionUI, amount
from frontend.src.views.recipes_view import RecipesView


def facts(kcal, incomplete=(), missing=(), **values):
    empty = dict.fromkeys(("fat", "carbs", "protein", "sodium"))
    return {**empty, "kcal": kcal, "incomplete": list(incomplete), "missing": list(missing), "missingShare": 4.0, **values}


NUTRITION = {
    1: facts(539.4, protein=6.0),
    2: facts(100.0, ["kcal"], ["AROMA"], protein=8.0),
    3: facts(42.0, protein=1.0),
}


class Page:
    width = 1200

    def __init__(self):
        self.overlay = []

    def update(self):
        pass


@pytest.fixture
def view():
    view = RecipesView(Page())
    view.recipe_titles = {"SPREAD": 1, "SOUP": 2, "COLA": 3, "UNKNOWN": 4}
    view.nutrition = NUTRITION
    return view


def texts(control):
    for child in getattr(control, "controls", None) or []:
        yield getattr(child, "value", None)
        yield from texts(child)


def test_amounts_say_when_data_is_missing():
    assert amount(NUTRITION[1], "kcal") == "539.4 kcal"
    assert amount(NUTRITION[2], "kcal") == "≥ 100.0 kcal"
    assert amount(NUTRITION[1], "fat") == "not available"
    assert amount(facts(0.0, ["kcal"]), "kcal") == "not available"


@pytest.mark.parametrize("order, expected", [
    ("Order added", ["SPREAD", "SOUP", "COLA", "UNKNOWN"]),
    # The soup may have more than 100 kcal, so it comes after the complete values.
    ("Fewest calories", ["COLA", "SPREAD", "SOUP", "UNKNOWN"]),
    ("Most protein", ["SOUP", "SPREAD", "COLA", "UNKNOWN"]),
])
def test_recipes_are_sorted(view, order, expected):
    view.sort_recipes(order)
    assert view.filtered_titles == expected
    view.filter_recipes("s")
    assert view.filtered_titles == [title for title in expected if "S" in title]


def test_cards_show_the_calories(view):
    assert [text.value for text in view.card_calories("SPREAD")] == ["539.4 kcal per 100 g"]
    assert view.card_calories("UNKNOWN") == []


def test_two_recipes_are_compared(view):
    ui = RecipeNutritionUI(view.page, 1, view.recipe_titles, NUTRITION)
    assert "539.4 kcal" in texts(ui.column) and "This recipe" not in texts(ui.column)
    assert list(ui.others) == ["SOUP", "COLA"]
    ui.compare("SOUP")
    shown = list(texts(ui.column))
    assert {"539.4 kcal", "≥ 100.0 kcal", "SOUP", "No data found for AROMA (4.0%)."} <= set(shown)


def test_the_list_works_without_nutrition_facts(monkeypatch):
    def offline(url, params=None, timeout=None):
        raise ConnectionError

    monkeypatch.setattr(api_client.httpx, "get", offline)
    assert ProductDetailsManager.nutrition() == {}
    answer = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"data": {"3": NUTRITION[3]}})
    monkeypatch.setattr(api_client.httpx, "get", lambda url, params=None, timeout=None: answer)
    assert ProductDetailsManager.nutrition() == {3: NUTRITION[3]}


def test_recipes_appear_before_photos_and_calories_arrive(monkeypatch):
    view = recipes_view.RecipesView(SimpleNamespace(update=lambda: None, width=1200))  # type: ignore[arg-type]
    seen = []
    monkeypatch.setattr(recipes_view.Translation, "collect_product_dict", lambda raise_errors: {"COLA": 1})
    monkeypatch.setattr(recipes_view.ProductDetailsManager, "photo_versions",
                        lambda: seen.append(len(view.recipes_row.controls)) or {})
    monkeypatch.setattr(recipes_view.ProductDetailsManager, "nutrition", lambda: {})
    view.load_recipes()
    assert seen == [1]


def test_failed_list_can_be_loaded_again(monkeypatch):
    def offline(raise_errors):
        raise OSError

    view = recipes_view.RecipesView(SimpleNamespace(update=lambda: None, width=1200))  # type: ignore[arg-type]
    monkeypatch.setattr(recipes_view.Translation, "collect_product_dict", offline)
    view.load_recipes()
    button = view.recipes_row.controls[0].controls[1]  # type: ignore[attr-defined]
    monkeypatch.setattr(recipes_view.Translation, "collect_product_dict", lambda raise_errors: {"COLA": 1})
    monkeypatch.setattr(recipes_view.ProductDetailsManager, "photo_versions", dict)
    monkeypatch.setattr(recipes_view.ProductDetailsManager, "nutrition", dict)
    button.on_click(None)
    assert view.filtered_titles == ["COLA"]
