"""Writes carry the login, and refusals are explained."""

import httpx
import pytest

from backend.data_base_manager import api_client, session
from frontend.src.product_action_handler import ProductActionHandler


@pytest.fixture(autouse=True)
def logged_out():
    session.clear()
    yield
    session.clear()


def answer(monkeypatch, method, status, seen=None):
    def fake(url, **kwargs):
        if seen is not None:
            seen.update(kwargs["headers"])
        return httpx.Response(status, request=httpx.Request(method.upper(), url))

    monkeypatch.setattr(api_client.httpx, method, fake)


def test_writes_carry_the_token(monkeypatch):
    seen = {}
    answer(monkeypatch, "post", 201, seen)
    session.start("abc", "maria")
    api_client.post("/product", {})
    assert seen["Authorization"] == "Bearer abc"


def test_an_expired_session_is_forgotten_and_explained(monkeypatch):
    answer(monkeypatch, "post", 401)
    session.start("old", "maria")
    with pytest.raises(session.LoginRequired) as refused:
        api_client.post("/product", {})
    assert session.token() == ""
    assert "Log in" in ProductActionHandler.get_user_friendly_error_message(refused.value)


def test_another_accounts_product_is_explained(monkeypatch):
    answer(monkeypatch, "delete", 403)
    with pytest.raises(session.NotOwner) as refused:
        api_client.delete("/recipe/deleteByProduct")
    assert "another account" in ProductActionHandler.get_user_friendly_error_message(refused.value)
