"""``flet run --web`` still starts with the installed FastAPI (see requirements-dev.txt)."""


def test_flet_web_server_accepts_the_installed_fastapi():
    import flet_web.fastapi

    flet_web.fastapi.FastAPI()  # TypeError with FastAPI releases that flet-web 0.28.3 does not know
