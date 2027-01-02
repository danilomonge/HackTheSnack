"""Tests of the HackTheSnackDB client code against an in-memory fake API.

The fake implements the endpoints the app uses with the same status codes and
payloads as the real Spring Boot API, so the save / sync / autofill logic is
tested without a network connection.
"""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from backend.data_base_manager import api_client
from backend.data_base_manager.evaluation_manager import EvaluationManager
from backend.data_base_manager.product_manager import ProductManager
from backend.data_base_manager.recipe_manager import RecipeManager
from backend.translation import Translation


class FakeApi:
    """Minimal in-memory version of the HackTheSnackDB REST API."""

    def __init__(self):
        self.products = {}      # id -> name
        self.ingredients = {}   # id -> name
        self.recipes = {}       # id -> {"product", "ingredient", "active"}
        self.evaluations = []
        self.requests = []

    # -- helpers
    @staticmethod
    def _response(status, data=None, success=True):
        request = httpx.Request("GET", "http://api.test")
        return httpx.Response(status, json={"success": success, "errors": [], "data": data}, request=request)

    def _route(self, method, url, params=None, payload=None):
        path = urlsplit(url).path.replace("/user-management", "")
        params = {k: v for k, v in (params or {}).items()}
        self.requests.append((method, path, params, payload))
        return path, params

    # -- HTTP verbs used by api_client
    def get(self, url, params=None, timeout=None):
        path, params = self._route("GET", url, params)
        if path == "/product/detail":
            for pid, name in self.products.items():
                if name == params["name"]:
                    return self._response(200, {"id": pid, "name": name})
            return self._response(404, success=False)
        if path == "/product/list":
            return self._response(200, [{"id": i, "name": n} for i, n in self.products.items()])
        if path == "/ingredient/detail":
            for iid, name in self.ingredients.items():
                if name == params["name"]:
                    return self._response(200, {"id": iid, "name": name})
            return self._response(404, success=False)
        if path == "/ingredient/list":
            return self._response(200, [{"id": i, "name": n} for i, n in self.ingredients.items()])
        if path == "/recipe/list":
            product = int(params["id"])
            items = [
                {"idRecipe": rid, "idProduct": r["product"], "idIngredient": r["ingredient"],
                 "nameIngredient": self.ingredients[r["ingredient"]]}
                for rid, r in self.recipes.items() if r["product"] == product and r["active"]
            ]
            return self._response(200, items)
        if path == "/recipe/detailRecipeByProduct":
            for rid, r in self.recipes.items():
                if r["product"] == int(params["idProduct"]) and r["ingredient"] == int(params["idIngredient"]) and r["active"]:
                    return self._response(200, {"idRecipe": rid})
            return self._response(404, success=False)
        raise AssertionError(f"unexpected GET {path}")

    def post(self, url, json=None, headers=None, timeout=None):
        path, _ = self._route("POST", url, payload=json)
        if path == "/recipe/save":
            return self._response(201, {"productId": 1, "ingredientIds": [1], "recipeIds": [1]})
        raise AssertionError(f"unexpected POST {path}")


@pytest.fixture
def api(monkeypatch):
    fake = FakeApi()
    monkeypatch.setattr(api_client.httpx, "get", fake.get)
    monkeypatch.setattr(api_client.httpx, "post", fake.post)
    return fake


def test_names_are_url_encoded():
    request = httpx.Request("GET", api_client.url("/product/detail"), params={"name": "M&M'S CRÈME 50%"})
    query = parse_qs(urlsplit(str(request.url)).query)
    assert query == {"name": ["M&M'S CRÈME 50%"]}


def test_product_lookup_is_case_insensitive(api):
    api.products[1] = "PEANUT BUTTER"
    assert ProductManager.find_product("  peanut butter ").status_code == 200
    assert ProductManager.find_product("unknown").status_code == 404


def test_save_sends_the_whole_recipe_in_one_request(api):
    result = {"Peanuts": {"mean": 85.71, "variation": 1.5}, "Salt": {"mean": 14.29, "variation": 1.5}}
    assert RecipeManager.save("Peanut Butter", result).status_code == 201

    assert [(method, path) for method, path, _, _ in api.requests] == [("POST", "/recipe/save")]
    assert api.requests[0][3] == {
        "productName": "Peanut Butter",
        "items": [
            {"name": "Peanuts", "ingredientMeanPercentage": 85.71, "ingredientStdPercentage": 1.5},
            {"name": "Salt", "ingredientMeanPercentage": 14.29, "ingredientStdPercentage": 1.5},
        ],
    }


def test_save_requires_ingredients(api):
    with pytest.raises(ValueError):
        RecipeManager.save("Empty", {})


