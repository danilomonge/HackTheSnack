import flet as ft
from frontend.src.styles import Styles
from frontend.src.handle_nutritional_info import NutritionalInfoHandler


class RecipeResultUI:
    """
    Builds the UI to show the recipe result using the provided data.
    """

    # Static variable to keep track of the current result container
    _current_result_container = None 

    def __init__(self, page: ft.Page):
        """
        Sets up the result UI.

        Args:
            page (ft.Page): The Flet page to update.
        """
        self.page = page
        self.table = ft.Column()
        self.message = ft.Text(value="", size=Styles.FEEDBACK_FONT_SIZE, color=Styles.RED_COLOR)
        
        self.explanation_visible = False

        self.result_text_container = self.build_result_text()
        self.result_text_container.visible = False  

        self.toggle_button = Styles.build_button(
            "Show Explanation",
            icon=ft.Icons.INFO,
            on_click=self.toggle_explanation
        )
        self.ingredient_rows: list[tuple[ft.Container, ft.Container, ft.Container]] = []
        self.nutrition_handler = NutritionalInfoHandler(page)

    @staticmethod
    def build_placeholder() -> ft.Column:
        """What the results section shows while there is no recipe."""
        return ft.Column(
            [
                Styles.build_title("Generated Recipe"),
                ft.Text(
                    "Your recipe will appear here after you press Submit Product.",
                    color=Styles.TEXT_COLOR,
                    italic=True,
                    text_align=ft.TextAlign.CENTER,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
        )

    def show_recipe(self, result: dict[str, dict[str, float]]):
        """
        Displays the recipe result in a table.

        Args:
            result (dict): Final recipe data.
        """
        self._last_result = result
        self.page.update()
        self.build_result_table(result)

    def show_error(self):
        """
        Displays an error message if generation failed.
        """
        self.message.value = "❌ Could not generate recipe. Please check your inputs."
        self.message.color = Styles.RED_COLOR
        self.page.update()
    
    def build_result_text(self) -> ft.Container:
        """
        Creates a short note explaining the mean and std.

        Returns:
            ft.Container: Instructional text in a styled container.
        """
        return ft.Container(
            content = ft.Column(
                [
                    Styles.build_explanation(
                        "💬 Explanation of your results:"
                    ),
                    Styles.build_explanation(
                        "• Amount: shows the average percentage that each ingredient in your recipe has."
                    ),
                    Styles.build_explanation(
                        "• Variation: shows you how much the percentage might vary."
                    ),
                    Styles.build_explanation(
                        "• Nutrition facts: gives the standard nutritional info of the selected ingredient."
                    ),
                ],
                spacing=5,
                alignment=ft.MainAxisAlignment.START,
                horizontal_alignment=ft.CrossAxisAlignment.START,
            ),
            alignment=ft.alignment.center,
            padding=ft.padding.symmetric(vertical=6, horizontal=10),
            bgcolor=Styles.BOX_COLOR,
            visible=False,
            )
    
    def make_icon_button(self, ingredient_name, amount):
        return Styles.icon_button(icon="search", on_click=lambda e: self.nutrition_handler.show_nutritional_info(ingredient_name, amount), color=Styles.SEARCH_ICON_COLOR, tooltip="View nutrition info")

    def toggle_explanation(self, e):
        """
        Toggles the visibility of the explanation text.
        Args:
            e (ft.ControlEvent): The event triggered by the button click.
        """
        container = self.result_text_container 
        container.visible = not container.visible
        e.control.text = "Hide Explanation" if container.visible else "Show Explanation"
        self.page.update()

    def build_result_table(self, result: dict[str, dict[str, float]]):
        """
        Builds the result table.

        Args:
            result (dict): Recipe output.
        """
        
        compact = Styles.is_compact(self.page)
        # Fits the 640 px results column of the two-column desktop layout.
        col_widths = {
        "ingredient": 150,
        "amount": 120,
        "variation": 120,
        "actions": 125,
        }
        if compact:
            # Phones: four narrow columns fit a ~350 px wide screen.
            col_widths = {"ingredient": 88, "amount": 60, "variation": 62, "actions": 40}
        header_style = {"weight": ft.FontWeight.BOLD, "color": Styles.TEXT_COLOR, "size": 12 if compact else None}
        cell_size = 13 if compact else None
        
        rows = [
            ft.Container(
                content=ft.Row(
                    [
                    ft.Container(
                        content=ft.Text("Ingredient", **header_style),
                        width=col_widths["ingredient"],
                        alignment=ft.alignment.center,
                    ),
                    ft.Container(
                        content=ft.Text("%" if compact else "% Amount", **header_style),
                        width=col_widths["amount"],
                        alignment=ft.alignment.center,
                    ),
                    ft.Container(
                        content=ft.Text("±" if compact else "± Variation", **header_style),
                        width=col_widths["variation"],
                        alignment=ft.alignment.center,
                    ),
                    ft.Container(
                        content=ft.Text("Info" if compact else "Nutrition Facts", **header_style),
                        width=col_widths["actions"],
                        alignment=ft.alignment.center,
                    ),
                ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=6 if compact else 10,
                ),
                bgcolor=Styles.TABLE_HEADER_COLOR,
                padding=10,
                border_radius=Styles.BORDER_RADIUS,
                margin=5,
            )
        ]

        for i, (name, data) in enumerate(result.items()):
            ingredient_text = ft.Container(
                content=ft.Text(name, color=Styles.TEXT_COLOR, size=cell_size, text_align=ft.TextAlign.CENTER),
                width=col_widths["ingredient"],
                alignment=ft.alignment.center,
            )
            amount_text = ft.Container(
                content=ft.Text(f"{data['mean']}%", color=Styles.TEXT_COLOR, size=cell_size),
                width=col_widths["amount"],
                alignment=ft.alignment.center,
            )
            variation_text = ft.Container(
                content=ft.Text(f"±{data['variation']}%", color=Styles.TEXT_COLOR, size=cell_size),
                width=col_widths["variation"],
                alignment=ft.alignment.center,
            )
            icon_button = ft.Container(
                content=self.make_icon_button(name, data['mean']),
                width=col_widths["actions"],
                alignment=ft.alignment.center,
            )

            self.ingredient_rows.append((ingredient_text, amount_text, variation_text))
            
            rows.append(
                ft.Container(
                    content=ft.Row(
                        [
                        ingredient_text,
                        amount_text,
                        variation_text,
                        icon_button,
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=6 if compact else 10,
                    ),
                    bgcolor=Styles.TABLE_ROW_COLOR,
                    padding=10,
                    border_radius=Styles.BORDER_RADIUS,
                    margin=5,
                )
            )

        self.table.controls.clear()
        self.table.controls.extend(rows)
        self.page.update()

    @staticmethod
    def clear_current_result(page: ft.Page):
        """
        Clears the current recipe result and resets the display to default state.
        
        Args:
            page (ft.Page): The Flet page instance.
        """
        if RecipeResultUI._current_result_container:
            # Find the results section container and clear it
            generator_view = next(
                (view for view in page.views if view.route == "/generator"),
                None
            )
            
            if generator_view and len(generator_view.controls) > 1:
                main_column = generator_view.controls[1]
                if isinstance(main_column, ft.Column):
                    container = main_column.controls[0]
                    if isinstance(container, ft.Container):
                        responsive_row = container.content
                        if isinstance(responsive_row, ft.ResponsiveRow):
                            if len(responsive_row.controls) >= 2:
                                results_container_wrapper = responsive_row.controls[1]
                                if isinstance(results_container_wrapper, ft.Container):
                                    # Reset the results section to default state
                                    results_container_wrapper.content = RecipeResultUI.build_placeholder()

            # Reset the static variable
            RecipeResultUI._current_result_container = None
            page.update()

    def build_chart(self, result: dict[str, dict[str, float]]) -> ft.Container:
     """
     Creates a chart based on mean percentages of the ingredients from the results.

     """
     colors = [
        "#9bb087", "#87b09f", "#87a0b0", "#878cb0", "#777d92",
        "#a487b0", "#db95bf", "#b08787", "#9f6565", "#c2a580",
     ]

     chart_sections = []
     legend_items = []
     for idx, (ingredient, data) in enumerate(result.items()):
        mean = data.get("mean", 0.0)
        color = colors[idx % len(colors)]
        chart_sections.append(
            ft.PieChartSection(
                value=mean,
                color=color,
            )
        )
        legend_items.append(
            ft.Row([
                ft.Container(
                    width=16, height=16, bgcolor=color, border_radius=8, margin=ft.margin.only(right=8)
                ),
                ft.Text(f"{ingredient}: {mean:.2f}%", color=Styles.TEXT_COLOR, size=14),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=6)
        )

     # Phones: the legend wraps below the chart instead of beside it.
     compact = Styles.is_compact(self.page)
     return ft.Container(
         content=ft.Row(
            [
                ft.PieChart(
                    sections=chart_sections,
                    width=Styles.fit_width(self.page, 350, margin=60) if compact else 350,
                    height=220 if compact else 250,
                    center_space_radius=50,
                ),
                ft.Column(
                    legend_items,
                    spacing=8,
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=compact,
            run_spacing=12,
            scroll=None if compact else ft.ScrollMode.AUTO,
        ),
        alignment=ft.alignment.center,
     )

    def _recipe_nutrition_button(self) -> list[ft.Control]:
        """The button for the nutrition facts of the whole recipe (none without a recipe)."""
        result = getattr(self, "_last_result", None)
        if not result:
            return []
        shares = {name: float(data["mean"]) for name, data in result.items()}
        return [
            Styles.build_button(
                "Nutrition of the whole recipe",
                icon=ft.Icons.RESTAURANT_MENU,
                on_click=lambda e: self.nutrition_handler.show_recipe_nutrition(shares),
            )
        ]

    def build_result_section(self) -> ft.Container:
        """
        Creates the UI container with result title, message and table.

        Returns:
            ft.Container: Container with result data.
        """
        chart = None
        if hasattr(self, "ingredient_rows") and self.ingredient_rows and hasattr(self, "table") and self.table.controls:
            if hasattr(self, "_last_result"):
                chart = self.build_chart(self._last_result)
        elif hasattr(self, "_last_result"):
            chart = self.build_chart(self._last_result)
        else:
            chart = ft.Text("No chart data available.")

        return ft.Container(
            content=ft.Column(
                [
                    Styles.build_title("Generated Recipe"),
                    self.message,
                    self.toggle_button,
                    self.result_text_container,
                    ft.Row([self.table], scroll=ft.ScrollMode.AUTO),
                    *self._recipe_nutrition_button(),
                    chart, # type: ignore
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.START,
                spacing=10,
            ),
            padding=ft.padding.only(top=0, left=20, right=20, bottom=20),
            bgcolor=Styles.BACKGROUND_COLOR,
            border_radius=Styles.BORDER_RADIUS,
            expand=True,
        )

    @staticmethod
    def display_recipe_result(page: ft.Page, recipe_data: dict[str, dict[str, float]] | None
        ):
            """
            Generates a recipe and displays it in the current view.

            Args:
                page (ft.Page): The current Flet page instance.
                ingredient_input (dict): Ingredient names and their percentages.
            """
            # Get the generator view column that contains the UI
            generator_view = next(
                (view for view in page.views if view.route == "/generator"),
                None
            )
            
            if generator_view and len(generator_view.controls) > 1:
                # Safely access the column that contains our content
                main_column = generator_view.controls[1]
                if isinstance(main_column, ft.Column):
                    container = main_column.controls[0]
                    if isinstance(container, ft.Container):
                        responsive_row = container.content
                        if isinstance(responsive_row, ft.ResponsiveRow):
                            # Get the second container (results section) from ResponsiveRow
                            if len(responsive_row.controls) >= 2:
                                results_container_wrapper = responsive_row.controls[1]
                                if isinstance(results_container_wrapper, ft.Container):

                                    # Step 1: Remove any existing result container
                                    if RecipeResultUI._current_result_container:
                                        try:
                                            page.controls.remove(RecipeResultUI._current_result_container)  # type: ignore
                                        except ValueError:
                                            pass
                            
                                    # Step 2: Set up the UI
                                    result_ui = RecipeResultUI(page)

                                    # Step 3: Show result or error
                                    if recipe_data:
                                        result_ui.show_recipe(recipe_data)  # type: ignore
                                    else: result_ui.show_error()

                                    # Step 4: Add to page and update
                                    result_container = result_ui.build_result_section()
                                    results_container_wrapper.content = result_container
                                    RecipeResultUI._current_result_container = result_container #type: ignore
                                    page.update()
