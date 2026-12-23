"""Input survives a layout change, and messages about old input disappear."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.translation import Translation
from backend.data_base_manager.ingredient_manager import IngredientManager
from frontend.src.add_product_table.logic.data_builder import IngredientDataBuilder
from frontend.src.add_product_table.table_ui.product_table_ui import ProductTableUI
from frontend.src.styles import Styles


def page_of(width):
    page = MagicMock()
    page.width = width
    page.views = []
    return page


def generator(width):
    view = ProductTableUI(page_of(width))
    view.ingredient_rows.update = lambda: None
    return view


def test_rotating_the_phone_keeps_everything():
    old = generator(390)
    old.product_name.value = "Limo"
    for name, percentage in (("Water", "60"), ("Sugar", "")):
        old.ingredient_manager.add_ingredient_row(old.page)
        row = old.ingredient_manager.ingredients[-1]
        IngredientDataBuilder.get_name_input(row).value = name
        IngredientDataBuilder.get_percent_input(row).value = percentage
    old.result_dict = {"Water": {"mean": 60.0, "variation": 0.0}}
    old.is_submitted = True
    old._set_feedback("done", Styles.GREEN_COLOR)

    new = generator(844)
    new.copy_from(old)

    assert new.product_name.value == "Limo"
    assert IngredientDataBuilder.build_data_from_rows(new.ingredient_manager.ingredients) == {
        "Water": 0.6, "Sugar": None,
    }
    assert new.result_dict == old.result_dict
    assert new.feedback.value == "done"
    assert not new.save_button.disabled


def test_editing_removes_the_previous_message():
    view = generator(1440)
    for edit in (view.on_product_name_change, view.on_user_input_change):
        view._set_feedback("Recipe saved", Styles.GREEN_COLOR)
        edit()
        assert view.feedback.value == ""


def test_layout_classes():
    assert [Styles.layout(SimpleNamespace(width=w)) for w in (390, 700, 1440, None)] == [
        "phone", "tablet", "desktop", "desktop",
    ]


def test_every_ingredient_page_is_read(monkeypatch):
    def fake(name, page):
        count = {1: IngredientManager.PAGE_SIZE, 2: 3}[page]
        items = [{"id": page * 1000 + i, "name": f"P{page}-{i}"} for i in range(count)]
        return SimpleNamespace(status_code=200, json=lambda: {"data": items})

    monkeypatch.setattr(IngredientManager, "find_ingredient_list", fake)
    assert len(Translation.collect_ingredient_dict(raise_errors=True)) == IngredientManager.PAGE_SIZE + 3
