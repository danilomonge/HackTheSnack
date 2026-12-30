"""Stored nutrition facts of the saved recipes: sorting, and the comparison in the recipe dialog."""

import flet as ft

from frontend.src.handle_nutritional_info import NUTRIENTS
from frontend.src.styles import Styles

#: Name of the order -> nutrient and direction (None: as the database lists them).
SORT_ORDERS: dict[str, tuple[str, int] | None] = {
    "Order added": None,
    "Fewest calories": ("kcal", 1),
    "Least fat": ("fat", 1),
    "Least carbohydrates": ("carbs", 1),
    "Least sodium": ("sodium", 1),
    "Most protein": ("protein", -1),
}

_FORMATS = {key: (label, unit, digits) for key, _, label, unit, digits in NUTRIENTS}


def amount(facts: dict, key: str) -> str:
    """A value with its unit; ``≥`` if an ingredient without data may add to it."""
    value = facts.get(key)
    incomplete = key in (facts.get("incomplete") or ())
    if value is None or (incomplete and not value):
        return "not available"
    _, unit, digits = _FORMATS[key]
    return f"{'≥ ' if incomplete else ''}{value:.{digits}f} {unit}"


def sort_titles(titles: list[str], ids: dict[str, int], nutrition: dict[int, dict], order: str) -> list[str]:
    """Complete values first, then values that may be higher, then recipes without a value."""
    chosen = SORT_ORDERS.get(order)
    if chosen is None:
        return titles
    key, direction = chosen

    def position(title: str):
        facts = nutrition.get(ids[title], {})
        value = facts.get(key)
        if value is None:
            return 2, 0
        return int(key in (facts.get("incomplete") or ())), value * direction

    return sorted(titles, key=position)


class RecipeNutritionUI:
    """Nutrition facts per 100 g of a recipe, next to those of another one if wanted."""

    def __init__(self, page: ft.Page, recipe_id: int, titles: dict[str, int], nutrition: dict[int, dict]):
        self.page = page
        self.facts = nutrition[recipe_id]
        self.others = {title: nutrition[id_] for title, id_ in titles.items() if id_ != recipe_id and id_ in nutrition}
        self.other: str | None = None
        self.table = ft.Column(spacing=4)
        self._build_table()
        self.column = ft.Column(
            [
                ft.Text("Nutrition per 100 g:", size=20, weight=ft.FontWeight.BOLD, color=Styles.TEXT_COLOR),
                *([self._selector()] if self.others else []),
                self.table,
            ],
            spacing=10,
        )

    def _selector(self) -> ft.Dropdown:
        return ft.Dropdown(
            label="Compare with",
            options=[ft.dropdown.Option(title) for title in self.others],
            width=Styles.fit_width(self.page, 300, margin=80),
            border_color=Styles.INPUT_BORDER_COLOR,
            label_style=ft.TextStyle(color=Styles.TEXT_COLOR),
            text_style=ft.TextStyle(color=Styles.TEXT_COLOR),
            on_change=lambda e: self.compare(e.control.value),
        )

    def compare(self, title: str | None) -> None:
        self.other = title
        self._build_table()
        self.page.update()

    @staticmethod
    def _row(cells: list[str], bold: bool = False) -> ft.Row:
        weight = ft.FontWeight.BOLD if bold else ft.FontWeight.NORMAL
        return ft.Row(
            [
                ft.Text(
                    cell,
                    expand=6 if number == 0 else 5,
                    size=15,
                    color=Styles.TEXT_COLOR,
                    weight=weight,
                    text_align=ft.TextAlign.LEFT if number == 0 else ft.TextAlign.RIGHT,
                )
                for number, cell in enumerate(cells)
            ],
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

    def _build_table(self) -> None:
        columns = [self.facts]
        rows = []
        if self.other in self.others:
            columns.append(self.others[self.other])
            rows.append(self._row(["", "This recipe", self.other], bold=True))
        rows += [self._row([label, *(amount(facts, key) for facts in columns)]) for key, (label, *_) in _FORMATS.items()]
        notes = []
        for facts in columns:
            missing = [name for name in facts.get("missing") or [] if name]
            if missing:
                notes.append(f"No data found for {', '.join(missing)} ({facts.get('missingShare') or 0:.1f}%).")
        if any("≥" in amount(facts, key) for facts in columns for key in _FORMATS):
            notes.append("≥ means that the real value may be higher, because data is missing.")
        notes.append("Calculated from the estimated amounts of the newest version, without guarantee.")
        rows += [ft.Text(note, size=12, color=Styles.TEXT_COLOR) for note in notes]
        self.table.controls = rows
