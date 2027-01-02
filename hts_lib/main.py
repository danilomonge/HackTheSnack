"""HackTheSnack — Flet application entry point.

Run on the desktop:   cd hts_lib && python main.py
Run in the browser:   cd hts_lib && flet run --web main.py
Static web build:     cd hts_lib && flet build web   (see README)
"""

import asyncio
import os
import sys
from urllib.parse import urlsplit

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import flet as ft

from backend.data_base_manager import api_client, session
from backend.data_base_manager.db_config import (
    get_nutrition_proxy_url,
    get_user_management_url,
    initialize_db_url,
)
from frontend.src.navbar import NavigationBar
from frontend.src.styles import Styles
from frontend.src.views.account_view import remember_session, restore_session

#: Routes the app knows; anything else shows the home page.
ROUTES = ("/", "/generator", "/recipes", "/statistics", "/about", "/account")
APP_NAME = "Hack The Snack"
#: Names for the browser tab, its history and screen readers.
PAGE_NAMES = {
    "/generator": "Recipe Generator",
    "/recipes": "Recipes",
    "/statistics": "Statistics",
    "/about": "About us",
    "/account": "Account",
}


def page_title(route: str) -> str:
    return f"{PAGE_NAMES[route]} | {APP_NAME}" if route in PAGE_NAMES else APP_NAME


async def preload_generator() -> None:
    """
    Loads the modules of the generator (above all NumPy) while the home page is read;
    otherwise the first click on "Recipe Generator" waits for them.
    """
    await asyncio.sleep(0.5)  # the home page is drawn first
    import frontend.src.add_product_table.table_ui.product_table_ui  # noqa: F401
    import backend.recipe_generator  # noqa: F401


def initial_route(route: str) -> str:
    """
    The page to open first. The static web build always reports "/", so there the
    route comes from the fragment of the address the app was loaded from
    (``…/#/recipes``), which Flet's web worker keeps in ``flet_js.documentUrl``.
    """
    if route in ("", "/"):
        try:
            import flet_js  # only exists inside the web build

            route = urlsplit(str(flet_js.documentUrl)).fragment
        except ImportError:
            pass
    return route if route in ROUTES else "/"


