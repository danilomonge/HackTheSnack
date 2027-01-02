import flet as ft

from backend.nutrition_targets import SODIUM_MG_PER_G_SALT
from frontend.src.styles import Styles

#: key, label, unit, largest possible value per 100 g
FIELDS = (
    ("kcal", "Energy", "kcal", 900.0),
    ("fat", "Fat", "g", 100.0),
    ("carbs", "Carbohydrates", "g", 100.0),
    ("protein", "Protein", "g", 100.0),
    ("salt", "Salt", "g", 100.0),
)


class NutritionLabelUI:
    """The optional nutrition table of the package; what is filled in guides the estimate."""

    def __init__(self, page: ft.Page, on_change=None):
        self.page = page
        self.fields = {
            key: ft.TextField(
                label=label,
                suffix_text=unit,
                width=150,
                dense=True,
                keyboard_type=ft.KeyboardType.TEXT,  # NUMBER opens a keyboard without a decimal point on iPhones.
                on_change=on_change,
                **Styles.input_style(),
            )
            for key, label, unit, _ in FIELDS
        }
        self.box = ft.Container(
            content=ft.Column(
                [
                    Styles.build_explanation(
                        "Copy the values per 100 g from the package, as many as you like. The recipe is then "
                        "estimated so that its ingredients add up to them. It works best for products that "
                        "lose no water, unlike bread or biscuits."
                    ),
                    ft.Row(
                        list(self.fields.values()),
                        wrap=True,
                        spacing=10,
                        run_spacing=10,
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                ],
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=Styles.BOX_COLOR,
            border_radius=Styles.BORDER_RADIUS,
            padding=12,
            width=Styles.fit_width(page, 600),
            visible=False,
        )
        self.button = Styles.build_button("", on_click=self.toggle, icon=ft.Icons.RESTAURANT_MENU)
        self._name_button()

    def _name_button(self) -> None:
        self.button.text = "Hide Nutrition Label" if self.box.visible else "Add Nutrition Label (optional)"

    def show(self, visible: bool) -> None:
        self.box.visible = visible
        self._name_button()

    def toggle(self, e=None) -> None:
        self.show(not self.box.visible)
        self.page.update()

    def clear(self) -> None:
        for field in self.fields.values():
            field.value = ""
            field.error_text = None

    def fill(self, values: dict[str, float]) -> None:
        """Replaces the values, given by the key of their field, and shows them if there are any."""
        self.clear()
        for key, value in values.items():
            self.fields[key].value = f"{value:g}"
        self.show(bool(values))

    def copy_from(self, other: "NutritionLabelUI") -> None:
        for key, field in self.fields.items():
            field.value = other.fields[key].value
        self.show(other.box.visible)

    def read(self) -> dict[str, float] | None:
        """
        The filled-in values with salt converted to ``sodium`` (mg); {} if there are none.
        None if one is not possible, which is then marked at its field.
        """
        values, valid = {}, True
        for key, _, unit, largest in FIELDS:
            field = self.fields[key]
            field.error_text = None
            text = (field.value or "").strip().replace(",", ".")
            if not text:
                continue
            try:
                number = float(text)
            except ValueError:
                number = -1.0
            if 0 <= number <= largest:
                values[key] = number
            else:
                field.error_text = f"0 to {largest:g} {unit}"
                valid = False
        if not valid:
            self.show(True)
            return None
        if "salt" in values:
            values["sodium"] = values.pop("salt") * SODIUM_MG_PER_G_SALT
        return values
