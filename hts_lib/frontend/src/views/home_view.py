import flet as ft
from frontend.src.styles import Styles


class HomeView:

    def __init__(self, page: ft.Page):
        self.page = page

    def build(self):
        width = Styles._page_width(self.page)
        is_narrow = 0 < width < 1100
        content_height = None if is_narrow else max((self.page.height or 800) + 220, 1100)
        # Phones and tablets: the drawing (16:9) stands above the title instead of behind it,
        # and leaves room for the title on a phone held sideways.
        drawing = [
            ft.Image(
                src="bg_test.webp",
                height=min((width - 20) * 9 / 16, (self.page.height or 800) * 0.45),
                fit=ft.ImageFit.CONTAIN,
                exclude_from_semantics=True,
            )
        ] if is_narrow else []

        content = ft.Column(
            controls=[
                *drawing,
                ft.Image(
                    src="Title.png",
                    semantics_label="Hack The Snack",
                    width=650,
                    fit=ft.ImageFit.CONTAIN,
                ),
                ft.Container(
                    content=Styles.build_description(
                        "Recreate your favorite food products at home with the help of our food hacker.\n\n"
                        "Crack it. Cook it. Love it."
                    ),
                    padding=30,
                    width=650,
                    bgcolor=Styles.BOX_COLOR,
                    border_radius=Styles.BORDER_RADIUS,
                ),
                ft.Row(
                    controls=[
                        Styles.build_button(
                            "Try it out",
                            on_click=lambda e: self.page.go("/generator"),
                            icon=ft.Icons.ANALYTICS,
                            ),
                        Styles.build_button(
                            "More about us",
                            on_click=lambda e: self.page.go("/about"),
                            icon=ft.Icons.INFO,
                            ),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    wrap=True,
                    run_spacing=12,
                ),
            ],
            alignment=ft.MainAxisAlignment.START,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=25,
        )


        return ft.View(
            route="/",
            controls=[
                ft.Container(
                    image=None if is_narrow else ft.DecorationImage(
                        src="bg_test.webp",
                        fit=ft.ImageFit.COVER,
                        alignment=ft.Alignment(0, -0.24),
                    ),
                    content=ft.Container(
                        content=content,
                        alignment=ft.alignment.top_center,
                        padding=ft.padding.only(top=10, right=10, bottom=40, left=10) if is_narrow
                        else ft.padding.only(top=200, right=50, bottom=220, left=50),
                        width=float("inf"),
                    ),
                    width=float("inf"),
                    height=content_height,
                )
            ],
            scroll=ft.ScrollMode.ALWAYS,
        )
