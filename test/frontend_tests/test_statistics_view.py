"""Tests of the Statistics page logic (no backend needed)."""

import flet as ft

from backend.translation import Translation
from frontend.src.styles import Styles
from frontend.src.views import statistics_view
from frontend.src.views.statistics_view import StatisticsView


class Page:
    def __init__(self):
        self.updated = 0

    def update(self, *args, **kwargs):
        self.updated += 1


RESULTS = {"data": [
    {"ingredientName": "PEANUTS", "productName": "PEANUT BUTTER", "evaluationDate": "2026-04-19T10:38:45.544+00:00", "ingredientMeanPercentage": 85.7},
    {"ingredientName": "SALT", "productName": "PEANUT BUTTER", "evaluationDate": "2026-04-19T10:38:45.544+00:00", "ingredientMeanPercentage": 14.3},
    {"ingredientName": "PEANUTS", "productName": "PEANUT BUTTER", "evaluationDate": "2026-04-20T09:00:00.000+00:00", "ingredientMeanPercentage": 73.0},
]}


def test_only_ingredient_parsing_handles_empty_data():
    view = StatisticsView(Page())  # type: ignore[arg-type]
    assert view._parse_only_ingredient_data({"data": []}) == ({}, set())


def test_chart_is_built_for_product_results():
    view = StatisticsView(Page())  # type: ignore[arg-type]
    chart = view.build_ingredient_line_chart(RESULTS)
    assert isinstance(chart, ft.Column)
    line_chart = chart.controls[1]
    assert isinstance(line_chart, ft.LineChart)
    assert len(line_chart.data_series) == 2  # PEANUTS and SALT


def test_confirm_without_selection_shows_a_hint():
    page = Page()
    view = StatisticsView(page)  # type: ignore[arg-type]
    view.build()
    view.on_confirm(None)
    assert "select a product" in view.status_text.value.lower()


def test_confirm_with_no_saved_results_says_so(monkeypatch):
    page = Page()
    view = StatisticsView(page)  # type: ignore[arg-type]
    view.build()
    view.product_dict = {"PEANUT BUTTER": 1}
    view.product_dropdown.value = "PEANUT BUTTER"

    class Empty:
        status_code = 200

        @staticmethod
        def json():
            return {"data": []}

    monkeypatch.setattr(
        statistics_view.EvaluationManager, "find_evaluation_product_ingredient", staticmethod(lambda p, i: Empty())
    )
    view.on_confirm(None)
    assert "no saved recipes" in view.status_text.value.lower()
    assert view.chart_container.content is None


def test_load_dropdown_data_reports_offline_database(monkeypatch):
    page = Page()
    view = StatisticsView(page)  # type: ignore[arg-type]
    view.build()

    def offline(raise_errors=False):
        raise ConnectionError("Connection refused")

    monkeypatch.setattr(Translation, "collect_product_dict", staticmethod(offline))
    view.load_dropdown_data()
    assert "offline" in view.status_text.value.lower()


def test_lines_contain_only_saved_versions():
    view = StatisticsView(Page())  # type: ignore[arg-type]
    chart = view.build_ingredient_line_chart(RESULTS).controls[1]
    peanuts, salt = ([(p.x, p.y) for p in line.data_points] for line in chart.data_series)
    assert peanuts == [(1, 85.7), (2, 73.0)]  # no point at zero, none after the last version
    assert salt == [(1, 14.3)]
    assert (chart.min_x, chart.max_x) == (0, 3)


def test_single_saved_version_is_shown_as_bars_largest_first():
    view = StatisticsView(Page())  # type: ignore[arg-type]
    bars = view.build_ingredient_line_chart({"data": list(reversed(RESULTS["data"][:2]))})
    assert [row.controls[0].controls[0].value for row in bars.controls] == ["PEANUTS", "SALT"]  # type: ignore[attr-defined]
    assert bars.controls[0].controls[1].value == 0.857  # type: ignore[attr-defined]


def test_selecting_a_product_shows_its_chart_and_clear_resets_everything(monkeypatch):
    class Response:
        status_code = 200

        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

    monkeypatch.setattr(statistics_view.RecipeManager, "find_product_ingredient_list", lambda product_id: Response({}))
    monkeypatch.setattr(Translation, "product_table_filter", lambda data: ({"PEANUTS": 1}, {}))
    asked = []
    monkeypatch.setattr(statistics_view.EvaluationManager, "find_evaluation_product_ingredient",
                        lambda *ids: asked.append(ids) or Response(RESULTS))
    view = StatisticsView(Page())  # type: ignore[arg-type]
    view.build()
    view.product_dict, view.ingredient_dict = {"PEANUT BUTTER": 1}, {"PEANUTS": 1, "SALT": 2}
    old = view.product_dropdown
    old.value = "PEANUT BUTTER"
    view.on_product_select(None)
    assert asked == [(1, 0)]
    assert view.chart_container.content is not None
    assert [option.key for option in view.ingredient_dropdown.options] == ["PEANUTS"]

    view.on_clear(None)
    assert view.chart_container.content is None
    assert view.product_container.content is view.product_dropdown is not old
    assert view.product_dropdown.value is None
    assert view.status_text.value == statistics_view.HINT


def test_colours_are_never_repeated():
    colors = [Styles.series_color(index) for index in range(12)]
    assert len(set(colors[:8])) == 8
    assert set(colors[8:]) == {Styles.SERIES_REST_COLOR}


def test_failed_loading_offers_to_try_again(monkeypatch):
    view = StatisticsView(Page())  # type: ignore[arg-type]
    view.build()

    def offline():
        raise OSError

    monkeypatch.setattr(view, "get_products_and_ingredients", offline)
    view.load_dropdown_data()
    assert view.retry_button.visible

    monkeypatch.setattr(view, "get_products_and_ingredients", lambda: (["COLA"], ["SUGAR"]))
    view.retry_button.on_click(None)
    assert not view.retry_button.visible
    assert view.status_text.value == statistics_view.HINT
