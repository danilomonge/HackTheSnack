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

#: Common ingredients whose USDA name has other or more words, chosen by hand.
#: The API has the same list (HackTheSnackDB: FoodNames.java).
USDA_NAMES = {
    "agave syrup": "Sweetener, syrup, agave",
    "apple juice concentrate": "Apple juice, frozen concentrate, unsweetened, undiluted, without added ascorbic acid",
    "apple puree": "Applesauce, canned, unsweetened, with added ascorbic acid",
    "barley malt extract": "Syrups, malt",
    "beef gelatin": "Gelatins, dry powder, unsweetened",
    "beef tallow": "Fat, beef tallow",
    "black currants": "Currants, european black, raw",
    "carbonated water": "Beverages, carbonated, club soda",
    "chocolate liquor": "Baking chocolate, unsweetened, squares",
    "cloves": "Spices, cloves, ground",
    "cocoa butter": "Oil, cocoa butter",
    "coriander": "Spices, coriander seed",
    "cumin": "Spices, cumin seed",
    "dill": "Dill weed, fresh",
    "fructose": "Sweeteners, tabletop, fructose, dry, powder",
    "glucose syrup": "Syrups, corn, light",
    "gluten": "Vital wheat gluten",
    "locust bean gum": "Gums, seed gums (includes locust bean, guar)",
    "malt extract": "Syrups, malt",
    "milk powder": "Milk, dry, whole, without added vitamin D",
    "nutmeg": "Spices, nutmeg, ground",
    "nougat": "Candies, nougat, with almonds",
    "palm kernel oil": "Vegetable oil, palm kernel",
    "pectin": "Pectin, unsweetened, dry mix",
    "pork gelatin": "Gelatins, dry powder, unsweetened",
    "potato": "Potatoes, flesh and skin, raw",
    "potato flakes": "Potatoes, mashed, dehydrated, flakes without milk, dry form",
    "red wine": "Alcoholic beverage, wine, table, red",
    "shea butter": "Oil, sheanut",
    "sodium bicarbonate": "Leavening agents, baking soda",
    "soy": "Soybeans, mature seeds, raw",
    "soy lecithin": "Oil, soybean lecithin",
    "soy milk": "Soymilk, original and vanilla, unfortified",
    "soy protein": "Soy protein isolate",
    "soybeans": "Soybeans, mature seeds, raw",
    "starch": "Cornstarch",
    "wheat": "Wheat, soft red winter",
    "wheat gluten": "Vital wheat gluten",
    "wheat protein": "Vital wheat gluten",
    "whey": "Whey, sweet, fluid",
    "whey powder": "Whey, sweet, dried",
    "white wine": "Alcoholic beverage, wine, table, white",
    "whole egg powder": "Egg, whole, dried",
    "whole grain rolled oats": "Cereals, oats, regular and quick, not fortified, dry",
    "whole milk powder": "Milk, dry, whole, without added vitamin D",
    "whole rye flour": "Rye flour, dark",
    "yeast": "Leavening agents, yeast, baker's, compressed",
}

#: The same for ingredients that only branded foods have, under a longer name.
BRANDED_NAMES = {
    "erythritol": "erythritol sweetener",
    "oat milk": "oatmilk",
    "pea protein": "organic pea protein powder",
    "psyllium husk": "whole psyllium husks",
    "vanilla sugar": "vanilla sugar, vanilla",
}

#: Pure substances USDA does not have: kcal, carbs, fat, protein (g), sodium (mg) per 100 g.
#: Energy follows the factors of Regulation (EU) No 1169/2011, Annex XIV (carbohydrate 4,
#: polyols 2.4, fibre 2, organic acids 3 kcal/g; minerals none); sodium is its share of the
#: molar mass. None: no such source. The API has the same list (PureSubstances.java).
PURE_SUBSTANCES = {
    "dextrose": (400.0, 100.0, 0.0, 0.0, 0.0),
    "lactose": (400.0, 100.0, 0.0, 0.0, 0.0),
    "maltodextrin": (400.0, 100.0, 0.0, 0.0, 0.0),
    "sorbitol": (240.0, 100.0, 0.0, 0.0, 0.0),
    "inulin": (200.0, None, 0.0, 0.0, 0.0),
    "citric acid": (300.0, None, 0.0, 0.0, 0.0),
    "lactic acid": (300.0, None, 0.0, 0.0, 0.0),
    "malic acid": (300.0, None, 0.0, 0.0, 0.0),
    "tartaric acid": (300.0, None, 0.0, 0.0, 0.0),
    "ammonium bicarbonate": (0.0, 0.0, 0.0, 0.0, 0.0),
    "calcium carbonate": (0.0, 0.0, 0.0, 0.0, 0.0),
    "iron": (0.0, 0.0, 0.0, 0.0, 0.0),
    "phosphoric acid": (0.0, 0.0, 0.0, 0.0, 0.0),
    "potassium carbonate": (0.0, 0.0, 0.0, 0.0, 0.0),
    "potassium chloride": (0.0, 0.0, 0.0, 0.0, 0.0),
    "sodium carbonate": (0.0, 0.0, 0.0, 0.0, 43380.0),
    "sodium nitrite": (0.0, 0.0, 0.0, 0.0, 33320.0),
    "monosodium glutamate": (None, None, 0.0, None, 12290.0),
    "sodium benzoate": (None, None, 0.0, None, 15950.0),
}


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
    a generic food with the same words is used (see ``same_food``), or the one
    listed in ``USDA_NAMES``. A vague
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

    if searched in PURE_SUBSTANCES:
        facts = dict(zip(("kcal", "carbs", "fat", "protein", "sodium"), PURE_SUBSTANCES[searched]))
        return {"name": searched, **facts, "per": "100g"}

    query = ingredient_name.strip()
    branded_name = BRANDED_NAMES.get(searched, query)
    matches = [
        food for food in _search(branded_name, api_key, "Branded", USDA_PAGE_SIZE)
        if str(food.get("description", "")).strip().lower() == branded_name.lower()
    ]
    if not matches:
        usda_name = USDA_NAMES.get(searched, query)
        matches = [
            food for food in _search(usda_name, api_key, "SR Legacy", USDA_GENERIC_PAGE_SIZE)
            if same_food(usda_name, str(food.get("description", "")))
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
