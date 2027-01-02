"""Ingredients and nutrition label of a packaged product, looked up by its barcode.

Open Food Facts (https://world.openfoodfacts.org) is a free, open database written by
volunteers; its data is available under the Open Database License. The app asks it
directly, no key is needed. Searching by name needs an account there, a barcode does not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import httpx

from backend.data_base_manager.db_config import IS_WEB

PRODUCT_URL = "https://world.openfoodfacts.org/api/v2/product/{}.json"
FIELDS = "product_name,product_name_en,ingredients,nutriments"
TIMEOUT = 20.0
#: The API stores at most this many ingredients per recipe.
MAX_INGREDIENTS = 100

_E_NUMBER = re.compile(r"(?:en:)?(e\d{3,4}(?:[a-z]|i{1,3}|iv)?)", re.IGNORECASE)
#: Names of a group of additives ("emulsifier: lecithins"); what counts is what it contains.
_ADDITIVE_CLASSES = {
    "acid", "acidity-regulator", "anti-caking-agent", "antioxidant", "colour", "emulsifier", "firming-agent",
    "flavour-enhancer", "gelling-agent", "glazing-agent", "humectant", "preservative", "raising-agent",
    "stabiliser", "sweetener", "thickener",
}
#: Names of Open Food Facts -> names the nutrition data is found under (``nutrition_service``).
_SAME_INGREDIENT = {
    "colza oil": "canola oil",
    "rapeseed oil": "canola oil",
    "courgette": "zucchini",
    "aubergine": "eggplant",
    "fat reduced cocoa": "cocoa powder",
    "fat reduced cocoa powder": "cocoa powder",
    "cocoa paste": "chocolate liquor",
    "cocoa mass": "chocolate liquor",
    "skimmed milk": "skim milk",
    "skimmed milk powder": "nonfat dry milk",
    "soya lecithin": "soy lecithin",
    "soya bean": "soybeans",
    "soya oil": "soybean oil",
    "invert sugar syrup": "invert sugar",
    "maize": "corn",
    "maize starch": "corn starch",
    "maize flour": "corn flour",
    "alcohol vinegar": "distilled vinegar",
    "hen egg": "eggs",
    "flavouring": "natural flavors",
    "natural flavouring": "natural flavors",
}
#: The English names of common additives; labels print them in the language of the country.
_E_NAMES = {
    "e202": "potassium sorbate",
    "e211": "sodium benzoate",
    "e250": "sodium nitrite",
    "e270": "lactic acid",
    "e296": "malic acid",
    "e300": "ascorbic acid",
    "e322": "lecithin",
    "e322i": "lecithin",
    "e330": "citric acid",
    "e334": "tartaric acid",
    "e338": "phosphoric acid",
    "e407": "carrageenan",
    "e410": "locust bean gum",
    "e412": "guar gum",
    "e415": "xanthan gum",
    "e420": "sorbitol",
    "e440": "pectin",
    "e440i": "pectin",
    "e500": "sodium carbonate",
    "e500i": "sodium carbonate",
    "e500ii": "sodium bicarbonate",
    "e503": "ammonium bicarbonate",
    "e503ii": "ammonium bicarbonate",
    "e621": "monosodium glutamate",
    "e951": "aspartame",
    "e955": "sucralose",
    "e967": "xylitol",
    "e968": "erythritol",
}
#: Field of the nutrition label -> name at Open Food Facts, per 100 g.
_NUTRIMENTS = {
    "kcal": "energy-kcal_100g",
    "fat": "fat_100g",
    "carbs": "carbohydrates_100g",
    "protein": "proteins_100g",
    "salt": "salt_100g",
}


@dataclass
class PackagedProduct:
    name: str
    #: Name -> printed percentage (None if the package does not say it), in label order.
    ingredients: dict[str, float | None]
    #: Printed values per 100 g, by field of the nutrition label.
    nutrition: dict[str, float] = field(default_factory=dict)


def clean_barcode(text: str | None) -> str | None:
    """The digits of a barcode, or None if the text is none (they have 8 to 14 digits)."""
    digits = re.sub(r"[\s-]", "", text or "")
    return digits if re.fullmatch(r"[0-9]{8,14}", digits) else None


def find(barcode: str) -> PackagedProduct | None:
    """The product with this barcode, or None if Open Food Facts does not know it."""
    # Browsers send their own User-Agent and do not let a page change it.
    headers = {} if IS_WEB else {"User-Agent": "RecipeApp/1.0"}
    response = httpx.get(PRODUCT_URL.format(barcode), params={"fields": FIELDS}, headers=headers, timeout=TIMEOUT)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    body = response.json()
    product = body.get("product")
    return _parse(product) if body.get("status") == 1 and product else None


def _parse(product: dict) -> PackagedProduct:
    name = product.get("product_name_en") or product.get("product_name") or ""
    nutriments = product.get("nutriments") or {}
    nutrition = {}
    for key, source in _NUTRIMENTS.items():
        value = _number(nutriments.get(source))
        if value is not None:
            nutrition[key] = round(value, 2)
    return PackagedProduct(" ".join(str(name).split())[:100], _ingredients(product.get("ingredients")), nutrition)


def _ingredients(items) -> dict[str, float | None]:
    found: dict[str, float | None] = {}
    previous = 100.0
    for item in _without_classes(items or []):
        name = _name(item)
        if not name or name in found or len(found) == MAX_INGREDIENTS:
            continue
        percent = _number(item.get("percent"))
        # Labels list ingredients from most to least; a larger number belongs to something else,
        # such as the share of an ingredient within another one.
        if percent is not None and 0 < percent <= previous:
            previous = percent
        else:
            percent = None
        found[name] = percent
    return found


def _without_classes(items: list[dict]):
    """The ingredients of the first level, with the contents of groups of additives in their place."""
    for item in items:
        parts = item.get("ingredients") or []
        is_class = str(item.get("id") or "").removeprefix("en:") in _ADDITIVE_CLASSES
        if parts and (is_class or all(_E_NUMBER.fullmatch(str(part.get("id") or "")) for part in parts)):
            yield from parts
        else:
            yield item


def _name(item: dict) -> str:
    """English where Open Food Facts knows the ingredient, else as it is printed."""
    id_, text = str(item.get("id") or ""), " ".join(str(item.get("text") or "").split())
    additive = _E_NUMBER.fullmatch(id_) or _E_NUMBER.fullmatch(text)
    if additive:
        text = _E_NAMES.get(additive[1].lower()) or (additive[1].upper() if _E_NUMBER.fullmatch(text) else text)
        return text[:1].upper() + text[1:100]
    if item.get("is_in_taxonomy") and id_.startswith("en:"):
        text = _familiar(id_[3:].replace("-", " "))
    return text[:100].strip().capitalize()


def _familiar(name: str) -> str:
    """The name the app knows: Open Food Facts writes "hazelnut", USDA "hazelnuts"."""
    from backend.glossary import GERMAN_TO_ENGLISH
    from backend.nutrition_service import USDA_NAMES

    known = USDA_NAMES.keys() | set(GERMAN_TO_ENGLISH.values())
    if name in _SAME_INGREDIENT:
        return _SAME_INGREDIENT[name]
    if name not in known:
        for plural in (name + "s", name + "es"):
            if plural in known:
                return plural
    return name


def _number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
