import flet as ft

from backend.data_base_manager import session
from backend.data_base_manager.product_manager import ProductManager
from backend.data_base_manager.recipe_manager import RecipeManager
from backend.translation import Translation
from frontend.src.add_product_table.logic.data_filler import DataFiller
from frontend.src.styles import Styles


class ProductActionHandler:
    """
    Database actions of the recipe generator page: search, autofill and save.
    Every method reports its outcome in the page's feedback text.
    """

    @staticmethod
    def _set_feedback(feedback_text: ft.Text, message: str, color: str) -> None:
        feedback_text.value = message
        feedback_text.color = color
        feedback_text.size = Styles.FEEDBACK_FONT_SIZE
        feedback_text.text_align = ft.TextAlign.CENTER

    @staticmethod
    def handle_product_search(product_name_field: ft.TextField, feedback_text: ft.Text, page: ft.Page):
        """
        Looks the entered product up and reports whether it exists.
        """
        found = ProductActionHandler.check_if_product_exists(product_name_field, feedback_text, page)
        if found:
            ProductActionHandler._set_feedback(feedback_text, "Product found.", Styles.GREEN_COLOR)
            page.update()

    @staticmethod
    def check_if_product_exists(product_name_field: ft.TextField, feedback_text: ft.Text, page: ft.Page):
        """
        Returns True if a product with the entered name exists, False if not,
        and None when no name was entered or the database could not be reached
        (the reason is written to ``feedback_text``).
        """
        product_name = (product_name_field.value or "").strip()
        if not product_name:
            ProductActionHandler._set_feedback(
                feedback_text, "Please enter a product name to search.", Styles.RED_COLOR
            )
            page.update()
            return None

        try:
            response = ProductManager.find_product(product_name)
        except Exception as ex:
            ProductActionHandler._set_feedback(
                feedback_text, ProductActionHandler.get_user_friendly_error_message(ex), Styles.RED_COLOR
            )
            page.update()
            return None

        if response.status_code == 200:
            feedback_text.value = ""
            page.update()
            return True

        if response.status_code == 404:
            ProductActionHandler._set_feedback(
                feedback_text,
                "Product not found. Enter its ingredients and press Submit Product to analyze it.",
                Styles.RED_COLOR,
            )
        else:
            ProductActionHandler._set_feedback(
                feedback_text, f"Search failed (HTTP {response.status_code}). Please try again.", Styles.RED_COLOR
            )
        page.update()
        return False

    @staticmethod
    def handle_search_and_fill(
        product_name_field: ft.TextField,
        feedback_text: ft.Text,
        page: ft.Page,
        ingredient_manager,
        store_values_callback,
    ) -> bool:
        """
        Loads a stored product and fills the ingredient table with its
        ingredients (in label order). Percentages are left empty for the user.

        Returns:
            bool: True if the table was filled.
        """
        try:
            response = ProductManager.find_product(product_name_field.value or "")
            if response.status_code != 200:
                ProductActionHandler._set_feedback(feedback_text, "Product not found.", Styles.RED_COLOR)
                page.update()
                return False

            id_product = response.json()["data"]["id"]
            recipe_json = RecipeManager.find_product_ingredient_list(id_product).json()
            recipe_dict, ingredient_ids = Translation.product_table_filter(recipe_json)

            if not recipe_dict:
                ProductActionHandler._set_feedback(
                    feedback_text, "This product has no saved ingredients yet.", Styles.TEXT_COLOR
                )
                page.update()
                return False

            store_values_callback(id_product, ingredient_ids, [], None)
            DataFiller.fill_rows_from_data(recipe_dict, ingredient_manager)
            ProductActionHandler._set_feedback(
                feedback_text,
                f"Loaded {len(recipe_dict)} ingredient(s). Add the known percentages and press Submit Product.",
                Styles.GREEN_COLOR,
            )
            page.update()
            return True
        except Exception as ex:
            ProductActionHandler._set_feedback(
                feedback_text, ProductActionHandler.get_user_friendly_error_message(ex), Styles.RED_COLOR
            )
            page.update()
            return False

    @staticmethod
    def handle_barcode(barcode_field: ft.TextField, product_name_field: ft.TextField, ingredient_manager,
                       nutrition_label, feedback_text: ft.Text) -> bool:
        """
        Fills the page with the product that has this barcode at Open Food Facts: name,
        ingredients, printed percentages and nutrition label.

        Returns:
            bool: True if the table was filled.
        """
        from backend.data_base_manager import open_food_facts

        def explain(message: str) -> bool:
            ProductActionHandler._set_feedback(feedback_text, message, Styles.RED_COLOR)
            return False

        barcode = open_food_facts.clean_barcode(barcode_field.value)
        if barcode is None:
            return explain("Please enter the 8 to 14 digits below the barcode.")
        try:
            product = open_food_facts.find(barcode)
        except Exception:
            return explain("Open Food Facts cannot be reached right now. Please try again in a moment.")
        if product is None:
            return explain("Open Food Facts does not know this barcode. Please enter the ingredients yourself.")
        if not product.ingredients:
            return explain("Open Food Facts has no ingredients for this product. Please enter them yourself.")

        if product.name:
            product_name_field.value = product.name
        DataFiller.fill_rows_from_data(dict(product.ingredients), ingredient_manager, with_percentages=True)
        nutrition_label.fill(product.nutrition)
        ProductActionHandler._set_feedback(
            feedback_text,
            f"Loaded {len(product.ingredients)} ingredient(s) from Open Food Facts. Volunteers wrote them: "
            "please compare them with the package, then press Submit Product.",
            Styles.GREEN_COLOR,
        )
        return True

    @staticmethod
    def handle_save_new_recipe(
        product_name_field, result_dict, store_values_callback, private: bool = False
    ) -> tuple[bool, str]:
        """
        Saves the generated recipe: product, ingredients, their associations and
        a new evaluation with the estimated percentages.

        Returns:
            (success, message) — the message is meant for the user.
        """
        product_name = (product_name_field.value or "").strip()
        if not product_name:
            return False, "Please enter a product name before saving."
        if not result_dict:
            return False, "Generate a recipe with Submit Product before saving."

        try:
            response = RecipeManager.save(product_name, result_dict, private)
            if response.status_code != 201:
                if response.status_code == 429:
                    return False, "Too many requests right now. Please wait a minute and save again."
                return False, f"The recipe could not be saved (HTTP {response.status_code}). Please try again."
            saved = response.json()["data"]
            store_values_callback(
                product_id=saved["productId"],
                ingredient_ids=saved["ingredientIds"],
                recipe_ids=saved["recipeIds"],
                result_dict=result_dict,
            )
            if saved.get("private"):
                return True, f"Recipe for “{product_name}” saved. Only you can see it in Recipes."
            return True, f"Recipe for “{product_name}” saved. You can find it in Recipes."
        except Exception as ex:
            return False, ProductActionHandler.get_user_friendly_error_message(ex)

    @staticmethod
    def get_user_friendly_error_message(ex: Exception) -> str:
        """
        Turns a technical exception into a message the user understands.
        """
        if isinstance(ex, session.LoginRequired):
            return "Log in (top menu) to save recipes. Your recipe stays here."
        if isinstance(ex, session.NotOwner):
            return "This product belongs to another account. Save it under a different name or as a private recipe."
        error_message = str(ex).lower()
        if "429" in error_message:
            return "Too many requests right now. Please wait a minute and try again."
        if any(
            word in error_message
            for word in ("connection", "timeout", "timed out", "temporarily unavailable", "network", "failed to fetch")
        ):
            return (
                "The database service is offline or still starting up.\n"
                "Please try again in a moment."
            )
        return "Something went wrong while contacting the database. Please try again."
