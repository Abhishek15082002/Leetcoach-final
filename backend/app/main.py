from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response

from app.api.routes import connect, health, practice, recommendations, sheets, sync, users
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")


HOME_PAGE = Path(__file__).parent / "static" / "index.html"


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    """The LeetCoach page people use. Developers' API explorer stays at /docs."""
    return FileResponse(HOME_PAGE)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    """Browsers always ask for a tab icon; answer "no content" instead of a 404 error."""
    return Response(status_code=204)


app.include_router(health.router)
app.include_router(sync.router)
app.include_router(users.router)
app.include_router(recommendations.router)
app.include_router(sheets.router)
app.include_router(connect.router)
app.include_router(practice.router)