def main(page: ft.Page):
    """
    Sets up the page, resolves the backend URLs and renders the view of the
    current route (Home, Recipe Generator, Recipes, Statistics, About us).
    """
    page.title = APP_NAME
    # The colours are designed for a light page. Following a dark system theme
    # made dialogs dark, with their dark text and OK button unreadable.
    page.theme_mode = ft.ThemeMode.LIGHT
    if not getattr(page, "web", False):
        page.window.icon = "icon/icon.ico"
    page.scroll = ft.ScrollMode.AUTO
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.padding = 0
    page.bgcolor = Styles.BACKGROUND_COLOR

    # Resolve the API base URL once (env var > runtime-config.json > localhost).
    initialize_db_url(page)

    # Wake the free-tier backend in the background so the first Search,
    # Save or nutrition lookup does not have to wait for a cold start.
    api_client.warm_up(*api_client.warm_up_targets(get_user_management_url(), get_nutrition_proxy_url(page)))

    navbar = NavigationBar(page)
    # The generator keeps what was typed while the user visits other pages.
    generator = {}

    def build_unavailable_view(route: str, title: str, message: str) -> ft.View:
        return ft.View(
            route,
            [
                navbar.build(),
                ft.Container(
                    expand=True,
                    alignment=ft.alignment.center,
                    padding=40,
                    content=ft.Column(
                        [
                            ft.Text(title, size=28, weight=ft.FontWeight.BOLD, color=Styles.TEXT_COLOR),
                            ft.Text(message, size=16, text_align=ft.TextAlign.CENTER, width=600),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=16,
                    ),
                ),
            ],
            bgcolor=Styles.BACKGROUND_COLOR,
            padding=0,
        )

    def show_view(route: str, title: str, build, load=None):
        """
        Renders a view; ``load`` (optional) fetches its data afterwards.

        The view is drawn first so a loading indicator is visible, then the data
        is loaded with ``page.run_thread`` (a real thread on desktop; runs inline
        in the browser, where Pyodide has no threads).
        """
        try:
            page.views.append(
                ft.View(route, [navbar.build(), build()], bgcolor=Styles.BACKGROUND_COLOR, padding=0)
            )
            page.update()
            if load is not None:
                page.run_thread(load)
        except Exception as ex:
            page.views.clear()
            page.views.append(
                build_unavailable_view(route, title, f"This section could not be loaded.\n\n{ex}")
            )
            page.update()

    def route_change(e: ft.RouteChangeEvent | None = None):
        """
        Replaces the visible view with the one for ``page.route``.
        """
        route = page.route if page.route in ROUTES else "/"
        page.title = page_title(route)
        page.views.clear()

        if route == "/account":
            from frontend.src.views.account_view import AccountView

            account_view = AccountView(page, on_change=route_change)
            show_view("/account", "Account", account_view.build, account_view.load_reviews)

        elif route == "/about":
            from frontend.src.views.about_view import AboutView

            show_view("/about", "About us", AboutView(page).build)

        elif route == "/generator":
            from frontend.src.add_product_table.table_ui.product_table_ui import ProductTableUI

            # Row widths depend on the layout, so a rotated phone gets new rows with the same input.
            compact = Styles.is_compact(page)
            if generator.get("compact") != compact:
                view = ProductTableUI(page)
                if "view" in generator:
                    view.copy_from(generator["view"])
                generator.update(view=view, compact=compact)
            generator_view = generator["view"]

            def load_generator():
                generator_view.ingredient_manager.initialize_with_empty_row()
                generator_view.restore_result()

            def build_generator():
                return ft.Column(
                    [generator_view.build_table_ui()],
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                )

            show_view("/generator", "Recipe generator", build_generator, load_generator)

        elif route == "/recipes":
            from frontend.src.views.recipes_view import RecipesView

            recipes_view = RecipesView(page)
            show_view("/recipes", "Recipes", recipes_view.build, recipes_view.load_recipes)

        elif route == "/statistics":
            from frontend.src.views.statistics_view import StatisticsView

            statistics_view = StatisticsView(page)
            show_view("/statistics", "Statistics", statistics_view.build, statistics_view.load_dropdown_data)

        else:
            from frontend.src.views.home_view import HomeView

            home_view = HomeView(page)

            def build_home():
                return ft.Column(
                    home_view.build().controls,
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                )

            show_view("/", "HackTheSnack", build_home)

    def redraw_navbar():
        if page.views and page.views[-1].controls:
            page.views[-1].controls[0] = navbar.build()
            page.update()

    def session_expired():
        """The API rejected the login: drop the stored copy and offer "Log in" again."""
        page.run_task(remember_session, page)
        redraw_navbar()

    layout = {"now": Styles.layout(page)}

    def on_resized(e=None):
        """Switches between the phone, tablet and desktop layout when the window crosses a limit."""
        if Styles.layout(page) == layout["now"]:
            return
        generator_view = generator.get("view")
        if page.route == "/generator" and generator_view is not None and generator_view.is_busy:
            return  # a search or save is still writing to the visible controls
        layout["now"] = Styles.layout(page)
        if page.route in ("/account", "/recipes", "/statistics"):
            redraw_navbar()  # these adapt by themselves; redrawing would drop typed input
        else:
            route_change()

    session.on_expired = session_expired
    page.on_resized = on_resized
    page.on_route_change = route_change
    # A login survives reloads; the page is redrawn once it has been read back.
    page.run_task(restore_session, page, route_change)
    # Open the route from the URL (e.g. a shared link to #/recipes), not always Home.
    page.go(initial_route(page.route))
    page.run_task(preload_generator)


# Started at import time (no __main__ guard) so the same file works for
# `python main.py`, `flet run` and the static `flet build web` bundle.
ft.app(
    target=main,
    assets_dir=os.path.join(BASE_DIR, "assets"),
)
