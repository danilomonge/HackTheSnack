import flet as ft
import random
from backend.data_base_manager import session
from backend.data_base_manager.product_details_manager import ProductDetailsManager
from backend.translation import Translation
from frontend.src.styles import Styles
from frontend.src.views.recipe_details_ui import RecipeDetailsUI
from frontend.src.views.recipe_nutrition_ui import SORT_ORDERS, RecipeNutritionUI, amount, sort_titles


DEFAULT_TOTAL = 100.0
MAX_TOTAL = 100_000.0


def parse_total(text: str) -> float | None:
    """The total amount in grams, or None if the text is no amount from 1 g to 100 kg."""
    try:
        total = float((text or "").strip().replace(",", "."))
    except ValueError:
        return None
    return total if 1 <= total <= MAX_TOTAL else None


def scaled_amount(percent: float, total: float) -> str:
    """Grams of an ingredient in ``total`` grams of the product, e.g. ``182.5g``."""
    grams = percent * total / 100
    return f"{round(grams, 1 if total > DEFAULT_TOTAL else 2)}g"


class RecipesView:
    def __init__(self, page: ft.Page):
        self.page = page
        self.recipe_titles = {}
        self.recipe_images = ["recipe_img.webp"]
        self.recipe_overlay = None
        self.recipe_total = DEFAULT_TOTAL
        self.photos: dict[int, tuple[int, str | None]] = {}  # version and key, see ProductDetailsManager
        self.nutrition: dict[int, dict] = {}
        self.sort_order = next(iter(SORT_ORDERS))
        self.search_text = ""
        self.filtered_titles = []

        self.recipes_row = ft.Row(
            controls=[],
            wrap=True, 
            spacing=20,
            alignment=ft.MainAxisAlignment.START, 
        )
        
        self.recipes_container = ft.Column(
            controls=[
                ft.Container(
                    content=self.recipes_row,
                    alignment=ft.alignment.center  
                )
            ],
            expand=True,
            scroll=ft.ScrollMode.ALWAYS,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def load_recipes(self):
        """Loads the saved products from the database and shows them as cards."""
        try:
            self.recipe_titles = Translation.collect_product_dict(raise_errors=True)
        except Exception:
            self.recipes_row.controls = [
                ft.Column(
                    [
                        ft.Text(
                            "The database service is offline or still starting up.",
                            size=16,
                            color=Styles.RED_COLOR,
                            weight=ft.FontWeight.BOLD,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        Styles.retry_button(self.retry),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                )
            ]
            self.page.update()
            return
        # The names are enough to start; photos and calories follow.
        self.filter_recipes(self.search_text)
        self.photos = ProductDetailsManager.photos()
        self.nutrition = ProductDetailsManager.nutrition()
        self.filter_recipes(self.search_text)

    def retry(self, e=None) -> None:
        self.recipes_row.controls = [self.loading_row()]
        self.page.update()
        self.load_recipes()

    @staticmethod
    def loading_row() -> ft.Row:
        return ft.Row(
            [
                ft.ProgressRing(width=16, height=16, stroke_width=2, color=Styles.TEXT_COLOR),
                ft.Text("Loading recipes...", color=Styles.TEXT_COLOR, italic=True),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
        )

    def sort_recipes(self, order: str) -> None:
        self.sort_order = order
        self.filter_recipes(self.search_text)

    def card_image(self, title: str) -> ft.Image:
        """The photo of a recipe, or the general picture."""
        recipe_id = self.recipe_titles.get(title)
        placeholder = random.choice(self.recipe_images)
        if recipe_id not in self.photos:
            return ft.Image(src=placeholder, fit=ft.ImageFit.COVER)
        return ft.Image(
            src=ProductDetailsManager.photo_url(recipe_id, *self.photos[recipe_id]),
            width=230,
            height=130,
            fit=ft.ImageFit.COVER,
            border_radius=Styles.BORDER_RADIUS,
            error_content=ft.Image(src=placeholder, fit=ft.ImageFit.COVER),
        )

    def card_calories(self, title: str) -> list[ft.Control]:
        facts = self.nutrition.get(self.recipe_titles.get(title), {})
        if facts.get("kcal") is None:
            return []
        return [ft.Text(f"{amount(facts, 'kcal')} per 100 g", size=13, color=Styles.TEXT_COLOR)]

    def on_photo_change(self, recipe_id: int, version: int | None, key: str | None = None) -> None:
        """The card in the list follows the photo that was changed in the dialog."""
        if version is None:
            self.photos.pop(recipe_id, None)
        else:
            self.photos[recipe_id] = (version, key)
        self.update_recipe_containers()

    def on_privacy_change(self, recipe_id: int) -> None:
        """Names of private recipes are marked, in the list and in the open dialog."""
        self.load_recipes()
        self.open_recipe_overlay(recipe_id)

    def filter_recipes(self, query):
        """
        Filter recipes based on the search query.
        Args:
            query (str): The search query string.
        """
        self.search_text = query
        query_lower = query.lower()
        titles = [title for title in self.recipe_titles if query_lower in title.lower()]
        self.filtered_titles = sort_titles(titles, self.recipe_titles, self.nutrition, self.sort_order)
        self.update_recipe_containers()

    def get_recipe_title_by_id(self, recipe_id):
        """
        Get the recipe title by its ID.
        """
        for title, id_val in self.recipe_titles.items():
            if id_val == recipe_id:
                return title
        return f"Recipe #{recipe_id}"

    def close_overlay(self, e=None):
        """
        Close the recipe overlay if it is open.
        Args:
            e: Optional event parameter.
        """
        if self.recipe_overlay:
            try:
                self.recipe_overlay.open = False
                self.page.update()
            except Exception as ex:
                print(f"Error while closing: {ex}")

    def update_recipe_containers(self):
        """Update the recipe containers based on the filtered titles"""
        if not self.filtered_titles:
            self.recipes_row.controls.clear()
            self.recipes_row.controls.append(
                ft.Text(
                    "No recipes found.",
                    size=16,
                    color=Styles.TEXT_COLOR,
                    weight=ft.FontWeight.BOLD
                )
            )
            self.page.update()
            return
        self.recipes_row.controls.clear()
        
        for title in self.filtered_titles:
            # An ink Container can be reached and opened with the keyboard.
            container = ft.Container(
                content=ft.Column(
                    controls=[
                        self.card_image(title),
                        ft.Text(
                            title, 
                            size=18, 
                            weight=ft.FontWeight.BOLD, 
                            color=Styles.TEXT_COLOR,
                            text_align=ft.TextAlign.CENTER,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        *self.card_calories(title),
                    ],
                    spacing=4,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=Styles.RECIPE_CONTAINER_COLOR,
                border_radius=Styles.BORDER_RADIUS,
                padding=10,
                width=250,
                height=225,  # with room for the calories, so that the cards do not jump
                margin=5,
                ink=True,
                on_click=self.create_recipe_handler(title),
            )
            self.recipes_row.controls.append(container)
        self.page.update()
    

    def create_ingredients_list(self, recipe_data, total=DEFAULT_TOTAL):
        """
        Creates a list of ingredient controls for the recipe overlay.
        Args:
            recipe_data (dict): The recipe data containing ingredient statistics.
            total (float): Grams of the whole recipe; the data is in grams per 100 g.
        Returns:
            list[ft.Container]: A list of Flet Container controls for each ingredient.
        """
        if not recipe_data:
            return [
                ft.Container(
                    content=ft.Text(
                        "This recipe doesn't have any ingredients.",
                        size=16,
                        color=Styles.TEXT_COLOR,
                        weight=ft.FontWeight.BOLD
                    ),
                    padding=20,
                    bgcolor=Styles.RECIPE_CONTAINER_COLOR,
                    border_radius=Styles.BORDER_RADIUS,
                    alignment=ft.alignment.center
                )
            ]

        ingredients_controls = []
        for ingredient, data in recipe_data.items():
            mean_amount = data["mean"]
            variation = data.get("variation", 0)

            amount_text = scaled_amount(mean_amount, total)
            if variation > 0:
                amount_text += f" (±{scaled_amount(variation, total)})"

            ingredients_controls.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Text(
                                ingredient,
                                size=16,
                                color=Styles.TEXT_COLOR,
                                weight=ft.FontWeight.BOLD
                            ),
                            ft.Text(
                                amount_text,
                                size=16,
                                color=Styles.TEXT_COLOR
                            )
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                    ),
                    padding=ft.padding.symmetric(vertical=5, horizontal=10),
                    bgcolor=Styles.RECIPE_CONTAINER_COLOR,
                    margin=ft.margin.only(bottom=5),
                    border_radius=Styles.BORDER_RADIUS
                )
            )
        return ingredients_controls


    def create_version_selector(self, recipe_id, sorted_versions, selected_version):
        """        
        Creates a version selector for the recipe overlay.
        Args:
            recipe_id (str): The ID of the recipe.
            sorted_versions (list): A list of version dates.
            selected_version (str): The currently selected version date.
        """
        if len(sorted_versions) <= 1:
            return None

        version_buttons = []

        for version_date in sorted_versions:
            is_selected = version_date == selected_version

            def make_click_handler(version=version_date):
                def handler(e):
                    self.open_recipe_overlay(recipe_id, version)
                return handler

            version_buttons.append(
                ft.Container(
                    content=ft.Text(
                        version_date,
                        size=12,
                        color=Styles.TEXT_COLOR if not is_selected else Styles.BOX_COLOR,
                        weight=ft.FontWeight.BOLD if is_selected else ft.FontWeight.NORMAL
                    ),
                    bgcolor=Styles.RECIPE_CONTAINER_COLOR if not is_selected else Styles.TEXT_COLOR,
                    border_radius=Styles.BORDER_RADIUS,
                    padding=ft.padding.symmetric(vertical=5, horizontal=10),
                    margin=ft.margin.only(bottom=5),
                    on_click=make_click_handler()
                )
            )

        if Styles.is_compact(self.page):
            versions = ft.Row(controls=version_buttons, wrap=True, spacing=6, run_spacing=0)
        else:
            versions = ft.Column(controls=version_buttons, spacing=2, scroll=ft.ScrollMode.AUTO)
        return ft.Column(
            controls=[
                ft.Text("Versions:", size=16, weight=ft.FontWeight.BOLD, color=Styles.TEXT_COLOR),
                versions,
            ],
            spacing=10
        )

    def build_total_field(self, recipe_data, ingredients_column):
        """
        The field for the total amount; the ingredient list follows what is typed.
        """
        def on_change(e):
            total = parse_total(field.value)
            field.error_text = None if total else "1 to 100000 g"
            if total:
                self.recipe_total = total
                ingredients_column.controls = self.create_ingredients_list(recipe_data, total)
            self.page.update()

        field = ft.TextField(
            label="Total amount",
            value=f"{self.recipe_total:g}",
            suffix_text="g",
            width=160,
            dense=True,
            keyboard_type=ft.KeyboardType.NUMBER,
            on_change=on_change,
            **Styles.input_style(),
        )
        return field

    def build_overlay_content(self, recipe_title, ingredients_controls, version_selector, recipe_data=None, details=None,
                              nutrition=None):
        """
        Builds the content for the recipe overlay.
        Args:
            recipe_title (str): The title of the recipe.
            ingredients_controls (list): List of ingredient controls.
            version_selector (ft.Column): The version selector control. 
            recipe_data (dict): The shown recipe, to recalculate it for another total amount.
            details (RecipeDetailsUI): Photo and description of the recipe.
            nutrition (RecipeNutritionUI): Stored nutrition facts of the recipe.
        Returns:
            ft.Container: The complete overlay content as a Flet Container.
        """

        # Phones: everything stacked in one column that fits the screen.
        compact = Styles.is_compact(self.page)
        ingredients_column = ft.Column(controls=ingredients_controls, spacing=2)
        main_content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                *([details.column] if details else []),
                                ft.Text("Ingredients:", size=20, weight=ft.FontWeight.BOLD, color=Styles.TEXT_COLOR),
                                *([self.build_total_field(recipe_data, ingredients_column)] if recipe_data else []),
                                ingredients_column,
                                *([nutrition.column] if nutrition else []),
                            ],
                            spacing=10 if compact else 15,
                        ),
                        padding=ft.padding.only(right=14),  # room for the scroll bar
                    )
                ],
                scroll=ft.ScrollMode.ALWAYS,
            ),
            padding=ft.padding.only(top=10) if compact else 20,
            expand=True
        )

        if version_selector and compact:
            recipe_content = ft.Column(
                controls=[version_selector, ft.Divider(height=1, color=Styles.TEXT_COLOR), main_content],
                spacing=10,
                expand=True,
            )
        elif version_selector:
            recipe_content = ft.Row(
                controls=[
                    version_selector,
                    ft.Container(width=1, bgcolor=Styles.TEXT_COLOR, height=500),
                    main_content
                ],
                spacing=10,
                expand=True,
                vertical_alignment=ft.CrossAxisAlignment.START
            )
        else:
            recipe_content = main_content

        recipe_content.expand = True
        return ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Text(recipe_title, size=20 if compact else 24, weight=ft.FontWeight.BOLD,
                                    color=Styles.TEXT_COLOR, expand=compact),
                            Styles.icon_button(
                                icon=ft.Icons.CLOSE,
                                on_click=self.close_overlay,
                                color=Styles.TEXT_COLOR,
                                tooltip="Close",
                            )
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                    ),
                    recipe_content
                ],
                spacing=20
            ),
            bgcolor=Styles.BOX_COLOR,
            border_radius=25,
            padding=16 if compact else 30,
            width=Styles.fit_width(self.page, 750, margin=24),
            height=600
        )

    def open_recipe_overlay(self, recipe_id, selected_version=None):
        """
        Opens the recipe overlay for a given recipe ID and version.
        Args:
            recipe_id (int): The ID of the recipe to open.
            selected_version (str, optional): The version date to select. Defaults to None.
        """
        recipe_title = self.get_recipe_title_by_id(recipe_id)
        # Show the dialog at once; the data may take a while on a cold start.
        self._show_overlay(
            ft.Container(
                content=ft.Row(
                    [
                        ft.ProgressRing(width=16, height=16, stroke_width=2, color=Styles.TEXT_COLOR),
                        ft.Text(f"Loading {recipe_title}...", color=Styles.TEXT_COLOR),
                    ],
                    tight=True,
                ),
                padding=30,
            )
        )
        try:
            versions_data = Translation.get_all_evaluations(recipe_id, raise_errors=True) or {}
        except Exception:
            error = ft.Container(
                content=ft.Text(
                    "The recipe could not be loaded. Please try again in a moment.",
                    color=Styles.RED_COLOR,
                    weight=ft.FontWeight.BOLD,
                ),
                padding=20,
            )
            self._show_overlay(self.build_overlay_content(recipe_title, [error], None))
            return

        sorted_versions = sorted(versions_data.keys(), reverse=True)
        if not sorted_versions:
            recipe_data = Translation.get_last_evaluation(recipe_id)
            version_selector = None
        else:
            if not selected_version or selected_version not in versions_data:
                selected_version = sorted_versions[0]
            recipe_data = versions_data[selected_version]
            version_selector = self.create_version_selector(recipe_id, sorted_versions, selected_version)

        ingredients_controls = self.create_ingredients_list(recipe_data, self.recipe_total)
        details = RecipeDetailsUI(self.page, recipe_id, recipe_title, self.on_photo_change, self.on_privacy_change)
        details.load()
        nutrition = None
        # The stored values belong to the newest version.
        if recipe_id in self.nutrition and (not sorted_versions or selected_version == sorted_versions[0]):
            nutrition = RecipeNutritionUI(self.page, recipe_id, self.recipe_titles, self.nutrition)
        self._show_overlay(
            self.build_overlay_content(
                recipe_title, ingredients_controls, version_selector, recipe_data, details, nutrition
            )
        )

    def _show_overlay(self, content):
        """Shows ``content`` in the recipe dialog (one dialog, reused for every recipe)."""
        if self.recipe_overlay is None:
            # Only the inside of this container is exchanged: if the content of the dialog itself
            # changes while it opens (very fast answers), Flet shows an empty dialog.
            self.recipe_overlay = ft.AlertDialog(
                modal=True, bgcolor=Styles.BOX_COLOR, content_padding=0, content=ft.Container()
            )
            self.page.overlay.append(self.recipe_overlay)
        self.recipe_overlay.content.content = content
        if not self.recipe_overlay.open:
            # Escape or a click beside the dialog closes it, except where a description may be half written.
            self.recipe_overlay.modal = bool(session.username())
        # Default insets (40 px per side) would leave too little room on phones.
        self.recipe_overlay.inset_padding = (
            ft.padding.symmetric(horizontal=12, vertical=24) if Styles.is_compact(self.page) else None
        )
        self.recipe_overlay.open = True
        self.page.update()

    def create_recipe_handler(self, title):
        """ 
        Creates a handler for recipe click events.
        Args:   
            title (str): The title of the recipe.
        Returns:
            function: The event handler function.
        """
        def handler(e):
            recipe_id = self.recipe_titles.get(title)
            if recipe_id:
                self.open_recipe_overlay(recipe_id)
            else:
                print(f"No id found for recipe '{title}'")
        return handler

    def build(self):
        """
        Builds the main content for the RecipesView (no HTTP — data loads in background).
        Returns:
            ft.Container: The main container for the RecipesView.
        """
        self.recipes_row.controls.append(self.loading_row())

        search_field = ft.TextField(
            label="Search recipes",
            value=self.search_text,
            on_change=lambda e: self.filter_recipes(e.control.value),
            width=300,
            bgcolor=Styles.INPUT_FILL_COLOR,
            border_radius=Styles.BORDER_RADIUS,
            color=Styles.TEXT_COLOR,
            border_color=Styles.INPUT_BORDER_COLOR,
            label_style=ft.TextStyle(color=Styles.TEXT_COLOR),
            cursor_color=Styles.TEXT_COLOR
        )

        sort_field = ft.Dropdown(
            label="Sort by",
            value=self.sort_order,
            options=[ft.dropdown.Option(order) for order in SORT_ORDERS],
            width=300,
            border_color=Styles.INPUT_BORDER_COLOR,
            border_radius=Styles.BORDER_RADIUS,
            label_style=ft.TextStyle(color=Styles.TEXT_COLOR),
            text_style=ft.TextStyle(color=Styles.TEXT_COLOR),
            on_change=lambda e: self.sort_recipes(e.control.value),
        )

        column_content = ft.Column(
            controls=[
                Styles.build_title("All Recipes", self.page),
                ft.Row(
                    [search_field, sort_field],
                    alignment=ft.MainAxisAlignment.CENTER,
                    wrap=True,
                    run_spacing=10,
                ),
                ft.Container(
                    content=Styles.build_explanation(
                        "Here you can find every public recipe and, when you are logged in, your private ones.\n"
                        "Click on a recipe to view its details and ingredients."
                    ),
                    padding=10,
                    bgcolor=Styles.BOX_COLOR,
                    border_radius=Styles.BORDER_RADIUS,
                    alignment=ft.alignment.center,
                    width=Styles.fit_width(self.page, 650),
                ),
                self.recipes_container
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            expand=True
        )

        return ft.Container(
            content=column_content,
            bgcolor=Styles.BACKGROUND_COLOR,
            expand=True,
        )
