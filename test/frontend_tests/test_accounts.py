"""Writes carry the login, and refusals are explained."""

from types import SimpleNamespace

import httpx
import pytest

from backend.data_base_manager import api_client, session
from backend.data_base_manager.product_details_manager import ProductDetailsManager
from frontend.src.product_action_handler import ProductActionHandler
from frontend.src.views.account_view import AccountView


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


def test_an_expired_session_notifies_the_app_once(monkeypatch):
    """main.py removes the stored login then, so a reload does not bring it back."""
    calls = []
    monkeypatch.setattr(session, "on_expired", lambda: calls.append(session.token()))
    answer(monkeypatch, "post", 401)
    session.start("old", "maria")
    for _ in range(2):  # the second refusal has no login left to forget
        with pytest.raises(session.LoginRequired):
            api_client.post("/product", {})
    assert calls == [""]


# ---------------------------------------------------------------- photo review


@pytest.fixture
def reviews(monkeypatch):
    """The account page with the photos the API answers with, and the reviews it was sent."""
    state = SimpleNamespace(pending=[{"productId": 7, "name": "TEA", "photoVersion": 2, "photoKey": "k"}], sent=[],
                            status=204)

    def review(*args):
        state.sent.append(args)
        if state.status == 204:
            state.pending = []
        return SimpleNamespace(status_code=state.status, raise_for_status=lambda: None)

    monkeypatch.setattr(ProductDetailsManager, "pending_photos", staticmethod(lambda: state.pending))
    monkeypatch.setattr(ProductDetailsManager, "review_photo", staticmethod(review))
    session.start("secret", "maria")
    page = SimpleNamespace(width=1200, update=lambda: None)
    state.view = AccountView(page, on_change=None)  # type: ignore[arg-type]
    return state


def test_moderators_review_exactly_the_photo_they_see(reviews):
    reviews.view.load_reviews()
    card = reviews.view.reviews.controls[1].content
    assert card.controls[1].src.endswith("/product/7/photo?v=2&key=k")
    reviews.status = 409
    card.controls[2].controls[0].on_click(None)
    assert "in the meantime" in reviews.view.reviews.controls[1].value
    reviews.status = 204
    card.controls[2].controls[1].on_click(None)
    assert reviews.sent == [(7, 2, True), (7, 2, False)]
    assert len(reviews.view.reviews.controls) == 1


def test_other_accounts_see_nothing_of_the_review(reviews):
    reviews.pending = None
    reviews.view.load_reviews()
    assert not reviews.view.reviews.visible
