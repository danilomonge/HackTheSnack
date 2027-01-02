import httpx

from backend.data_base_manager import api_client


class RecipeManager:
    """
    API calls for a product's ingredient list (``/recipe`` endpoints).
    """

    @staticmethod
    def save(product_name: str, result_dict: dict, private: bool = False) -> httpx.Response:
        """
        Saves a generated recipe in one request: product, ingredient list and a new
        evaluation are all stored, or nothing is.

        Args:
            product_name: name of the product.
            result_dict: ``{ingredient_name: {"mean": float, "variation": float}}`` in label order.
            private: only this account sees the recipe. False never publishes a recipe that is private already.

        Returns:
            httpx.Response: 201 with ``{"data": {"private", "productId", "ingredientIds", "recipeIds", ...}}``.
        """
        if not result_dict:
            raise ValueError("A recipe needs at least one ingredient.")
        items = [
            {
                "name": name,
                "ingredientMeanPercentage": float(stats.get("mean", 0.0) or 0.0),
                "ingredientStdPercentage": float(stats.get("variation", 0.0) or 0.0),
            }
            for name, stats in result_dict.items()
        ]
        payload = {"productName": product_name, "items": items}
        if private:
            payload["private"] = True
        return api_client.post("/recipe/save", payload)

    @staticmethod
    def find_product_ingredient_list(idProduct: int) -> httpx.Response:
        """
        Lists the active ingredients of a product, in label order. Each item has
        ``idRecipe``, ``idProduct``, ``idIngredient`` and ``nameIngredient``.
        """
        return api_client.get("/recipe/list", params={"id": idProduct})
