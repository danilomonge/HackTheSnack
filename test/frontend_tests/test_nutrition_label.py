"""The nutrition label of the package on the generator page."""

import pytest

import frontend.src.handle_nutritional_info as nutrition_ui
from frontend.src.add_product_table.logic.data_builder import IngredientDataBuilder
from test.frontend_tests.test_generator_state import generator

FACTS = {"oil": {"fat": 100.0, "kcal": 884.0}, "sugar": {"fat": 0.0, "kcal": 400.0}, "starch": {"fat": 0.0, "kcal": 380.0}}


@pytest.fixture(autouse=True)
def lookups(monkeypatch):
    calls = []

    def lookup(name, page=None):
        calls.append(name)
        return FACTS.get(name)

    monkeypatch.setattr(nutrition_ui, "_facts", {})
    monkeypatch.setattr(nutrition_ui, "get_nutrition_usda", lookup)
    return calls


def filled(*names):
    view = generator(1440)
    view.product_name.value = "Test"
    for name in names:
        view.ingredient_manager.add_ingredient_row(view.page)
        IngredientDataBuilder.get_name_input(view.ingredient_manager.ingredients[-1]).value = name
    return view


def test_values_are_read_and_salt_becomes_sodium():
    label = generator(1440).nutrition_label
    assert label.read() == {}
    label.fields["fat"].value = "31,5"
    label.fields["salt"].value = "1"
    assert label.read() == {"fat": 31.5, "sodium": 400.0}


@pytest.mark.parametrize("text", ["abc", "-1", "101", "nan"])
def test_impossible_values_are_marked_and_nothing_is_generated(text):
    view = filled("Sugar", "Oil")
    view.nutrition_label.fields["fat"].value = text
    assert view.on_submit_click() is None
    assert view.nutrition_label.fields["fat"].error_text == "0 to 100 g"
    assert view.nutrition_label.box.visible and not view.is_busy


def test_the_label_changes_the_recipe_and_each_name_is_looked_up_once(lookups):
    plain = filled("sugar", "oil", "starch").on_submit_click()
    assert lookups == []
    view = filled("sugar", "oil", "starch")
    view.nutrition_label.fields["fat"].value = "10"
    guided = view.on_submit_click()
    assert guided["oil"]["mean"] < 14 < plain["oil"]["mean"]
    view.on_submit_click()
    assert lookups == ["sugar", "oil", "starch"]


def test_unusable_and_impossible_values_are_explained():
    view = filled("sugar", "oil", "mystery")
    view.nutrition_label.fields["fat"].value = "95"
    view.nutrition_label.fields["protein"].value = "5"
    assert view.on_submit_click()
    assert "cannot add up to the printed fat" in view.feedback.value
    assert "too few ingredients with data: protein" in view.feedback.value
    assert "No nutrition data for: mystery" in view.feedback.value


def test_a_failed_lookup_still_gives_a_recipe(monkeypatch):
    def fail(name, page=None):
        raise ConnectionError

    monkeypatch.setattr(nutrition_ui, "get_nutrition_usda", fail)
    view = filled("sugar", "oil")
    view.nutrition_label.fields["fat"].value = "10"
    assert view.on_submit_click()
    assert "nutrition label was not used" in view.feedback.value


def test_values_survive_a_rotation_and_can_be_cleared():
    old = generator(390)
    old.nutrition_label.fields["kcal"].value = "500"
    old.nutrition_label.show(True)
    new = generator(844)
    new.copy_from(old)
    assert new.nutrition_label.fields["kcal"].value == "500" and new.nutrition_label.box.visible
    new.nutrition_label.clear()
    assert new.nutrition_label.read() == {}
