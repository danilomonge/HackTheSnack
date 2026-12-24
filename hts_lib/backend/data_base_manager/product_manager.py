import httpx

from backend.data_base_manager import api_client


class ProductManager:
    """
    API calls for products (``/product`` endpoints of HackTheSnackDB).

    Product names are stored upper-case by the API, so lookups upper-case too.
    """

    #: Products requested per ``/product/list`` call.
    PAGE_SIZE = 100
    #: Upper bound of pages read by callers that want every product.
    MAX_PAGES = 20

    @staticmethod
    def find_product(product_name: str) -> httpx.Response:
        """
        Looks a product up by its exact name (case-insensitive).

        Returns:
            httpx.Response: 200 with the product in ``data``, 404 if unknown.
        """
        return api_client.get("/product/detail", params={"name": (product_name or "").upper().strip()})

    @staticmethod
    def find_product_list(product_name: str = "", page: int = 1) -> httpx.Response:
        """
        Lists products whose name contains ``product_name`` (all if empty),
        ``PAGE_SIZE`` per page.
        """
        return api_client.get(
            "/product/list",
            params={"page": page, "size": ProductManager.PAGE_SIZE, "name": product_name or ""},
        )

    @staticmethod
    def is_backend_available(timeout: float = api_client.PROBE_TIMEOUT) -> bool:
        """
        Returns True when the API answers (waiting for a cold start if needed).
        """
        try:
            response = api_client.get(
                "/product/list",
                params={"page": 1, "size": 1, "name": ""},
                timeout=timeout,
            )
            return response.status_code < 500
        except Exception:
            return False
