import httpx

from backend.data_base_manager import api_client


class IngredientManager:
    """
    API calls for ingredients (``/ingredient`` endpoints of HackTheSnackDB,
    an alias of ``/substance``). Names are stored upper-case by the API.
    """

    #: Ingredients requested per ``/ingredient/list`` call (the API's maximum).
    PAGE_SIZE = 500
    #: Upper bound of pages read by callers that want every ingredient.
    MAX_PAGES = 20

    @staticmethod
    def find_ingredient(ingredient_name: str) -> httpx.Response:
        """
        Looks an ingredient up by its exact name (case-insensitive).
        Returns 200 with the ingredient in ``data`` or 404.
        """
        return api_client.get(
            "/ingredient/detail",
            params={"name": (ingredient_name or "").upper().strip()},
        )

    @staticmethod
    def find_ingredient_list(ingredient_name: str = "", page: int = 1) -> httpx.Response:
        """
        Lists ingredients whose name contains ``ingredient_name`` (all if empty),
        ``PAGE_SIZE`` per page.
        """
        return api_client.get(
            "/ingredient/list",
            params={"page": page, "size": IngredientManager.PAGE_SIZE, "name": ingredient_name or ""},
        )
