"""Tests of the nutrition lookup and ingredient translation.

The unit tests mock HTTP, so they need no network and no API keys.
The live tests at the bottom run only when LIVE_USDA_API_KEY is set.
"""

import os

import httpx
import pytest

from backend import nutrition_service
from frontend.src import handle_nutritional_info as nutrition_ui


@pytest.fixture(autouse=True)
def no_remembered_facts(monkeypatch):
    monkeypatch.setattr(nutrition_ui, "_facts", {})


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("GET", "https://example.test")
            raise httpx.HTTPStatusError("error", request=request, response=httpx.Response(self.status_code, request=request))


USDA_SUGAR = {
    "foods": [
        {"description": "SUGAR SUBSTITUTE", "foodNutrients": [{"nutrientName": "Energy", "value": 10}]},
        {
            "description": "SUGAR",
            "foodNutrients": [
                {"nutrientName": "Energy", "value": 375},
                {"nutrientName": "Carbohydrate, by difference", "value": 100},
                {"nutrientName": "Total lipid (fat)", "value": 0},
                {"nutrientName": "Protein", "value": 0},
                {"nutrientName": "Sodium, Na", "value": 0},
            ],
        },
    ]
}


# --------------------------------------------------------------------- USDA

def test_generic_foods_are_used_when_no_branded_food_has_the_name(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        if params["dataType"] == "Branded":
            return FakeResponse({"foods": []})
        return FakeResponse({"foods": [
            {"description": "Oil, palm kernel", "foodNutrients": [{"nutrientName": "Energy", "value": 862}]},
            {"description": "Oil, palm", "foodNutrients": [
                {"nutrientName": "Energy", "unitName": "KCAL", "value": 884},
                {"nutrientName": "Energy", "unitName": "kJ", "value": 3699},
            ]},
        ]})

    monkeypatch.setattr(nutrition_service.httpx, "get", fake_get)
    data = nutrition_service.lookup_usda("Palm oil", "key")
    assert (data["name"], data["kcal"]) == ("Oil, palm", 884.0)


def test_common_ingredients_are_searched_by_their_usda_name(monkeypatch):
    queries = []

    def fake_get(url, params=None, timeout=None):
        queries.append(params["query"])
        return FakeResponse({"foods": [] if params["dataType"] == "Branded" else [
            {"description": "Spices, cumin seed", "foodNutrients": [{"nutrientName": "Energy", "value": 375}]},
        ]})

    monkeypatch.setattr(nutrition_service.httpx, "get", fake_get)
    assert nutrition_service.lookup_usda("Cumin", "key")["kcal"] == 375.0
    assert queries == ["Spices, cumin seed"]  # branded foods are not asked


def test_every_listed_name_belongs_to_an_ingredient_the_glossary_produces():
    from backend.glossary import GERMAN_TO_ENGLISH

    names = [*nutrition_service.USDA_NAMES, *nutrition_service.BRANDED_NAMES, *nutrition_service.PURE_SUBSTANCES]
    assert set(names) <= set(GERMAN_TO_ENGLISH.values())
    assert len(names) == len(set(names))


def test_pure_substances_need_no_request(monkeypatch):
    monkeypatch.setattr(nutrition_service.httpx, "get", lambda *a, **k: pytest.fail("no request expected"))
    assert nutrition_service.lookup_usda(" Dextrose ", "key") == {
        "name": "dextrose", "kcal": 400.0, "carbs": 100.0, "fat": 0.0, "protein": 0.0, "sodium": 0.0, "per": "100g",
    }
    assert nutrition_service.lookup_usda("citric acid", "key")["carbs"] is None


def test_some_ingredients_are_searched_by_their_branded_name(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        assert (params["query"], params["dataType"]) == ("oatmilk", "Branded")
        return FakeResponse({"foods": [{"description": "OATMILK", "foodNutrients": [{"nutrientName": "Energy", "value": 50}]}]})

    monkeypatch.setattr(nutrition_service.httpx, "get", fake_get)
    assert nutrition_service.lookup_usda("Oat milk", "key")["kcal"] == 50.0


@pytest.mark.parametrize("ingredient, description, same", [
    ("bananas", "Bananas, raw", True),
    ("egg white", "Egg, white, raw, fresh", True),
    ("high fructose corn syrup", "Syrups, corn, high-fructose", True),
    ("paprika", "Spices, paprika", True),
    ("chicken", "Fat, chicken", False),
    ("tomato", "Tomato powder", False),
    ("cabbage", "Cabbage, red, raw", False),
    ("raw", "Fresh", False),
])
def test_generic_names_match_only_the_same_food(ingredient, description, same):
    assert nutrition_service.same_food(ingredient, description) is same


def test_lookup_usda_returns_exact_match(monkeypatch):
    calls = {}

    def fake_get(url, params=None, timeout=None):
        calls["params"] = params
        return FakeResponse(USDA_SUGAR)

    monkeypatch.setattr(nutrition_service.httpx, "get", fake_get)
    data = nutrition_service.lookup_usda("Sugar", "key")

    assert data == {"name": "SUGAR", "kcal": 375.0, "carbs": 100.0, "fat": 0.0, "protein": 0.0, "sodium": 0.0, "per": "100g"}
    assert calls["params"]["dataType"] == "Branded"
    assert calls["params"]["api_key"] == "key"


def _branded(description, kcal, fat, sodium):
    return {
        "description": description,
        "foodNutrients": [
            {"nutrientName": "Energy", "value": kcal},
            {"nutrientName": "Carbohydrate, by difference", "value": 20},
            {"nutrientName": "Total lipid (fat)", "value": fat},
            {"nutrientName": "Protein", "value": 25},
            {"nutrientName": "Sodium, Na", "value": sodium},
        ],
    }


def test_lookup_usda_uses_the_median_of_all_exact_matches(monkeypatch):
    # The first exact hit is a heavily salted product; the median is representative.
    payload = {"foods": [
        _branded("PRETZELS", 571, 39.3, 1390),
        _branded("PRETZEL STICKS", 600, 50, 400),  # not an exact match: ignored
        _branded("Pretzels", 567, 49.2, 18),
        _branded("PRETZELS", 585, 46.4, 384),
    ]}
    monkeypatch.setattr(nutrition_service.httpx, "get", lambda *a, **k: FakeResponse(payload))

    data = nutrition_service.lookup_usda("pretzels", "key")

    assert data == {"name": "PRETZELS", "kcal": 571.0, "carbs": 20.0, "fat": 46.4, "protein": 25.0, "sodium": 384.0, "per": "100g"}


def test_lookup_usda_median_ignores_missing_nutrients(monkeypatch):
    with_sodium = _branded("SALT", 0, 0, 38000)
    without_sodium = {"description": "SALT", "foodNutrients": [{"nutrientName": "Energy", "value": 0}]}
    payload = {"foods": [without_sodium, with_sodium]}
    monkeypatch.setattr(nutrition_service.httpx, "get", lambda *a, **k: FakeResponse(payload))

    assert nutrition_service.lookup_usda("salt", "key")["sodium"] == 38000.0


def test_lookup_usda_rejects_partial_matches(monkeypatch):
    monkeypatch.setattr(nutrition_service.httpx, "get", lambda *a, **k: FakeResponse(USDA_SUGAR))
    assert nutrition_service.lookup_usda("Sugar cane", "key") is None


@pytest.mark.parametrize("name", ["", "12", "  ab "])
def test_lookup_usda_ignores_too_short_names(monkeypatch, name):
    monkeypatch.setattr(nutrition_service.httpx, "get", lambda *a, **k: pytest.fail("no request expected"))
    assert nutrition_service.lookup_usda(name, "key") is None


def test_lookup_usda_without_key_returns_none(monkeypatch):
    monkeypatch.setattr(nutrition_service.httpx, "get", lambda *a, **k: pytest.fail("no request expected"))
    assert nutrition_service.lookup_usda("sugar", None) is None


# --------------------------------------------------------- UI module (desktop)

def test_desktop_helpers_use_the_glossary_and_the_usda_key(monkeypatch):
    monkeypatch.setattr(nutrition_ui, "IS_WEB", False)
    monkeypatch.setenv("USDA_API_KEY", "usda-key")
    requested = []

    def fake_get(url, params=None, timeout=None):
        requested.append(url)
        return FakeResponse(USDA_SUGAR)

    monkeypatch.setattr(nutrition_service.httpx, "get", fake_get)
    assert nutrition_ui.translate_to_english("Zucker") == "sugar"
    assert nutrition_ui.get_nutrition_usda("sugar")["kcal"] == 375.0
    assert requested == [nutrition_service.USDA_SEARCH_URL]


# ------------------------------------------------------------ UI module (web)

def test_web_build_uses_the_proxy(monkeypatch):
    monkeypatch.setattr(nutrition_ui, "IS_WEB", True)
    monkeypatch.setattr(nutrition_ui, "get_nutrition_proxy_url", lambda page=None: "https://proxy.test/")
    requested = {}

    def fake_get(url, params=None, timeout=None):
        requested["url"] = url
        requested["params"] = params
        return FakeResponse({"data": {"name": "SALT", "kcal": 0, "sodium": 39300}})

    monkeypatch.setattr(nutrition_ui.httpx, "get", fake_get)
    data = nutrition_ui.get_nutrition_usda("salt")

    assert requested == {"url": "https://proxy.test/api/nutrition", "params": {"ingredient": "salt"}}
    assert data["sodium"] == 39300.0 and data["fat"] is None and data["per"] == "100g"


def test_web_without_proxy_returns_no_data(monkeypatch):
    monkeypatch.setattr(nutrition_ui, "IS_WEB", True)
    monkeypatch.setattr(nutrition_ui, "get_nutrition_proxy_url", lambda page=None: "")
    assert nutrition_ui.get_nutrition_usda("salt") is None


# ------------------------------------------------------------- whole recipe

FACTS = {
    "sugar": {"kcal": 400.0, "fat": 0.0, "carbs": 100.0, "protein": 0.0, "sodium": 0.0},
    "peanuts": {"kcal": 600.0, "fat": 50.0, "carbs": 20.0, "protein": 25.0, "sodium": None},
}


def test_recipe_totals_weigh_each_ingredient_by_its_share():
    totals = nutrition_ui.recipe_totals({"sugar": 25, "peanuts": 75}, FACTS)
    assert totals["kcal"] == (550.0, True)
    assert totals["fat"] == (37.5, True)
    assert totals["sodium"] == (0.0, False)  # peanuts list no sodium: the real total may be higher


def test_recipe_totals_with_an_unknown_ingredient_are_a_minimum():
    totals = nutrition_ui.recipe_totals({"sugar": 50, "mystery": 50}, {**FACTS, "mystery": None})
    assert totals["kcal"] == (200.0, False)
    assert nutrition_ui.recipe_totals({"mystery": 100}, {"mystery": None})["kcal"] == (None, False)


class DialogPage:
    def __init__(self):
        self.overlay = []

    def update(self):
        pass


def _dialog_text(dialog) -> str:
    def texts(control):
        if getattr(control, "value", None):
            yield control.value
        for child in [*(getattr(control, "controls", None) or []), getattr(control, "content", None)]:
            if child is not None:
                yield from texts(child)
    return "\n".join(texts(dialog.content))


def test_recipe_dialog_shows_totals_and_what_is_missing(monkeypatch):
    monkeypatch.setattr(nutrition_ui, "get_nutrition_usda", lambda name, page=None: FACTS.get(name))
    handler = nutrition_ui.NutritionalInfoHandler(DialogPage())
    handler.show_recipe_nutrition({"Zucker": 60.0, "mystery": 40.0})
    text = _dialog_text(handler.dialog)
    assert "Energy: at least 240.0 kcal" in text
    assert "Fat: not available" in text
    assert "no data found: mystery (40.0% of the product)" in text


def test_recipe_dialog_reports_a_failed_lookup(monkeypatch):
    def fail(name, page=None):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(nutrition_ui, "get_nutrition_usda", fail)
    handler = nutrition_ui.NutritionalInfoHandler(DialogPage())
    handler.show_recipe_nutrition({"sugar": 100.0})
    assert "did not answer" in handler.dialog.content.value


# ---------------------------------------------------------------- live APIs

live_usda = pytest.mark.skipif(not os.getenv("LIVE_USDA_API_KEY"), reason="set LIVE_USDA_API_KEY to run")
@live_usda
def test_live_usda_salt():
    data = nutrition_service.lookup_usda("salt", os.environ["LIVE_USDA_API_KEY"])
    assert data is not None
    assert abs(data["sodium"] - 39300) < 1000


# ------------------------------------------------------------------ glossary

@pytest.mark.parametrize("name, english", [("Zucker", "sugar"), ("  Weiße   Schokolade ", "white chocolate"), ("Sugar", "sugar"), ("Kakaomasse (30%)", "chocolate liquor"), ("Salz*", "salt")])
def test_common_ingredients_are_translated_offline(monkeypatch, name, english):
    monkeypatch.setattr(nutrition_service.httpx, "get", lambda *a, **k: pytest.fail("no request expected"))
    assert nutrition_ui.translate_to_english(name) == english


def test_glossary_keys_are_normalized():
    from backend import glossary

    assert all(key == " ".join(key.split()).lower() for key in glossary.GERMAN_TO_ENGLISH)


def test_unknown_names_are_looked_up_as_typed():
    assert nutrition_ui.translate_to_english("Dragon fruit") == "Dragon fruit"
