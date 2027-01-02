"""Products looked up by barcode; the answers have the structure of the real ones."""

from types import SimpleNamespace

import flet as ft
import pytest

from backend.data_base_manager import open_food_facts
from frontend.src.add_product_table.logic.data_builder import IngredientDataBuilder
from frontend.src.add_product_table.table_ui.product_table_ui import ProductTableUI


def item(id_, text="", percent=None, known=1, parts=None):
    return {"id": id_, "text": text, "is_in_taxonomy": known} | (
        {"percent": percent} if percent is not None else {}) | ({"ingredients": parts} if parts else {})


SPREAD = {
    "product_name": "Nuss-Nugat-Creme",
    "product_name_en": "Hazelnut  spread",
    "ingredients": [
        item("en:sugar", "Zucker"),
        item("en:palm-oil", "Palmöl"),
        item("en:hazelnut", "HASELNÜSSE", 13),
        item("en:fat-reduced-cocoa", "fettarmer Kakao", 7.4),
        item("en:emulsifier", "Emulgator", parts=[item("en:e322", "Lecithine")]),
        item("en:sugar", "Zucker"),
    ],
    "nutriments": {"energy-kcal_100g": 539, "fat_100g": "30.9", "salt_100g": 0.1075, "proteins_100g": None},
}


def answer(monkeypatch, product, status=200):
    def get(url, **kwargs):
        body = {"status": 1 if product else 0, "product": product}
        return SimpleNamespace(status_code=status, json=lambda: body, raise_for_status=lambda: None)

    monkeypatch.setattr(open_food_facts.httpx, "get", get)


def ingredients(*items):
    return open_food_facts._ingredients(list(items))


def test_names_are_english_and_percentages_are_the_printed_ones(monkeypatch):
    answer(monkeypatch, SPREAD)
    product = open_food_facts.find("4008400404127")
    assert product.name == "Hazelnut spread"
    assert product.ingredients == {
        "Sugar": None, "Palm oil": None, "Hazelnuts": 13.0, "Cocoa powder": 7.4, "Lecithin": None}
    assert product.nutrition == {"kcal": 539.0, "fat": 30.9, "salt": 0.11}


def test_a_group_is_kept_and_additives_take_the_place_of_their_class():
    oil = item("en:vegetable-oil", "huiles", parts=[item("en:palm-oil"), item("en:colza-oil")])
    colour = item("en:colorante", "colorante", known=0, parts=[item("en:e150d", "e150d")])
    assert list(ingredients(oil, colour)) == ["Vegetable oil", "E150D"]


def test_unknown_ingredients_keep_their_printed_name():
    assert list(ingredients(item("en:azúcar", "azúcar", known=0), item("fr:miel", "miel"))) == ["Azúcar", "Miel"]


def test_percentages_that_break_the_label_order_are_left_out():
    found = ingredients(item("en:courgette", "", 40), item("en:mango", "", 46), item("en:honey", "", 8))
    assert list(found.values()) == [40.0, None, 8.0]


@pytest.mark.parametrize("text, digits", [
    ("3017620422003", "3017620422003"), (" 3 017620-422003 ", "3017620422003"), ("20724696", "20724696"),
    ("1234", None), ("../etc/passwd", None), ("", None), (None, None), ("٣٠١٧٦٢٠٤", None)])
def test_barcodes(text, digits):
    assert open_food_facts.clean_barcode(text) == digits


@pytest.fixture
def ui(monkeypatch):
    page = SimpleNamespace(update=lambda: None, width=1200, overlay=[], views=[])
    monkeypatch.setattr(ft.Column, "update", lambda self: None)
    table = ProductTableUI(page)  # type: ignore[arg-type]
    table.build_table_ui()
    return table


def rows(ui):
    return [(IngredientDataBuilder.get_name_input(row).value, IngredientDataBuilder.get_percent_input(row).value)
            for row in ui.ingredient_manager.ingredients]


def test_the_page_is_filled_in(monkeypatch, ui):
    answer(monkeypatch, SPREAD)
    ui.barcode.value = "4008400404127"
    ui.on_barcode_click()
    assert ui.product_name.value == "Hazelnut spread"
    assert rows(ui) == [("Sugar", ""), ("Palm oil", ""), ("Hazelnuts", "13"), ("Cocoa powder", "7.4"),
                        ("Lecithin", "")]
    assert ui.nutrition_label.box.visible and ui.nutrition_label.fields["fat"].value == "30.9"
    assert "compare them with the package" in ui.result_text.value and not ui.feedback.value
    assert ui.save_button.disabled and not ui.barcode_button.disabled


@pytest.mark.parametrize("barcode, product, message", [
    ("12", SPREAD, "8 to 14 digits"), ("4008400404127", None, "does not know"),
    ("4008400404127", {"product_name": "X"}, "no ingredients")])
def test_problems_are_explained_and_keep_what_was_typed(monkeypatch, ui, barcode, product, message):
    answer(monkeypatch, product)
    ui.product_name.value, ui.barcode.value = "Mine", barcode
    ui.on_barcode_click()
    assert message in ui.result_text.value and ui.product_name.value == "Mine" and not ui.is_busy


def test_replaced_names_are_names_the_app_knows():
    from backend.glossary import GERMAN_TO_ENGLISH
    from backend.nutrition_service import USDA_NAMES

    used = set(open_food_facts._SAME_INGREDIENT.values()) | set(open_food_facts._E_NAMES.values())
    assert used - USDA_NAMES.keys() - set(GERMAN_TO_ENGLISH.values()) == set()
