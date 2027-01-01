import sys
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, BASE_DIR)

from frontend.src.add_product_table.logic.input_validator import InputValidator
from frontend.src.add_product_table.logic.data_builder import IngredientDataBuilder
from frontend.src.create_result_table.result_table_ui import RecipeResultUI
from frontend.src import handle_nutritional_info as nutrition
from frontend.src.styles import Styles


def _labels(keys) -> str:
    names = {key: label.lower() for key, _, label, *_ in nutrition.NUTRIENTS} | {"sodium": "salt"}
    return ", ".join(names[key] for key in keys)


class ProductSubmitHandler:
    """
    Handles the submit action for the product ingredient table.

    Responsibilities:
    - Validates user input (product name and ingredients)
    - Builds a dictionary from the ingredient rows using IngredientDataBuilder
    - Provides visual feedback through the Flet UI
    - Triggers recipe generation and display
    """

    @staticmethod
    def handle_submit(
        product_name_field,
        ingredient_rows,
        feedback_text,
        page,
        store_values_callback,
        loading_indicator,
        printed_nutrition: dict[str, float] | None = None,
    ) -> tuple[str, dict[str, float | None]] | None:
        """
        Validates the input and returns the product data if valid.

        Args:
            product_name_field (ft.TextField): Field with the product name.
            ingredient_rows (list[ft.Container]): UI rows with ingredients.
            feedback_text (ft.Text): UI text for validation messages.
            page (ft.Page): The current Flet page instance.
            printed_nutrition (dict): Nutrition values of the package (``NutritionLabelUI.read``).

        Returns:
            tuple | None: (product name, ingredient dict) if valid, else None
        """
        # Validate all fields using InputValidator
        if not InputValidator.validate_all_inputs(
            product_name_field,
            ingredient_rows,
            feedback_text,
            page,
        ):
            return None

        # Build the ingredient dictionary from the validated rows
        ingredient_dict = IngredientDataBuilder.build_data_from_rows(ingredient_rows)
        targets, note = None, ""
        if printed_nutrition:
            targets, note = ProductSubmitHandler._targets(printed_nutrition, list(ingredient_dict), feedback_text, page)
        try:
            from backend.recipe_generator import RecipeGenerator

            # Generate the recipe using the RecipeGenerator from the backend
            result_dict = RecipeGenerator.generate_recipe(ingredient_dict, targets)
        except Exception as ex:
            feedback_text.value = (
                "Recipe generation is temporarily unavailable. "
                f"Details: {str(ex)}"
            )
            feedback_text.color = Styles.RED_COLOR
            feedback_text.size = Styles.FEEDBACK_FONT_SIZE
            page.update()
            RecipeResultUI.display_recipe_result(page, None)
            return None

        # Set feedback message depending on result
        if result_dict:
            feedback_text.value = "Product is valid. Recipe generated!"
            if targets:
                misfits = targets.misfits([data["mean"] / 100 for data in result_dict.values()])
                if misfits:
                    note += (
                        f"\nThese ingredients cannot add up to the printed {_labels(misfits)}. "
                        "Please check the values."
                    )
            feedback_text.value += note
            feedback_text.color = Styles.GREEN_COLOR
        else:
            feedback_text.value = "Unable to generate recipe with this input. Please try different values."
            feedback_text.color = Styles.RED_COLOR

        feedback_text.size = Styles.FEEDBACK_FONT_SIZE
        page.update()
        
        # Load results in frontend
        store_values_callback(None, None, None, result_dict = result_dict)

        # Display the recipe result
        RecipeResultUI.display_recipe_result(page, result_dict, scroll=bool(result_dict))

        return result_dict  # type: ignore

    @staticmethod
    def _targets(printed: dict[str, float], names: list[str], feedback_text, page):
        """
        Looks up the ingredients and turns the printed values into targets.

        Returns:
            (targets or None, text for the user about what could not be used)
        """
        from backend import nutrition_targets

        facts = []
        for number, name in enumerate(names, start=1):
            feedback_text.value = f"Looking up ingredient {number} of {len(names)}…"
            feedback_text.color = Styles.TEXT_COLOR
            feedback_text.size = Styles.FEEDBACK_FONT_SIZE
            page.update()
            try:
                facts.append(nutrition.nutrition_facts(name, page))
            except Exception:
                return None, (
                    "\nThe nutrition label was not used: the nutrition data could not be loaded. "
                    "Please submit again in a moment."
                )
        targets = nutrition_targets.build(printed, facts)
        note = ""
        unused = [key for key in printed if targets is None or key not in targets.keys]
        if unused:
            note += f"\nNot used, too few ingredients with data: {_labels(unused)}."
        unknown = [name for name, fact in zip(names, facts) if not fact]
        if unknown and targets:
            note += f"\nNo nutrition data for: {', '.join(unknown)}."
        return targets, note
