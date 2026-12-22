"""Percentages that can never form a recipe are explained before estimating."""

import flet as ft
import pytest

from frontend.src.add_product_table.logic.input_validator import InputValidator


class Page:
    def update(self):
        pass


def row(name, value):
    return ft.Container(
        content=ft.Row(
            [
                ft.Container(content=ft.TextField(value=name)),
                ft.Container(content=ft.Row([ft.IconButton(), ft.TextField(value=value), ft.IconButton()])),
            ]
        )
    )


def validate(*values):
    message = ft.Text()
    rows = [row(f"Ingredient {i}", value) for i, value in enumerate(values)]
    ok = InputValidator.validate_all_inputs(ft.TextField(value="Product"), rows, message, Page())
    return ok, message.value


def test_order_is_checked_across_empty_rows():
    ok, message = validate("40", "", "45", "")
    assert not ok and "descending order" in message


def test_total_that_cannot_reach_100_is_rejected():
    ok, message = validate("40", "", "5")
    assert not ok and "at most" in message


@pytest.mark.parametrize("values", [("60", "0.00", "5"), ("33.33", "", ""), ("", "", ""), ("50", "", "")])
def test_possible_inputs_are_accepted(values):
    ok, message = validate(*values)
    assert ok, message
