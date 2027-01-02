from datetime import datetime, timedelta

import flet as ft

from backend.data_base_manager.evaluation_manager import EvaluationManager
from backend.data_base_manager.recipe_manager import RecipeManager
from backend.translation import Translation
from frontend.src.styles import Styles


HINT = (
    "Choose a product to see how its recipe changed between saved versions, "
    "or an ingredient to compare its share in all products."
)


class StatisticsView:
    def __init__(self, page: ft.Page):
        self.page = page
        self.product_dropdown = ft.Dropdown()
        self.ingredient_dropdown = ft.Dropdown()
        self.status_text = ft.Text("", size=Styles.FEEDBACK_FONT_SIZE, color=Styles.TEXT_COLOR,
                                   text_align=ft.TextAlign.CENTER)
        self.retry_button = Styles.retry_button(lambda e: self.load_dropdown_data())
        self.retry_button.visible = False
        self.chart_container = ft.Container()
        self.product_dict = {}
        self.ingredient_dict = {}
        self.product_container = ft.Container()
        self.ingredient_container = ft.Container()
        self.only_ingredient = False

    def get_products_and_ingredients(self):
        """Loads products and ingredients; raises if the database is unreachable."""
        self.product_dict = Translation.collect_product_dict(raise_errors=True)
        self.ingredient_dict = Translation.collect_ingredient_dict(raise_errors=True)
        dropdown_products = list(self.product_dict.keys())
        dropdown_ingredients = list(self.ingredient_dict.keys())

        return dropdown_products, dropdown_ingredients

    def build_dropdown(self, label: str, items: list[str], on_change=None):
        return ft.Dropdown(
            label=label,
            options=[ft.dropdown.Option(item) for item in items],
            # Phones: one full-width dropdown per line.
            width=Styles.fit_width(self.page, 320, margin=64) if Styles.is_compact(self.page) else 280,
            border_color=Styles.BUTTON_FILL_COLOR,
            focused_border_color=Styles.BUTTON_FILL_COLOR,
            text_style=ft.TextStyle(color=Styles.TEXT_COLOR, size=16),
            on_change=on_change,
        )

    def on_product_select(self, e):
        """
        Limits the ingredient dropdown to the ingredients of the selected product
        and shows the chart of the product.
        """
        selected_product_id = self.product_dict.get(self.product_dropdown.value)  # type: ignore[arg-type]
        ingredients = {}
        failed = False
        if selected_product_id:
            try:
                ingredient_response = RecipeManager.find_product_ingredient_list(selected_product_id)
                ingredients, _ = Translation.product_table_filter(ingredient_response.json())
            except Exception:
                self.status_text.value = "The ingredients of this product could not be loaded."
                self.status_text.color = Styles.RED_COLOR
                failed = True

        self.ingredient_dropdown = self.build_dropdown("Select Ingredient", list(ingredients.keys()), self.on_confirm)
        self.ingredient_container.content = self.ingredient_dropdown
        self.page.update()
        if selected_product_id and not failed:
            self.on_confirm(e)

    def on_confirm(self, e):
        """
        Draws the chart for the selection:
        * product only      -> every ingredient of the product over its saved versions;
        * ingredient only   -> that ingredient across all products;
        * product + ingredient -> that ingredient in that product.
        """
        selected_product_name = self.product_dropdown.value
        selected_ingredient_name = self.ingredient_dropdown.value

        if not selected_product_name and not selected_ingredient_name:
            self.status_text.value = "Select a product, an ingredient, or both."
            self.status_text.color = Styles.RED_COLOR
            self.page.update()
            return

        product_id = self.product_dict.get(selected_product_name) if selected_product_name else 0  # type: ignore[arg-type]
        ingredient_id = (
            self.ingredient_dict.get(selected_ingredient_name.upper()) if selected_ingredient_name else 0
        )
        self.only_ingredient = bool(selected_ingredient_name and not selected_product_name)

        if (selected_product_name and not product_id) or (selected_ingredient_name and not ingredient_id):
            self.status_text.value = "The selection is no longer available. Please reload the page."
            self.status_text.color = Styles.RED_COLOR
            self.page.update()
            return

        self.status_text.value = "Loading statistics…"
        self.status_text.color = Styles.TEXT_COLOR
        self.page.update()

        try:
            response = EvaluationManager.find_evaluation_product_ingredient(product_id, ingredient_id)
            if response.status_code >= 500 or response.status_code == 429:
                data = None  # an outage, not "nothing saved"
            else:
                data = response.json() if response.status_code == 200 else {"data": []}
        except Exception:
            data = None

        if data is None:
            self.status_text.value = "The database service is offline or still starting up. Please try again."
            self.status_text.color = Styles.RED_COLOR
            self.chart_container.content = None
        elif not data.get("data"):
            self.status_text.value = "No saved recipes for this selection yet."
            self.status_text.color = Styles.TEXT_COLOR
            self.chart_container.content = None
        else:
            self.status_text.value = ""
            self.chart_container.content = self.build_ingredient_line_chart(data)
        self.page.update()

    def on_clear(self, e):
        """Resets both dropdowns and removes the chart."""
        # New dropdowns: an emptied one would still show its old text on the page.
        self.product_dropdown = self.build_dropdown("Select Product", list(self.product_dict), self.on_product_select)
        self.product_container.content = self.product_dropdown
        # Show all ingredients again (product selection had narrowed the list).
        self.ingredient_dropdown = self.build_dropdown("Select Ingredient", list(self.ingredient_dict.keys()), self.on_confirm)
        self.ingredient_container.content = self.ingredient_dropdown
        self.status_text.value = HINT
        self.status_text.color = Styles.TEXT_COLOR
        self.chart_container.content = None
        self.page.update()

    def build_ingredient_line_chart(self, data: dict) -> ft.Control:
        """
        Creates a styled Flet LineChart showing mean percentage of each ingredient over evaluation dates.

        Args:
            data (dict): JSON-like dict containing ingredient evaluation data.

        Returns:
            ft.Control: A Column containing the chart and the legend.
        """
        # Check the ehckbox status and parse the ingredient data from the provided JSON-like dict
        if not self.only_ingredient:
            ingredient_data, dates = self._parse_product_and_ingredient_data(data)
        else: 
            ingredient_data, dates = self._parse_only_ingredient_data(data)
        # Get all unique dates and a mapping from date to x-axis position
        all_dates, date_to_x = self._get_all_dates_and_mapping(dates)
        # Get a color palette for the lines
        if len(all_dates) == 1:
            return self._create_bars(ingredient_data)  # a line needs at least two versions
        # Create line data for the chart
        lines = self._create_line_data(ingredient_data, date_to_x)
        # Create x-axis labels based on the number of unique dates
        x_labels = self._create_x_labels(len(all_dates))
        # Create y-axis labels for percentage values
        y_labels = self._create_y_labels()
        # Create the legend (the ingredient names with colors) for the chart
        legend = self._create_legend(ingredient_data)
        # Create the line chart with the prepared data
        chart = self._create_chart(lines, x_labels, y_labels, max_x=len(all_dates) + 1)
        # Return a Column containing the legend and the chart
        return ft.Column(controls=[legend, chart])

    # ----------------- Helper Functions -----------------

    def _parse_product_and_ingredient_data(self, data):
        """
        Parses the ingredient data from the provided JSON-like dict and returns a dictionary with ingredient names as keys
        and lists of (date, percentage) tuples as values.
        """
        ingredient_data = {}
        all_dates = set()
        
        # Convert the data into a dictionary
        for item in data.get("data", []):
            name = item["ingredientName"]
            date = item["evaluationDate"]
            percentage = item["ingredientMeanPercentage"]
            # Create a new entry for the ingredient if it doesn't exist
            if name not in ingredient_data:
                ingredient_data[name] = []
            # Add the date and percentage to the ingredient's list
            ingredient_data[name].append((date, percentage))
            all_dates.add(date)
        return ingredient_data, all_dates
    
    def _parse_only_ingredient_data(self, data):
        """
        Parses ingredient data and aligns evaluations across products.
        Assigns virtual ISO dates for evaluation rounds to keep compatibility.
        Returns:
            - product_data: dict with product names as keys and lists of (virtual_date, percentage) tuples as values
            - all_dates: set of virtual ISO dates for the x-axis
        """
        product_data = {}
        eval_rounds = {}

        # Group data by product
        for item in data.get("data", []):
            product_name = Translation.product_label(item["productName"], item.get("productPrivate"))
            date = item["evaluationDate"]
            percentage = item["ingredientMeanPercentage"]

            if product_name not in product_data:
                product_data[product_name] = []
                eval_rounds[product_name] = []

            eval_rounds[product_name].append(date)
            product_data[product_name].append((date, percentage))

        if not eval_rounds:
            return {}, set()

        # Determine max number of evaluations
        max_evals = max(len(evals) for evals in eval_rounds.values())

        # Generate virtual ISO dates (e.g., 2025-01-01, 2025-02-01, …)
        base_date = datetime(2025, 1, 1)  # Arbitrary starting point
        virtual_dates = [
            (base_date + timedelta(days=30 * i)).date().isoformat()
            for i in range(max_evals)
        ]

        aligned_product_data = {}

        for product, records in product_data.items():
            # Sort records by actual date
            sorted_records = sorted(records, key=lambda r: datetime.fromisoformat(r[0]))
            aligned_points = []

            for i, v_date in enumerate(virtual_dates):
                if i < len(sorted_records):
                    _, percentage = sorted_records[i]
                else:
                    # Fill missing evaluations with 0.0 or None
                    percentage = 0.0
                aligned_points.append((v_date, percentage))

            aligned_product_data[product] = aligned_points

        return aligned_product_data, set(virtual_dates)
    

    def _get_all_dates_and_mapping(self, all_dates):
        """
        Gets all unique dates from the data and creates a mapping from date to x-axis position.
        Returns a sorted list of all dates and a dictionary mapping each date to its x-axis position
        """
        # Extract all unique dates from the data
        all_dates = sorted(
            all_dates,
            key=lambda d: datetime.fromisoformat(d)
        )
        # Saved versions are numbered from 1
        date_to_x = {date: idx + 1 for idx, date in enumerate(all_dates)}
        return all_dates, date_to_x

    def _create_line_data(self, ingredient_data, date_to_x):
        """
        Creates line data for the chart from the given data.
        Returns a list of LineChartData objects, each representing a line for an ingredient.
        """
        lines = []

        # Iterate over each ingredient and its records to create line data points
        for idx, (ingredient, records) in enumerate(ingredient_data.items()):
            # One point per saved version that contains the ingredient, nothing else.
            points = [
                ft.LineChartDataPoint(
                    x=date_to_x[date], y=y, tooltip=f"{ingredient}: {y:g}%",
                    tooltip_style=ft.TextStyle(color=Styles.TEXT_COLOR),
                )
                for date, y in sorted(records, key=lambda r: r[0])
                if y > 0.0
            ]
            if not points:
                continue

            # Join the points into a line with the specified color and stroke width
            lines.append(
                ft.LineChartData(
                    data_points=points,
                    stroke_width=2,
                    curved=False,
                    point=True,  # a single saved version is still visible
                    color=Styles.series_color(idx),
                )
            )
        return lines

    def _create_bars(self, ingredient_data) -> ft.Control:
        """One bar per ingredient (or product) when there is a single saved version, largest first."""
        shares = sorted(((records[0][1], name) for name, records in ingredient_data.items()), reverse=True)
        width = Styles.fit_width(self.page, 640, margin=56)
        return ft.Column(
            [
                ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(name, color=Styles.TEXT_COLOR, size=15, expand=True),
                                ft.Text(f"{share:g}%", color=Styles.TEXT_COLOR, size=15, weight=ft.FontWeight.BOLD),
                            ],
                        ),
                        ft.ProgressBar(
                            value=share / 100,
                            bar_height=10,
                            color=Styles.SERIES_COLORS[0],
                            bgcolor=Styles.BOX_COLOR,
                            border_radius=4,
                            semantics_label=name,
                        ),
                    ],
                    spacing=4,
                )
                for share, name in shares
            ],
            width=width,
            spacing=14,
        )

    def _create_x_labels(self, total_dates):
        """
        Creates x-axis labels for the chart, labeling each recipe version.
        """
        return [
            ft.ChartAxisLabel(
                label=ft.Container(
                    content=(
                        ft.Text(f"{i}", color=Styles.TEXT_COLOR) if 0 < i <= total_dates else ft.Text("")
                    ),
                    padding=ft.padding.only(top=10),
                ),
                value=i,
            )
            for i in range(total_dates + 2)
        ]

    def _create_y_labels(self):
        """
        Creates y-axis labels for the chart, labeling percentage values from 0% to 100% in steps of 10%.
        """
        return [
            ft.ChartAxisLabel(
                value=y,
                label=ft.Container(
                    content=ft.Text(f"{y}%", color=Styles.TEXT_COLOR),
                    padding=ft.padding.only(right=5),
                ),
            )
            for y in range(0, 110, 10)
        ]

    def _create_legend(self, ingredient_data):
        """
        Creates a legend for the chart, showing ingredient names with corresponding colors.
        Returns a Container with a Row of items, each containing a colored circle and the ingredient name.
        """
        items = [
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Container(
                            width=12,
                            height=12,
                            bgcolor=Styles.series_color(idx),
                            border_radius=6,
                        ),
                        ft.Text(
                            name, size=12, color=Styles.TEXT_COLOR, weight=ft.FontWeight.BOLD
                        ),
                    ],
                    spacing=5,
                    tight=True,  # several entries per line
                ),
                padding=ft.padding.only(right=12),
            )
            for idx, name in enumerate(ingredient_data)
        ]

        return ft.Container(
            content=ft.Row(controls=items, wrap=True), padding=ft.padding.only(left=10, bottom=10)
        )

    def _create_chart(self, lines, x_labels, y_labels, max_x):
        """
        Creates the final LineChart with the provided labels, grid lines, and styling
        """
        return ft.LineChart(
            data_series=lines,  # List of LineChartData (one line per ingredient)
            tooltip_bgcolor=ft.Colors.BLUE_GREY_100,
            bgcolor=Styles.CHART_BACKGROUND_COLOR,
            left_axis=ft.ChartAxis(
                labels=y_labels,
                labels_size=50,
                labels_interval=10,
            ),
            bottom_axis=ft.ChartAxis(
                labels=x_labels,
                labels_size=50,
                labels_interval=1,
                title=ft.Text(
                    "Saved versions", size=16, color=Styles.CHART_TEXT_PERC_AND_TIME_COLOR
                ),
                title_size=20,
            ),
            min_x=0,
            max_x=max_x,
            min_y=0,
            max_y=100,
            horizontal_grid_lines=ft.ChartGridLines(
                interval=10, color=Styles.CHART_GRID_COORDINATE_LINES_COLOR, width=0.2
            ),  # one horizontal line per 10 %
            vertical_grid_lines=ft.ChartGridLines(
                interval=1, color=Styles.CHART_GRID_COORDINATE_LINES_COLOR, width=0.2
            ),  # one vertical line per saved recipe version
            height=400,
        )

    def load_dropdown_data(self):
        """Fetches products and ingredients and fills the dropdowns."""
        self.status_text.value = "Loading products… The database may need up to a minute to wake up."
        self.status_text.color = Styles.TEXT_COLOR
        self.retry_button.visible = False
        self.page.update()

        try:
            dropdown_product_data, dropdown_ingredient_data = self.get_products_and_ingredients()
        except Exception:
            self.status_text.value = "The database service is offline or still starting up."
            self.status_text.color = Styles.RED_COLOR
            self.retry_button.visible = True
            self.page.update()
            return
        self.product_dropdown.options = [ft.dropdown.Option(item) for item in dropdown_product_data]
        self.ingredient_dropdown.options = [ft.dropdown.Option(item) for item in dropdown_ingredient_data]

        if dropdown_product_data:
            self.status_text.value = HINT
        else:
            self.status_text.value = "No saved recipes yet. Save one in the Recipe Generator to see statistics."
        self.page.update()

    def build(self):
        """
        Builds the StatisticsView UI with empty dropdowns (data loads in background).
        """
        self.product_dropdown = self.build_dropdown(
            "Select Product", [], on_change=self.on_product_select
        )
        self.ingredient_dropdown = self.build_dropdown(
            "Select Ingredient", [], on_change=self.on_confirm
        )
        self.product_container.content = self.product_dropdown
        self.ingredient_container.content = self.ingredient_dropdown

        buttons_row = ft.Row(
            [
                Styles.build_button(
                    text="Show chart",
                    icon=ft.Icons.SHOW_CHART,
                    on_click=self.on_confirm
                ),
                Styles.build_button(
                    text="Clear",
                    icon=ft.Icons.CLEAR,
                    on_click=self.on_clear,
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=10
        )
        
        return ft.Column(
            controls=[
                ft.Container(
                    content=ft.Column(
                        controls=[
                            Styles.build_title("Recipe Statistics", self.page), # Main title
                            ft.Row(
                                controls=[
                                    self.product_container,
                                    self.ingredient_container,
                                ],
                                alignment=ft.MainAxisAlignment.CENTER,
                                spacing=20,
                                run_spacing=12,
                                wrap=True,
                            ),
                            buttons_row,
                            self.status_text,
                            self.retry_button,
                            self.chart_container,  # Chart placeholder
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    alignment=ft.alignment.center,
                    bgcolor=Styles.BACKGROUND_COLOR,
                    padding=20,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            expand=True,
            scroll=ft.ScrollMode.AUTO,  # legend and chart are taller than a phone
            spacing=20
        )
