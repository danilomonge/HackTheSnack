import httpx

from backend.data_base_manager import api_client


class EvaluationManager:
    """
    API calls for evaluations (saved recipe estimations, ``/evaluation`` endpoints).
    """

    @staticmethod
    def find_evaluation_list(product_id: int) -> httpx.Response:
        """
        Lists the evaluations of a product.
        """
        return api_client.get("/evaluation/list", params={"idProduct": product_id})

    @staticmethod
    def find_evaluation_detail(evaluation_id: int) -> httpx.Response:
        """
        Gets one evaluation, including its ``resultList``.
        """
        return api_client.get("/evaluation/detail", params={"id": evaluation_id})

    @staticmethod
    def find_evaluation_product_ingredient(product_id, ingredient_id) -> httpx.Response:
        """
        Lists saved result lines filtered by product and/or ingredient.
        Pass 0 (or None) to leave a filter out.
        """
        return api_client.get(
            "/evaluation/listResult",
            params={
                "idProduct": product_id or "",
                "idIngredient": ingredient_id or "",
            },
        )
