import flet as ft

from backend.data_base_manager import session
from backend.data_base_manager.product_details_manager import ProductDetailsManager
from frontend.src.styles import Styles

#: The API refuses larger files.
MAX_PHOTO_BYTES = 10 * 1024 * 1024
FAILED = "That did not work. Please try again in a moment."


class RecipeDetailsUI:
    """Photo and description at the top of a recipe; its owner can change them and who sees the recipe."""

    def __init__(self, page: ft.Page, recipe_id: int, title: str, on_photo_change=None, on_privacy_change=None):
        self.page = page
        self.recipe_id = recipe_id
        self.title = title
        self.on_photo_change = on_photo_change
        self.on_privacy_change = on_privacy_change
        self.details: dict = {}
        self.editing = False
        self.message = ""
        self.column = ft.Column(spacing=10, visible=False)

    def load(self) -> None:
        """Reads the details; the recipe is shown without them if that fails."""
        try:
            self.details = ProductDetailsManager.find(self.recipe_id)
        except Exception:
            self.details = {}
        self._build()

    # ------------------------------------------------------------------- layout

    def _build(self) -> None:
        version = self.details.get("photoVersion")
        description = self.details.get("description") or ""
        controls: list[ft.Control] = []
        if version is not None:
            controls.append(
                ft.Image(
                    src=ProductDetailsManager.photo_url(self.recipe_id, version, self.details.get("photoKey")),
                    height=220,
                    fit=ft.ImageFit.CONTAIN,
                    border_radius=Styles.BORDER_RADIUS,
                    semantics_label=f"Photo of {self.title}",
                    error_content=ft.Text("The photo could not be loaded.", color=Styles.TEXT_COLOR),
                )
            )
        if self.details.get("photoPending"):
            controls.append(self._note("Only you can see this photo until it has been reviewed."))
        if self.details.get("private"):
            controls.append(self._note("Private recipe: only you can see it."))
        if self.editing:
            controls += self._editor(description)
        elif description:
            controls.append(ft.Text(description, color=Styles.TEXT_COLOR, size=15))
        if self.details.get("editable") and not self.editing:
            controls.append(self._buttons(version is not None, bool(description)))
        if self.message:
            controls.append(ft.Text(self.message, color=Styles.RED_COLOR, weight=ft.FontWeight.BOLD))
        self.column.controls = controls
        self.column.visible = bool(controls)

    def _buttons(self, has_photo: bool, has_description: bool) -> ft.Row:
        buttons = [
            self._button("Change photo" if has_photo else "Add photo", ft.Icons.ADD_A_PHOTO, self.choose_photo),
            self._button("Edit description" if has_description else "Add description", ft.Icons.EDIT, self.edit),
        ]
        if has_photo:
            buttons.insert(1, self._button("Remove photo", ft.Icons.DELETE_OUTLINE, self.remove_photo))
        if "private" in self.details:
            if self.details["private"]:
                buttons.append(self._button("Make public", ft.Icons.PUBLIC, self.toggle_privacy))
            else:
                buttons.append(self._button("Make private", ft.Icons.LOCK_OUTLINE, self.toggle_privacy))
        return ft.Row(buttons, wrap=True, spacing=6, run_spacing=0)

    @staticmethod
    def _note(text: str) -> ft.Text:
        return ft.Text(text, color=Styles.TEXT_COLOR, size=14, italic=True)

    @staticmethod
    def _button(text: str, icon, on_click) -> ft.TextButton:
        return ft.TextButton(
            text,
            icon=icon,
            icon_color=Styles.TEXT_COLOR,
            style=ft.ButtonStyle(color=Styles.TEXT_COLOR),
            on_click=on_click,
        )

    def _editor(self, description: str) -> list[ft.Control]:
        self.field = ft.TextField(
            label="Description",
            hint_text="How do you prepare it? What would you change?",
            value=description,
            multiline=True,
            min_lines=3,
            max_lines=8,
            max_length=ProductDetailsManager.MAX_DESCRIPTION,
            **Styles.input_style(),
        )
        return [
            self.field,
            ft.Row(
                [
                    self._button("Save description", ft.Icons.SAVE, self.save_description),
                    self._button("Cancel", ft.Icons.CLOSE, self.cancel),
                ],
                wrap=True,
            ),
        ]

    def _show(self, message: str = "") -> None:
        self.message = message
        self._build()
        self.page.update()

    @staticmethod
    def _reason(ex: Exception) -> str:
        if isinstance(ex, session.LoginRequired):
            return "Please log in again to change this recipe."
        if isinstance(ex, session.NotOwner):
            return "This recipe belongs to another account."
        return FAILED

    # -------------------------------------------------------------- description

    def edit(self, e=None) -> None:
        self.editing = True
        self._show()

    def cancel(self, e=None) -> None:
        self.editing = False
        self._show()

    def save_description(self, e=None) -> None:
        text = (self.field.value or "").strip()
        try:
            ProductDetailsManager.describe(self.recipe_id, text)
        except Exception as ex:
            self.details["description"] = text  # keeps what was typed in the field
            self._show(self._reason(ex))
            return
        self.details["description"] = text
        self.editing = False
        self._show()

    # ------------------------------------------------------------------ privacy

    def toggle_privacy(self, e=None) -> None:
        private = not self.details.get("private")
        try:
            response = ProductDetailsManager.set_private(self.recipe_id, private)
            if response.status_code == 409:
                self._show("There is already another public recipe with this name.")
                return
            response.raise_for_status()
        except Exception as ex:
            self._show(self._reason(ex))
            return
        self.load()
        self._show()
        if self.on_privacy_change:
            self.on_privacy_change(self.recipe_id)

    # -------------------------------------------------------------------- photo

    def _picker(self) -> ft.FilePicker:
        """One file picker per page, used by the recipe that is open."""
        picker = getattr(self.page, "_hts_photo_picker", None)
        if picker is None:
            picker = ft.FilePicker()
            self.page.overlay.append(picker)
            self.page.update()
            self.page._hts_photo_picker = picker  # type: ignore[attr-defined]
        picker.on_result = self.on_photo_chosen
        picker.on_upload = self.on_upload
        return picker

    def choose_photo(self, e=None) -> None:
        self._picker().pick_files(
            dialog_title="Choose a photo",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["jpg", "jpeg", "png"],
        )

    def on_photo_chosen(self, e) -> None:
        if not e.files:
            return
        photo = e.files[0]
        if photo.size and photo.size > MAX_PHOTO_BYTES:
            self._show("The photo is too large (10 MB at most).")
            return
        self._show("Uploading the photo…")
        try:
            url = ProductDetailsManager.upload_url(self.recipe_id)
        except Exception as ex:
            self._show(self._reason(ex))
            return
        self._picker().upload([ft.FilePickerUploadFile(name=photo.name, id=photo.id, upload_url=url)])

    def on_upload(self, e) -> None:
        if e.error:
            self._show("The photo could not be saved. Please choose a JPEG or PNG photo.")
        elif e.progress is not None and e.progress >= 1:
            self._reload_photo()

    def remove_photo(self, e=None) -> None:
        try:
            ProductDetailsManager.remove_photo(self.recipe_id)
        except Exception as ex:
            self._show(self._reason(ex))
            return
        self._reload_photo()

    def _reload_photo(self) -> None:
        try:
            self.details = ProductDetailsManager.find(self.recipe_id)
        except Exception:
            self._show(FAILED)
            return
        self._show()
        if self.on_photo_change:
            self.on_photo_change(self.recipe_id, self.details.get("photoVersion"), self.details.get("photoKey"))
