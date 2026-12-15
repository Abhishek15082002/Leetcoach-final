import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api import errors
from app.api.routes import connect, health, practice, recommendations, sheets, sync, users
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")
errors.install(app)


STATIC = Path(__file__).parent / "static"

# Some Windows PCs have ".js" registered as plain text, and browsers refuse to run that.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("font/woff2", ".woff2")

# "no-cache" = keep a copy, but ask if it changed. Without it people can see an old design.
FRESH = {"Cache-Control": "no-cache"}


class FreshStaticFiles(StaticFiles):
    def lookup_path(self, path: str):
        try:
            return super().lookup_path(path)
        except OSError:  # a name Windows can't even look up, e.g. with "<" in it
            return "", None

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers.update(FRESH)
        return response


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    """The LeetCoach website. Developers' API explorer stays at /docs."""
    return FileResponse(STATIC / "index.html", headers=FRESH)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    """Browsers always ask for a tab icon; answer "no content" instead of a 404 error."""
    return Response(status_code=204)


app.mount("/static", FreshStaticFiles(directory=STATIC), name="static")
app.include_router(health.router)
app.include_router(sync.router)
app.include_router(users.router)
app.include_router(recommendations.router)
app.include_router(sheets.router)
app.include_router(connect.router)
app.include_router(practice.router)
