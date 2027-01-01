"""Nutrition facts dialog of the recipe result table.

Where the data comes from:

* **Web build** (GitHub Pages / Pyodide): ``nutrition_proxy_url`` from
  ``assets/runtime-config.json``, i.e. the HackTheSnackDB API, which serves
  ``/api/nutrition``. The browser never sees the USDA key.
* **Desktop run**: USDA directly with ``USDA_API_KEY`` from the environment.

German ingredient names are translated by the built-in glossary
(``backend/glossary.py``), offline.
"""

import os
import sys

import flet as ft
import httpx

from backend import glossary, nutrition_service
from backend.data_base_manager.db_config import get_nutrition_proxy_url

from .styles import Styles

IS_WEB = sys.platform == "emscripten"

#: The API runs on a free Render instance; at night it may need ~1 minute to wake up.
PROXY_TIMEOUT = 75.0


def _proxy_endpoint(proxy_url: str, route_name: str) -> str:
    proxy_url = (proxy_url or "").strip().rstrip("/")
    if proxy_url.endswith(f"/api/{route_name}"):
        return proxy_url
    return f"{proxy_url}/api/{route_name}"


def _number(value) -> float | None:
    """None stays None: no matching food lists the nutrient."""
    return None if value is None else float(value)


def _amount(value: float | None, unit: str, share: float = 1.0, digits: int = 2) -> str:
    return "not available" if value is None else f"{value * share:.{digits}f} {unit}"


def _get_nutrition_via_proxy(page: ft.Page | None, ingredient_name: str):
    proxy_url = get_nutrition_proxy_url(page)
    if not proxy_url:
        return None

    response = httpx.get(
        _proxy_endpoint(proxy_url, "nutrition"),
        params={"ingredient": ingredient_name},
        timeout=PROXY_TIMEOUT,
    )
    response.raise_for_status()

    payload = response.json()
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return None

    return {
        "name": data.get("name", ingredient_name),
        "kcal": _number(data.get("kcal")),
        "carbs": _number(data.get("carbs")),
        "fat": _number(data.get("fat")),
        "protein": _number(data.get("protein")),
        "sodium": _number(data.get("sodium")),
        "per": data.get("per", "100g"),
    }


def translate_to_english(text: str) -> str:
    """
    The English name of a common German ingredient (built-in glossary). Other
    names are returned unchanged, so English input works as typed.
    """
    return glossary.lookup(text) or glossary.clean(text) or text


def get_nutrition_usda(ingredient_name: str, page: ft.Page | None = None):
    """
    Nutrition facts per 100 g for an ingredient, or None if no exact match exists.
    """
    if IS_WEB:
        return _get_nutrition_via_proxy(page, ingredient_name)
    return nutrition_service.lookup_usda(ingredient_name, os.environ.get("USDA_API_KEY"))


#: Facts already looked up in this visit, also "nothing found" (key: English name).
_facts: dict[str, dict | None] = {}


def nutrition_facts(ingredient_name: str, page: ft.Page | None = None) -> dict | None:
    """Facts of an ingredient in any known language; every name is looked up only once."""
    name = translate_to_english(ingredient_name)
    if name not in _facts:
        _facts[name] = get_nutrition_usda(name, page)
    return _facts[name]


#: The totals of a recipe: key of the data, icon, label, unit, decimals.
NUTRIENTS = (
    ("kcal", "local_fire_department", "Energy", "kcal", 1),
    ("fat", "lunch_dining", "Fat", "g", 1),
    ("carbs", "ramen_dining", "Carbohydrates", "g", 1),
    ("protein", "egg", "Protein", "g", 1),
    ("sodium", "science", "Sodium", "mg", 0),
)


def recipe_totals(shares: dict[str, float], facts: dict[str, dict | None]) -> dict[str, tuple[float | None, bool]]:
    """
    Nutrition facts of 100 g of a product.

    Args:
        shares: percentage of each ingredient.
        facts: the nutrition facts per 100 g of each ingredient, None if unknown.

    Returns:
        For each nutrient the sum (None if no ingredient has a value) and whether
        it is complete. If an ingredient has no value, the real total may be higher.
    """
    totals = {}
    for key, *_ in NUTRIENTS:
        values = [((facts.get(name) or {}).get(key), share) for name, share in shares.items() if share > 0]
        known = [value * share / 100 for value, share in values if value is not None]
        totals[key] = (sum(known) if known else None, len(known) == len(values))
    return totals


