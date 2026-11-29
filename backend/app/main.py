from fastapi import FastAPI
from fastapi.responses import RedirectResponse, Response

from app.api.routes import health, recommendations, sheets, sync, users
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    """Opening http://127.0.0.1:8000 goes straight to the interactive docs page."""
    return RedirectResponse(url="/docs")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    """Browsers always ask for a tab icon; answer "no content" instead of a 404 error."""
    return Response(status_code=204)


app.include_router(health.router)
app.include_router(sync.router)
app.include_router(users.router)
app.include_router(recommendations.router)
app.include_router(sheets.router)
