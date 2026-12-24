"""USDA nutrition lookup (server-side logic).

Used by desktop runs (``frontend/src/handle_nutritional_info.py``), which call
USDA directly with the key from the local environment. The public web build must
not contain that key, so it asks the HackTheSnackDB API (``/api/nutrition``),
which implements the same rules server-side (exact branded matches, median of
every nutrient). Keep both in sync.

USDA is the only external data service of the project.
"""

from __future__ import annotations

import statistics

import httpx

USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
#: How many USDA search hits are checked for an exact name match.
USDA_PAGE_SIZE = 25
TIMEOUT = 15.0


def lookup_usda(ingredient_name: str, api_key: str | None) -> dict | None:
    """
    Nutrition facts per 100 g for an ingredient from the USDA FoodData Central API.

    Only exact (case-insensitive) name matches among the branded foods are
    accepted, so a vague query never returns data for a different food. Each
    value is the median over all exact matches, so a single unusual product
    (e.g. heavily salted peanuts) does not decide the result.

    Returns:
        ``{"name", "kcal", "carbs", "fat", "protein", "sodium" (mg), "per"}`` or None.

    Raises:
        httpx.HTTPError: if the USDA API request fails.
    """
    searched = (ingredient_name or "").strip().lower()
    if not api_key or len(searched) < 3:
        return None

    response = httpx.get(
        USDA_SEARCH_URL,
        params={
            "query": ingredient_name.strip(),
            "api_key": api_key,
            "pageSize": USDA_PAGE_SIZE,
            "dataType": "Branded",
        },
        timeout=TIMEOUT,
    )
    response.raise_for_status()

    matches = [
        food for food in response.json().get("foods") or []
        if str(food.get("description", "")).strip().lower() == searched
    ]
    if not matches:
        return None

    per_food = [
        {n.get("nutrientName"): n.get("value") for n in food.get("foodNutrients") or []}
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
