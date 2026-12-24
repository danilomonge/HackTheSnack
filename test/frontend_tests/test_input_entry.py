import flet as ft
import pytest

from frontend.src.add_product_table.logic.input_validator import InputValidator


class Page:
    def update(self):
        pass


@pytest.mark.parametrize("typed", ["0.05", "5.05", "12.05", "10.01", "7", "33.3"])
def test_typing_a_percentage_keeps_the_typed_digits(typed):
    field = ft.TextField(value="")
    handler = InputValidator.fix_input_while_typing([""], Page())
    for character in typed:
        field.value += character
        handler(type("Event", (), {"control": field})())
    assert field.value == typed
