from fastapi import FastAPI

from app.api.routes import health, recommendations, sheets, sync, users
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")
app.include_router(health.router)
app.include_router(sync.router)
app.include_router(users.router)
app.include_router(recommendations.router)
app.include_router(sheets.router)
