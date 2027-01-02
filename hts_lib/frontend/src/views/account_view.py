"""Log in, create an account, log out. The login is kept in the browser's storage."""

import flet as ft

from backend.data_base_manager import api_client, session
from backend.data_base_manager.product_details_manager import ProductDetailsManager
from frontend.src.styles import Styles

STORAGE_KEY = "hackthesnack.session"


async def restore_session(page: ft.Page, redraw) -> None:
    """Reads a stored login back after a reload. Without storage nobody is logged in."""
    try:
        stored = await page.client_storage.get_async(STORAGE_KEY)
        if stored and not session.token():
            session.start(stored["token"], stored["username"])
            redraw()
    except Exception:
        pass


async def remember_session(page: ft.Page) -> None:
    """Stores the current login, or removes the stored one when nobody is logged in."""
    try:
        if session.token():
            await page.client_storage.set_async(
                STORAGE_KEY, {"token": session.token(), "username": session.username()}
            )
        else:
            await page.client_storage.remove_async(STORAGE_KEY)
    except Exception:
        pass


class AccountView:
    def __init__(self, page: ft.Page, on_change):
        self.page = page
        self.on_change = on_change
        width = Styles.fit_width(page, 360, margin=48)
        self.username = ft.TextField(
            label="User name",
            width=width,
            autofocus=True,
            on_submit=lambda e: self.password.focus(),
            **Styles.input_style(),
        )
        self.password = ft.TextField(
            label="Password (at least 8 characters)",
            password=True,
            can_reveal_password=True,
            width=width,
            on_submit=lambda e: self.submit("login"),
            **{key: value for key, value in Styles.input_style().items() if key != "width"},
        )
        self.message = ft.Text(value="", color=Styles.RED_COLOR, text_align=ft.TextAlign.CENTER)
        #: Photos that wait for a moderator; stays hidden for other accounts.
        self.reviews = ft.Column(visible=False, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12)

    def submit(self, action: str) -> None:
        """``action`` is "login" or "register"."""
        username = (self.username.value or "").strip()
        password = self.password.value or ""
        if not username or not password:
            self._show("Enter a user name and a password.")
            return
        self._show("One moment… The server may need up to a minute to wake up.", Styles.TEXT_COLOR)
        try:
            response = api_client.account(action, {"username": username, "password": password})
            body = response.json()
        except Exception:
            self._show("The server is offline or still starting up. Please try again.")
            return
        if response.status_code not in (200, 201):
            self._show(f"{body.get('detail', 'That did not work. Please try again.')}")
            return
        session.start(body["token"], body["username"])
        self._changed()

    def log_out(self) -> None:
        try:
            api_client.account("logout")
        except Exception:
            pass  # the token is forgotten here either way
        session.clear()
        self._changed()

    def build(self) -> ft.Control:
        if session.username():
            controls = [
                Styles.build_subtitle(f"Logged in as {session.username()}"),
                ft.Text("Recipes you save belong to you: only you can change them, and only you see the private ones.", color=Styles.TEXT_COLOR,
                        text_align=ft.TextAlign.CENTER),
                Styles.build_button(text="Recipe Generator", icon=ft.Icons.RESTAURANT_MENU,
                                    on_click=lambda e: self.page.go("/generator")),
                Styles.build_button(text="Log out", icon=ft.Icons.LOGOUT, on_click=lambda e: self.log_out()),
                self.reviews,
            ]
        else:
            controls = [
                Styles.build_subtitle("Log in to save recipes"),
                ft.Text("Everyone can read recipes. There is no password recovery, so note yours down.",
                        color=Styles.TEXT_COLOR, text_align=ft.TextAlign.CENTER),
                self.username,
                self.password,
                ft.Row(
                    [
                        Styles.build_button(text="Log in", icon=ft.Icons.LOGIN,
                                            on_click=lambda e: self.submit("login")),
                        Styles.build_button(text="Create account", icon=ft.Icons.PERSON_ADD,
                                            on_click=lambda e: self.submit("register")),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    wrap=True,
                ),
                self.message,
            ]
        return ft.Container(
            content=ft.Column(controls, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=16,
                              scroll=ft.ScrollMode.AUTO),
            padding=24,
            alignment=ft.alignment.top_center,
            expand=True,
        )

    # ------------------------------------------------------------- photo review

    def load_reviews(self, message: str = "") -> None:
        """Shows the photos that wait for a review, if this account is a moderator."""
        if not session.token():
            return
        try:
            pending = ProductDetailsManager.pending_photos()
        except Exception:
            return  # the account page works without them
        if pending is None:
            return
        title = f"Photos to review ({len(pending)})" if pending else "No photos to review"
        self.reviews.controls = [
            Styles.build_subtitle(title),
            *([ft.Text(message, color=Styles.RED_COLOR, text_align=ft.TextAlign.CENTER)] if message else []),
            *(self._review_card(photo) for photo in pending),
        ]
        self.reviews.visible = True
        self.page.update()

    def _review_card(self, photo: dict) -> ft.Control:
        width = Styles.fit_width(self.page, 360, margin=48)
        address = ProductDetailsManager.photo_url(photo["productId"], photo["photoVersion"], photo["photoKey"])
        return ft.Container(
            content=ft.Column(
                [
                    ft.Text(photo["name"], size=18, weight=ft.FontWeight.BOLD, color=Styles.TEXT_COLOR,
                            text_align=ft.TextAlign.CENTER),
                    ft.Image(src=address, height=240, fit=ft.ImageFit.CONTAIN,
                             semantics_label=f"Photo of {photo['name']}",
                             error_content=ft.Text("The photo could not be loaded.", color=Styles.TEXT_COLOR)),
                    ft.Row(
                        [
                            Styles.build_button("Approve", icon=ft.Icons.CHECK,
                                                on_click=lambda e: self.review(photo, True)),
                            Styles.build_button("Remove", icon=ft.Icons.DELETE_OUTLINE,
                                                on_click=lambda e: self.review(photo, False)),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        wrap=True,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=Styles.BOX_COLOR,
            border_radius=Styles.BORDER_RADIUS,
            padding=12,
            width=width,
        )

    def review(self, photo: dict, approved: bool) -> None:
        try:
            response = ProductDetailsManager.review_photo(photo["productId"], photo["photoVersion"], approved)
            if response.status_code == 409:
                self.load_reviews("The owner has changed this photo in the meantime. Please look at it again.")
                return
            response.raise_for_status()
        except Exception:
            self.load_reviews("That did not work. Please try again in a moment.")
            return
        self.load_reviews()

    def _show(self, message: str, color: str = Styles.RED_COLOR) -> None:
        self.message.value = message
        self.message.color = color
        self.page.update()

    def _changed(self) -> None:
        self.page.run_task(remember_session, self.page)
        self.on_change()
