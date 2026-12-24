"""USDA nutrition lookup (server-side logic).

Used by desktop runs (``frontend/src/handle_nutritional_info.py``), which call
USDA directly with the key from the local environment. The public web build must
not contain that key, so it asks the HackTheSnackDB API (``/api/nutrition``),
which implements the same rules server-side (exact branded matches, otherwise the
generic food of the same name, median of every nutrient). Keep both in sync.

USDA is the only external data service of the project.
"""

from __future__ import annotations

import re
import statistics

import httpx

USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
#: How many USDA search hits are checked for an exact name match.
USDA_PAGE_SIZE = 25
#: The same for generic foods, where many longer names contain the searched one.
USDA_GENERIC_PAGE_SIZE = 50
TIMEOUT = 15.0

_STATES = {"raw", "fresh", "anhydrous"}
#: Leading categories of generic names. Not "fat": "Fat, chicken" is not chicken.
_CATEGORIES = {"spices", "nuts", "seeds", "leavening agents"}


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("oes"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _words(name: str) -> set[str]:
    return {_singular(word) for word in re.findall(r"[^\W_]+", name.lower()) if word not in _STATES}


def same_food(ingredient: str, description: str) -> bool:
    """
    Whether a generic USDA food ("Oil, palm", "Bananas, raw", "Spices, paprika") is
    this ingredient: the same words, whatever their order, plural or raw / fresh state.
    """
    searched = _words(ingredient)
    category, _, rest = description.partition(",")
    return bool(searched) and (
        searched == _words(description)
        or (category.strip().lower() in _CATEGORIES and searched == _words(rest))
    )


def _search(query: str, api_key: str, data_type: str, page_size: int) -> list[dict]:
    response = httpx.get(
        USDA_SEARCH_URL,
        params={"query": query, "api_key": api_key, "pageSize": page_size, "dataType": data_type},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.json().get("foods") or []


def lookup_usda(ingredient_name: str, api_key: str | None) -> dict | None:
    """
    Nutrition facts per 100 g for an ingredient from the USDA FoodData Central API.

    Branded foods must have exactly this name (ignoring case); if there is none,
    a generic food with the same words is used (see ``same_food``). A vague
    query therefore never returns data for a different food. Each value is the
    median over all matches, so a single unusual product
    (e.g. heavily salted peanuts) does not decide the result.

    Returns:
        ``{"name", "kcal", "carbs", "fat", "protein", "sodium" (mg), "per"}`` or None.

    Raises:
        httpx.HTTPError: if the USDA API request fails.
    """
    searched = (ingredient_name or "").strip().lower()
    if not api_key or len(searched) < 3:
        return None

    query = ingredient_name.strip()
    matches = [
        food for food in _search(query, api_key, "Branded", USDA_PAGE_SIZE)
        if str(food.get("description", "")).strip().lower() == searched
    ]
    if not matches:
        matches = [
            food for food in _search(query, api_key, "SR Legacy", USDA_GENERIC_PAGE_SIZE)
            if same_food(query, str(food.get("description", "")))
        ]
    if not matches:
        return None

    per_food = [
        {
            n.get("nutrientName"): n.get("value") for n in food.get("foodNutrients") or []
            if str(n.get("unitName", "")).upper() != "KJ"  # generic foods also list their energy in kJ
        }
        for food in matches
    ]

    def median_of(nutrient_name: str) -> float | None:
        values = [float(n[nutrient_name]) for n in per_food if n.get(nutrient_name) is not None]
        return float(statistics.median(values)) if values else None

    return {
        "name": matches[0]["description"],
        "kcal": median_of("Energy"),
        "carbs": median_of("Carbohydrate, by difference"),
        "fat": median_of("Total lipid (fat)"),
        "protein": median_of("Protein"),
        "sodium": median_of("Sodium, Na"),
        "per": "100g",
    }
