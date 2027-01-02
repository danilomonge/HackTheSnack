import flet as ft
from frontend.src.add_product_table.table_ui.ingredient_row_manager import IngredientRowManager
from frontend.src.add_product_table.table_ui.nutrition_label_ui import NutritionLabelUI
from frontend.src.add_product_table.logic.data_builder import IngredientDataBuilder
from frontend.src.product_submit_handler import ProductSubmitHandler
from frontend.src.styles import Styles
from frontend.src.create_result_table.result_table_ui import RecipeResultUI
from frontend.src.add_product_table.table_ui.autofill_confirmation_window import AutofillConfirmationWindow


class ProductTableUI:
    """
    Builds the UI of a table to create a product with ingredients.

    Includes:
    - An input field for the product name
    - Buttons to search and create a product
    - A list of ingredient rows (each with name and percentage)
    - Buttons to add ingredients and submit the product
    - Validation and feedback display
    """

    def __init__(self, page: ft.Page):
        """
        Initializes the product table UI.

        Args:
            page (ft.Page): The Flet page used to build and update the UI.
        """
        self.page = page
        self.ingredient_rows = ft.Column()
        self.result_text = ft.Text(value="", color=Styles.GREEN_COLOR, size=12, weight=ft.FontWeight.BOLD)
        self.product_id = 0
        self.ingredient_ids = []
        self.recipe_ids = []
        self.result_dict: dict = {}
        self.is_submitted = False
        self.is_busy = False

        self.instruction_container = self.build_instruction_text()

        style = Styles.input_style()

        self.product_name = ft.TextField(
            label="Product Name",
            hint_text="e.g. Fruit Yogurt",
            on_submit=self.on_find_product_click,
            **style
        )
        self.product_name.on_change = self.on_product_name_change

        self.ingredient_manager = IngredientRowManager(
            self.ingredient_rows,
            self.product_name,
            self.page,
            on_user_input_change=self.on_user_input_change
        )

        self.nutrition_label = NutritionLabelUI(page, on_change=self.on_user_input_change)

        self.search_button = Styles.build_button(
            text="Search",
            on_click=self.on_find_product_click,
            icon=ft.Icons.SEARCH,
        )
        self.search_button.tooltip = "Search a saved product and load its ingredients"

        self.save_button = Styles.build_button(
            text="Save",
            on_click=self.on_save_recipe_click,
            icon=ft.Icons.SAVE,
        )

        self.barcode = ft.TextField(
            label="Barcode (optional)",
            width=300,
            hint_text="e.g. 3017620422003",
            keyboard_type=ft.KeyboardType.NUMBER,
            on_submit=self.on_barcode_click,
            **style
        )
        self.barcode_button = Styles.build_button(
            text="Load from barcode",
            on_click=self.on_barcode_click,
            icon=ft.Icons.QR_CODE_SCANNER,
        )

        self.private = ft.Checkbox(
            label="Private recipe, only visible to me",
            label_style=ft.TextStyle(color=Styles.TEXT_COLOR),
            active_color=Styles.TEXT_COLOR,
        )

        self.feedback = ft.Text(
            value="",
            color=Styles.RED_COLOR,
            size=Styles.FEEDBACK_FONT_SIZE,
            weight=ft.FontWeight.BOLD,
            text_align=ft.TextAlign.CENTER,
        )

        self.loading_indicator = ft.ProgressBar(
            visible=False, color=Styles.LOADINGBAR_COLOR, bgcolor=Styles.LOADINGBAR_BACKGROUNDCOLOR
        )

        self.update_save_button_state(enabled=False)

    # ------------------------------------------------------------------ helpers

    def _set_feedback(self, message: str, color: str) -> None:
        self.feedback.value = message
        self.feedback.color = color
        self.feedback.size = Styles.FEEDBACK_FONT_SIZE
        self.feedback.text_align = ft.TextAlign.CENTER

    def _start_busy(self, message: str) -> None:
        """Shows the progress bar and a status message before a database call."""
        self.is_busy = True
        self.loading_indicator.visible = True
        self.search_button.disabled = True
        self.barcode_button.disabled = True
        self.update_save_button_state(enabled=False)
        self._set_feedback(message, Styles.TEXT_COLOR)
        self.page.update()

    def _stop_busy(self) -> None:
        self.is_busy = False
        self.loading_indicator.visible = False
        self.search_button.disabled = False
        self.barcode_button.disabled = False
        self.page.update()

    # ------------------------------------------------------------------ actions

    def on_find_product_click(self, e=None):
        """
        Searches the entered product; if it exists, offers to load its ingredients.
        """
        if self.is_busy:
            return
        from frontend.src.product_action_handler import ProductActionHandler

        if not (self.product_name.value or "").strip():
            self._set_feedback("Please enter a product name to search.", Styles.RED_COLOR)
            self.page.update()
            return

        self._start_busy("Searching… The database may need up to a minute to wake up.")
        try:
            found = ProductActionHandler.check_if_product_exists(self.product_name, self.feedback, self.page)
        finally:
            self._stop_busy()

        if found:
            dialog = AutofillConfirmationWindow(
                self.page,
                on_confirm=self._on_autofill_confirmed,
                on_cancel=self._on_autofill_cancelled,
            )
            dialog.show_dialog()

    def _on_autofill_confirmed(self):
        from frontend.src.product_action_handler import ProductActionHandler

        self._start_busy("Loading the saved ingredients…")
        try:
            filled = ProductActionHandler.handle_search_and_fill(
                self.product_name,
                self.feedback,
                self.page,
                self.ingredient_manager,
                self.store_submission_results,
            )
        finally:
            self._stop_busy()
        if filled:
            # The recipe shown so far belongs to the previous ingredients.
            self.result_dict = {}
            RecipeResultUI.clear_current_result(self.page)
        # Loaded ingredients still need percentages and a new Submit before saving.
        self.is_submitted = False
        self.update_save_button_state(enabled=False)
        self.page.update()

    def _on_autofill_cancelled(self):
        self._set_feedback("Product found. Only the account that created it can save a new version.", Styles.GREEN_COLOR)
        self.page.update()

    def on_barcode_click(self, e=None):
        """
        Fills in the product with this barcode (Open Food Facts).
        """
        if self.is_busy:
            return
        from frontend.src.product_action_handler import ProductActionHandler

        self.result_text.value = ""
        self._start_busy("Looking up the barcode…")
        try:
            filled = ProductActionHandler.handle_barcode(
                self.barcode, self.product_name, self.ingredient_manager, self.nutrition_label, self.result_text
            )
        finally:
            self._stop_busy()
        self.feedback.value = ""  # the outcome is shown next to the barcode
        if filled:
            # The recipe shown so far belongs to the previous ingredients.
            self.result_dict = {}
            RecipeResultUI.clear_current_result(self.page)
        self.is_submitted = bool(self.result_dict) and not filled and self.is_submitted
        self.update_save_button_state(enabled=self.is_submitted)
        self.page.update()

    def on_add_click(self):
        """
        Adds a new, empty ingredient row.
        """
        self.ingredient_manager.add_ingredient_row(self.page)
        self.disable_save_button()

    def on_clearall_click(self):
        """
        Clears the product name, all ingredient rows and the generated recipe.
        """
        self.ingredient_manager.clear_all()
        self.nutrition_label.clear()
        self.barcode.value = ""
        self.result_text.value = ""
        self.result_dict = {}
        self.product_id = 0
        self.feedback.value = ""
        self.disable_save_button()

    def on_submit_click(self):
        """
        Validates the table and generates the recipe (ProductSubmitHandler).
        Save becomes available once a recipe was generated.
        """
        if self.is_busy:
            return None
        printed = self.nutrition_label.read()
        if printed is None:
            self._set_feedback("Please check the marked nutrition values.", Styles.RED_COLOR)
            self.disable_save_button()
            return None
        self.is_busy = True  # looking up the nutrition facts can take a while
        self.loading_indicator.visible = True
        self.page.update()

        try:
            result = ProductSubmitHandler.handle_submit(
                self.product_name,
                self.ingredient_manager.ingredients,
                self.feedback,
                self.page,
                self.store_submission_results,
                self.loading_indicator,
                printed,
            )
        finally:
            self.is_busy = False

        self.loading_indicator.visible = False
        self.is_submitted = bool(result)
        self.update_save_button_state(enabled=self.is_submitted)
        self.page.update()
        return result

    def on_save_recipe_click(self, e=None):
        """
        Saves the generated recipe (product, ingredients and estimated
        percentages) in the database and reports the outcome.
        """
        if self.is_busy or not self.is_submitted or not self.result_dict:
            return None
        from frontend.src.product_action_handler import ProductActionHandler

        self._start_busy("Saving… The database may need up to a minute to wake up.")
        try:
            success, message = ProductActionHandler.handle_save_new_recipe(
                self.product_name, self.result_dict, self.store_submission_results, bool(self.private.value)
            )
        finally:
            self._stop_busy()

        self._set_feedback(message, Styles.GREEN_COLOR if success else Styles.RED_COLOR)
        # After a successful save the button stays disabled until the recipe
        # changes, so the same result is not stored twice (a click already queued
        # while saving is ignored through ``is_submitted``).
        if success:
            self.is_submitted = False
        self.update_save_button_state(enabled=not success)
        self.page.update()
        return success

    def restore_result(self):
        """Shows the last generated recipe again after returning to this page."""
        if self.result_dict:
            RecipeResultUI.display_recipe_result(self.page, self.result_dict)

    def store_submission_results(self, product_id, ingredient_ids, recipe_ids, result_dict):
        if product_id is not None:
            self.product_id = product_id
        if ingredient_ids is not None:
            self.ingredient_ids = ingredient_ids
        if recipe_ids is not None:
            self.recipe_ids = recipe_ids
        if result_dict is not None:
            self.result_dict = result_dict

    def copy_from(self, other: "ProductTableUI") -> None:
        """Takes over everything typed and generated in ``other`` (same page, new layout)."""
        self.product_name.value = other.product_name.value
        self.barcode.value = other.barcode.value
        self.private.value = other.private.value
        self.result_text.value, self.result_text.color = other.result_text.value, other.result_text.color
        self.result_text.size, self.result_text.text_align = other.result_text.size, other.result_text.text_align
        for old_row in other.ingredient_manager.ingredients:
            self.ingredient_manager.add_ingredient_row(self.page)
            new_row = self.ingredient_manager.ingredients[-1]
            for read in (IngredientDataBuilder.get_name_input, IngredientDataBuilder.get_percent_input):
                read(new_row).value = read(old_row).value  # type: ignore[union-attr]
        self.nutrition_label.copy_from(other.nutrition_label)
        self.product_id = other.product_id
        self.ingredient_ids = other.ingredient_ids
        self.recipe_ids = other.recipe_ids
        self.result_dict = other.result_dict
        self.is_submitted = other.is_submitted
        self._set_feedback(other.feedback.value or "", other.feedback.color)  # type: ignore[arg-type]
        self.update_save_button_state(enabled=self.is_submitted)

    def _clear_feedback(self) -> None:
        # The last message ("Recipe saved", an input error) is about the old input.
        if not self.is_busy:
            self.feedback.value = ""

    def on_product_name_change(self, e=None):
        self._clear_feedback()
        self.disable_save_button()

    def on_user_input_change(self, e=None):
        # Any edit invalidates the generated recipe: Submit again before saving.
        self._clear_feedback()
        self.disable_save_button()

    def disable_save_button(self):
        self.is_submitted = False
        self.update_save_button_state(enabled=False)
        self.page.update()

    def update_save_button_state(self, enabled: bool):
        self.save_button.disabled = not enabled
        self.save_button.bgcolor = Styles.BUTTON_FILL_COLOR if enabled else Styles.BUTTON_FILL_DISABLED_COLOR
        self.save_button.color = ft.Colors.WHITE if enabled else ft.Colors.GREY_600
        self.save_button.tooltip = "Save this recipe" if enabled else "Press Submit Product first, then save"

    def build_name_input(self):
        """
        Creates the product name input section with a Find button.

        Returns:
            ft.Container: A container with label, input field, and find button.
        """
        compact = Styles.is_compact(self.page)
        if compact:
            # Phones: the field takes the full width, Search / Save wrap below it.
            self.product_name.width = Styles.fit_width(self.page, 420, margin=48)
            self.barcode.width = self.product_name.width
        return ft.Container(
            content=ft.Column(
                [
                    ft.Container(
                        Styles.build_subtitle("Enter product name"),
                        alignment=ft.alignment.center,
                    ),
                    ft.Container(
                        content=ft.Row(
                            [
                                self.product_name,
                                self.search_button,
                                self.save_button,
                            ],
                            alignment=ft.MainAxisAlignment.CENTER,
                            spacing=10,
                            run_spacing=10,
                            scroll=None if compact else ft.ScrollMode.AUTO,
                            wrap=compact,
                        ),
                        alignment=ft.alignment.center,
                    ),
                    ft.Row([self.private], alignment=ft.MainAxisAlignment.CENTER),
                    ft.Row(
                        [self.barcode, self.barcode_button],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=10,
                        run_spacing=10,
                        wrap=True,
                    ),
                    ft.Container(
                        content=self.result_text,
                        alignment=ft.alignment.center,
                        padding=5,
                    )
                ],
                spacing=5,
            ),
            padding=10,
        )

    def build_instruction_text(self) -> ft.Container:
        """
        Creates a short note explaining how to fill the ingredient form.

        Returns:
            ft.Container: Instructional text in a styled container.
        """
        return ft.Container(
        content=ft.Column(
            [
                Styles.build_explanation_subtitle("How to fill the ingredient form"),
                ft.Divider(height=6, color="transparent"),
                Styles.build_explanation(
                    "List the ingredients from most to least used. Only include a percentage if known; otherwise, leave it blank or use 0%."
                ),
                Styles.build_explanation(
                    "If there is only one ingredient, it may be 100%. If there are multiple ingredients, each filled value must stay at or below 99.99%."
                ),
                ft.Divider(height=6, color="transparent"),
                Styles.build_explanation(
                    "The total of all ingredients must add up to 100%. Empty ingredient rows must be lower or equal to the value above, and higher or equal to the value below."
                ),
                Styles.build_explanation(
                    "Make sure enough percentage space is left for undefined ingredients so that the final sum is exactly 100%."
                ),
                ft.Divider(height=12, color="transparent"),
                Styles.build_explanation_subtitle("Explanation of errors"),
                ft.Divider(height=6, color="transparent"),
                Styles.build_explanation_subtitle("Error 101:"),
                Styles.build_explanation(
                    "There is not enough space left for the empty fields based on the values that follow them. Please lower the values that come after empty fields."
                ),
                ft.Divider(height=4, color="transparent"),
                Styles.build_explanation_subtitle("Error 102:"),
                Styles.build_explanation(
                    "The total is already 100%, but there are still empty ingredient values. Please reduce one or more percentages."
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
    
    def toggle_instruction(self, e: ft.ControlEvent):
        """
        Toggles the visibility of the instruction text.
        Args:
            e (ft.ControlEvent): The event triggered by the button click.
        """
        container = self.instruction_container
        container.visible = not container.visible
        e.control.text = "Hide Instructions" if container.visible else "Show Instructions"
        self.page.update()


    def build_table_header(self):
        """
        Builds the header row for the ingredient table.

        Returns:
            ft.Container: A styled header row with column titles.
        """
        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        ft.Text("Ingredient", weight=ft.FontWeight.BOLD, size=18, color=Styles.TABLE_HEADER_FONT_COLOR),
                        width=210,
                        alignment=ft.alignment.center,
                        padding=5,
                    ),
                    ft.Container(
                        content=ft.Text("Percentage", weight=ft.FontWeight.BOLD, size=18, color=Styles.TABLE_HEADER_FONT_COLOR),
                        width=228,
                        alignment=ft.alignment.center,
                        padding=5,
                    ),
                    ft.Container(width=Styles.TOUCH_TARGET),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=20,
            ),
            width=Styles.fit_width(self.page, 600),
            bgcolor=Styles.TABLE_HEADER_COLOR,
            padding=10,
            border_radius=Styles.BORDER_RADIUS,
            margin=5,
            # On phones each row shows its own "Ingredient" / "Percentage" labels.
            visible=not Styles.is_compact(self.page),
        )

    def build_table_buttons(self):
        """
        Builds the buttons below the table (Add Ingredient, Submit Product).

        Returns:
            ft.Container: A row with the two main action buttons.
        """
        return ft.Container(
            content=ft.Row(
                [
                    Styles.build_button(
                        "Add Ingredient",
                        icon=ft.Icons.ADD,
                        on_click=lambda e: self.on_add_click(),
                    ),

                    Styles.build_button(
                        "Submit Product",
                        icon=ft.Icons.ANALYTICS,
                        on_click=lambda e: self.on_submit_click(),
                    ),
                    Styles.build_button(
                        "Clear All",
                        icon=ft.Icons.CLEAR,
                        on_click=lambda e: (self.on_clearall_click(), self.on_add_click()),
                    ),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=10 if Styles.is_compact(self.page) else 20,
                run_spacing=10,
                wrap=Styles.is_compact(self.page),
                scroll=None if Styles.is_compact(self.page) else ft.ScrollMode.AUTO,
            ),
            padding=10,
        )

    def build_table_ui(self):
        """
        Builds the full product table interface with title, inputs, and buttons.

        Returns:
            ft.Container: The complete UI layout ready to be added to the page.
        """

        input_section = ft.Container(
            content=ft.Column(
                [
                    Styles.build_title("Analyze a product", self.page),
                    self.build_name_input(),
                    Styles.build_button("Show Instructions", on_click=self.toggle_instruction, icon=ft.Icons.INFO),
                    self.instruction_container,
                    ft.Row(
                        [
                            ft.Container(
                                content=ft.Column([
                                    self.build_table_header(),
                                    self.ingredient_rows,
                                ]),
                                width=Styles.fit_width(self.page, 600),
                            )
                        ],
                        alignment=ft.MainAxisAlignment.CENTER if Styles.is_compact(self.page)
                        else ft.MainAxisAlignment.START,
                        scroll=None if Styles.is_compact(self.page) else ft.ScrollMode.AUTO,
                    ),
                    self.nutrition_label.button,
                    self.nutrition_label.box,
                    self.feedback,
                    self.build_table_buttons(),
                    ft.Container(
                        content=self.loading_indicator,
                        alignment=ft.alignment.center,
                        padding=10,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10,
            ),
        )
        self.results_section = ft.Container(
            content=RecipeResultUI.build_placeholder(self.page),
            padding=ft.padding.only(top=0, left=20, right=20, bottom=20),
        )

        return ft.Container(
            content=ft.ResponsiveRow(
                [
                    ft.Container(
                        content=input_section,
                        col={"sm": 12, "md": 12, "lg": 12, "xl":6},
                    ),
                    ft.Container(
                        content=self.results_section,
                        key=RecipeResultUI.SCROLL_KEY,
                        col={"sm": 12, "md": 12, "lg": 12, "xl":6},
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            expand=True,
            alignment=ft.alignment.top_left,
            padding=20,
            bgcolor=Styles.BACKGROUND_COLOR,
        )
