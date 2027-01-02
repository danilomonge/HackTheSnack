import httpx

from backend.data_base_manager import api_client


class ProductDetailsManager:
    """
    API calls for the description, the photo, the nutrition facts and the visibility of a product. Only the
    account that created it can change them. Others see a photo once a moderator approved it.
    """

    #: Longest description the API stores.
    MAX_DESCRIPTION = 1000

    @staticmethod
    def find(product_id: int) -> dict:
        """``{"description": str, "photoVersion": int | None, "editable": bool}``, for its owner also ``private``,
        ``photoPending`` and ``photoKey`` (opens a photo that others cannot see)."""
        response = api_client.get(f"/product/{product_id}/details")
        response.raise_for_status()
        return api_client.json_data(response, {})

    @staticmethod
    def photos() -> dict[int, tuple[int, str | None]]:
        """Product id -> (version, key) of every photo this account can see ({} if they cannot be loaded)."""
        try:
            response = api_client.get("/product/photos")
            response.raise_for_status()
            body = response.json()
            keys = body.get("keys") or {}
            return {int(id_): (version, keys.get(id_)) for id_, version in body["data"].items()}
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
    def photo_url(product_id: int, version: int, key: str | None = None) -> str:
        address = f"{api_client.url(f'/product/{product_id}/photo')}?v={version}"
        return f"{address}&key={key}" if key else address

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

    @staticmethod
    def set_private(product_id: int, private: bool) -> httpx.Response:
        """409 if a recipe becomes public whose name another public one has."""
        return api_client.post(f"/product/{product_id}/privacy", {"private": private})

    @staticmethod
    def pending_photos() -> list[dict] | None:
        """``{"productId", "name", "photoVersion", "photoKey"}`` of photos to review; None for everyone but moderators."""
        response = api_client.get("/photos/pending")
        if response.status_code == 403:
            return None
        response.raise_for_status()
        return api_client.json_data(response, [])

    @staticmethod
    def review_photo(product_id: int, version: int, approved: bool) -> httpx.Response:
        """409 if the owner has changed the photo in the meantime."""
        return api_client.post(f"/product/{product_id}/photo-review", {"photoVersion": version, "approved": approved})