class NutritionalInfoHandler:
    """
    Shows the nutrition facts of one ingredient in a dialog.
    One dialog per page is created and reused.
    """

    def __init__(self, page: ft.Page):
        self.page = page
        self.dialog = getattr(page, "_hts_nutrition_dialog", None)
        if self.dialog is None:
            self.dialog = ft.AlertDialog(
                modal=False,  # only shows values: Escape or a click beside it closes it
                title=ft.Text("Nutrition Info", size=16, weight=ft.FontWeight.BOLD),
                actions=[
                    ft.TextButton(
                        "OK",
                        on_click=self.close_dialog,
                        style=ft.ButtonStyle(color=Styles.TEXT_COLOR),
                    )
                ],
            )
            page.overlay.append(self.dialog)
            setattr(page, "_hts_nutrition_dialog", self.dialog)
        else:
            self.dialog.actions[0].on_click = self.close_dialog

    def show_nutritional_info(self, ingredient_name: str, amount: float):
        self.dialog.title = ft.Text(
            f"{ingredient_name}: estimated nutrition",
            size=15,
            weight=ft.FontWeight.BOLD,
        )
        self.dialog.content = ft.Row(
            [
                ft.ProgressRing(width=16, height=16, stroke_width=2, color=Styles.TEXT_COLOR),
                ft.Text("Fetching nutrition data… The first lookup can take up to a minute."),
            ],
            tight=True,
        )
        self.dialog.open = True
        self.page.update()

        data, failure = None, None
        try:
            data = nutrition_facts(ingredient_name, self.page)
        except Exception as ex:
            failure = self._failure_message(ex)

        if failure:
            self.dialog.content = ft.Text(failure)
        elif not data:
            if IS_WEB and not get_nutrition_proxy_url(self.page):
                self.dialog.content = ft.Text(
                    "Nutrition lookup is not configured for the web build yet. "
                    "Set nutrition_proxy_url (the HackTheSnackDB API URL) in "
                    "assets/runtime-config.json or via the NUTRITION_PROXY_URL build variable."
                )
            else:
                self.dialog.content = ft.Text(
                    f"Sorry, we couldn't find any information for '{ingredient_name}'."
                    + ("" if glossary.lookup(ingredient_name) else " If it is not an English name, try the English one.")
                )
        else:
            self._render_nutrition_result(ingredient_name, amount, data)

        self.page.update()

    def show_recipe_nutrition(self, shares: dict[str, float]):
        """
        Shows the nutrition facts of the whole recipe: every ingredient is looked
        up and counted with its share.

        Args:
            shares (dict): Percentage of each ingredient.
        """
        self.dialog.title = ft.Text("Nutrition of the whole recipe", size=15, weight=ft.FontWeight.BOLD)
        progress = ft.Text()
        self.dialog.content = ft.Row(
            [ft.ProgressRing(width=16, height=16, stroke_width=2, color=Styles.TEXT_COLOR), progress],
            tight=True,
        )
        self.dialog.open = True
        facts = {}
        for number, name in enumerate(shares, start=1):
            progress.value = f"Looking up ingredient {number} of {len(shares)}…"
            self.page.update()
            try:
                facts[name] = nutrition_facts(name, self.page)
            except Exception as ex:
                self.dialog.content = ft.Text(self._failure_message(ex))
                self.page.update()
                return
        self._render_recipe_totals(shares, facts)
        self.page.update()

    def _render_recipe_totals(self, shares: dict[str, float], facts: dict[str, dict | None]):
        missing = [name for name in shares if not facts.get(name)]
        if len(missing) == len(shares):
            self.dialog.content = ft.Text("Sorry, we couldn't find any information for these ingredients.")
            return
        totals = recipe_totals(shares, facts)
        rows = [ft.Text("100g of the product contain approximately:", weight=ft.FontWeight.BOLD, size=14)]
        for key, icon, label, unit, digits in NUTRIENTS:
            value, complete = totals[key]
            if not complete and not value:
                value = None  # "at least 0" says nothing
            at_least = "" if complete or value is None else "at least "
            rows.append(self._row(icon, f"{label}: {at_least}{_amount(value, unit, digits=digits)}"))
        if missing:
            share = sum(shares[name] for name in missing)
            rows.append(ft.Text(f"Not included, no data found: {', '.join(missing)} ({share:.1f}% of the product).", size=13))
        rows.append(
            ft.Text(
                "Calculated from the estimated amounts. We do not guarantee the accuracy of this data.",
                size=11,
                color=Styles.TEXT_COLOR,
            )
        )
        self.dialog.content = ft.Container(
            width=360, padding=8, content=ft.Column(rows, spacing=8, tight=True, scroll=ft.ScrollMode.AUTO)
        )

    @staticmethod
    def _failure_message(ex: Exception) -> str:
        """Why the lookup itself failed (as opposed to finding nothing)."""
        response = getattr(ex, "response", None)
        if response is not None and response.status_code == 429:
            return "Too many nutrition lookups right now. Please wait a minute and try again."
        return "The nutrition service did not answer. Please close this window and try again."

    def close_dialog(self, e=None):
        self.dialog.open = False
        self.page.update()

    @staticmethod
    def _row(icon: str, text: str) -> ft.Row:
        return ft.Row([ft.Icon(name=icon, color=Styles.TEXT_COLOR, size=18), ft.Text(text)])

    def _render_nutrition_result(self, ingredient_name: str, amount: float, data: dict):
        share = float(amount) / 100
        self.dialog.content = ft.Container(
            width=360,
            height=420,
            padding=8,
            content=ft.Column(
                controls=[
                    ft.Text(
                        f"Proportion of {ingredient_name.lower()} in the product: {float(amount):.2f}%",
                        size=14,
                        weight=ft.FontWeight.BOLD,
                        color=Styles.TEXT_COLOR,
                    ),
                    ft.Divider(height=6, color="transparent"),
                    ft.Text(
                        f"In 100g of pure {ingredient_name.lower()}, the estimated nutritional values are:",
                        weight=ft.FontWeight.BOLD,
                        size=14,
                    ),
                    self._row("local_fire_department", f"Energy: {_amount(data['kcal'], 'kcal')}"),
                    self._row("lunch_dining", f"Fat: {_amount(data['fat'], 'g')}"),
                    self._row("ramen_dining", f"Carbohydrates: {_amount(data['carbs'], 'g')}"),
                    self._row("egg", f"Protein: {_amount(data['protein'], 'g')}"),
                    self._row("science", f"Sodium: {_amount(data['sodium'], 'mg', digits=1)}"),
                    ft.Divider(height=8, color="transparent"),
                    ft.Text(
                        f"In the given product (per 100g), {ingredient_name.lower()} contributes approximately:",
                        weight=ft.FontWeight.BOLD,
                        size=14,
                    ),
                    self._row("local_fire_department", f"Energy: {_amount(data['kcal'], 'kcal', share)}"),
                    self._row("lunch_dining", f"Fat: {_amount(data['fat'], 'g', share)}"),
                    self._row("ramen_dining", f"Carbohydrates: {_amount(data['carbs'], 'g', share)}"),
                    self._row("egg", f"Protein: {_amount(data['protein'], 'g', share)}"),
                    self._row("science", f"Sodium: {_amount(data['sodium'], 'mg', share, digits=1)}"),
                    ft.Divider(height=8, color="transparent"),
                    ft.Text(
                        "Warning: We do not guarantee the accuracy of this data.",
                        size=10,
                        weight=ft.FontWeight.BOLD,
                        color=Styles.TEXT_COLOR,
                    ),
                ],
                spacing=6,
                scroll=ft.ScrollMode.AUTO,
            ),
        )