def test_evaluation_query_leaves_out_unused_filters(api, monkeypatch):
    captured = {}
    monkeypatch.setattr(api_client.httpx, "get", lambda url, params=None, timeout=None: captured.update(params=params))
    EvaluationManager.find_evaluation_product_ingredient(0, 5)
    assert captured["params"] == {"idProduct": "", "idIngredient": 5}


def test_product_table_filter_keeps_label_order():
    response = {"data": [
        {"idIngredient": 4, "nameIngredient": "WHEAT FLOUR"},
        {"idIngredient": 2, "nameIngredient": "SUGAR"},
        {"idIngredient": 9, "nameIngredient": "SALT"},
    ]}
    names, ids = Translation.product_table_filter(response)
    assert list(names) == ["Wheat flour", "Sugar", "Salt"]
    assert ids == [4, 2, 9]


def test_product_table_filter_resolves_missing_names(api):
    api.ingredients = {1: "PEANUTS", 2: "SALT"}
    names, ids = Translation.product_table_filter({"data": [{"idIngredient": 2}, {"idIngredient": 1}]})
    assert names == {"Salt": 2, "Peanuts": 1}
    assert ids == [2, 1]


def test_collect_product_dict_reports_errors_only_when_asked(monkeypatch):
    def offline(*args, **kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(api_client.httpx, "get", offline)
    assert Translation.collect_product_dict() == {}
    with pytest.raises(httpx.ConnectError):
        Translation.collect_product_dict(raise_errors=True)


# ------------------------------------------------------------------ warm-up

class _FakeJsFunction:
    """Stands in for the browser's ``Function`` constructor (Pyodide ``js`` module)."""

    created = []

    @classmethod
    def new(cls, *args):
        source = args[-1]
        calls = []

        def function(*call_args):
            calls.append(call_args)
            # Like the real function: returns undefined, so no promise reaches Python.
            return None

        cls.created.append((args[:-1], source, calls))
        return function


def test_web_warm_up_pings_without_cors_and_swallows_errors(monkeypatch):
    import sys
    import types

    fake_js = types.SimpleNamespace(Function=_FakeJsFunction, fetch=lambda *a: pytest.fail("raw fetch used"))
    monkeypatch.setitem(sys.modules, "js", fake_js)
    monkeypatch.setattr(api_client, "IS_WEB", True)
    _FakeJsFunction.created.clear()

    api_client.warm_up("https://api.test/actuator/health", "", "https://proxy.test/health")

    assert len(_FakeJsFunction.created) == 1
    params, source, calls = _FakeJsFunction.created[0]
    assert "no-cors" in source and ".catch(" in source and "return" not in source
    assert calls == [("https://api.test/actuator/health",), ("https://proxy.test/health",)]


def test_desktop_warm_up_uses_a_background_thread(monkeypatch):
    seen = []
    monkeypatch.setattr(api_client, "IS_WEB", False)
    monkeypatch.setattr(api_client.httpx, "get", lambda url, timeout=None: seen.append(url))

    class ImmediateThread:
        def __init__(self, target, daemon):
            self.target = target
            assert daemon

        def start(self):
            self.target()

    monkeypatch.setattr(api_client.threading, "Thread", ImmediateThread)
    api_client.warm_up("https://api.test/actuator/health", "")
    assert seen == ["https://api.test/actuator/health"]


def test_warm_up_targets_ping_each_service_once():
    api = "https://api.test/user-management"
    # Nutrition served by the API itself: one ping is enough.
    assert api_client.warm_up_targets(api, api + "/") == [api + "/actuator/health"]
    # A separate nutrition proxy is woken too.
    assert api_client.warm_up_targets(api, "https://proxy.test") == [
        api + "/actuator/health",
        "https://proxy.test/health",
    ]
    assert api_client.warm_up_targets(api, "") == [api + "/actuator/health"]


def test_private_products_are_marked(monkeypatch):
    """A private product may have the same name as somebody else's public one."""
    items = [{"name": "COLA", "id": 1, "private": False}, {"name": "COLA", "id": 2, "private": True}]
    monkeypatch.setattr(api_client.httpx, "get", lambda *args, **kwargs: FakeApi._response(200, items))
    assert Translation.collect_product_dict() == {"COLA": 1, "COLA (private)": 2}


def test_only_private_recipes_are_saved_as_such(monkeypatch):
    sent = []
    monkeypatch.setattr(api_client, "post", lambda path, payload: sent.append(payload))
    result = {"Salt": {"mean": 100.0, "variation": 0.0}}
    RecipeManager.save("A", result)
    RecipeManager.save("A", result, private=True)
    assert "private" not in sent[0] and sent[1]["private"] is True
