import httpx

from backend.data_base_manager import api_client


class ProductDetailsManager:
    """
    API calls for the description, the photo and the nutrition facts of a product. Everyone can see
    them, only the account that created the product can change them.
    """

    #: Longest description the API stores.
    MAX_DESCRIPTION = 1000

    @staticmethod
    def find(product_id: int) -> dict:
        """``{"description": str, "photoVersion": int | None, "editable": bool}``"""
        response = api_client.get(f"/product/{product_id}/details", login=True)
        response.raise_for_status()
        return api_client.json_data(response, {})

    @staticmethod
    def photo_versions() -> dict[int, int]:
        """Product id -> photo version of every product with a photo ({} if they cannot be loaded)."""
        try:
            response = api_client.get("/product/photos")
            response.raise_for_status()
            return {int(id_): version for id_, version in api_client.json_data(response, {}).items()}
        except Exception:
            return {}

    @staticmethod
    def nutrition() -> dict[int, dict]:
        """
        Product id -> stored nutrition facts per 100 g of the newest recipe ({} if they
        cannot be loaded): ``kcal, fat, carbs, protein, sodium`` (None if unknown),
        ``incomplete`` (nutrients whose real value may be higher), ``missing``
        (ingredients without data) and ``missingShare`` (their percentage).
        """
        try:
            response = api_client.get("/product/nutrition")
            response.raise_for_status()
            return {int(id_): facts for id_, facts in api_client.json_data(response, {}).items()}
        except Exception:
            return {}

    @staticmethod
    def photo_url(product_id: int, version: int) -> str:
        return f"{api_client.url(f'/product/{product_id}/photo')}?v={version}"

    @staticmethod
    def describe(product_id: int, description: str) -> httpx.Response:
        return api_client.post(f"/product/{product_id}/description", {"description": description}).raise_for_status()

    @staticmethod
    def upload_url(product_id: int) -> str:
        """An address that accepts one photo (PUT) within ten minutes, without a login."""
        response = api_client.post(f"/product/{product_id}/photo-ticket", {}).raise_for_status()
        return api_client.url(f"/product/photo/{response.json()['data']['ticket']}")

    @staticmethod
    def remove_photo(product_id: int) -> httpx.Response:
        return api_client.delete(f"/product/{product_id}/photo").raise_for_status()
