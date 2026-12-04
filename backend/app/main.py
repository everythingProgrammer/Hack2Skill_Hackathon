"""SiteSync AI backend. Start it with:  uvicorn app.main:app --reload"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import models  # noqa: F401  (registers the tables)
from .api_projects import router as projects_router
from .api_reports import router as reports_router
from .api_review import router as review_router
from .api_schedule import router as schedule_router
from .api_voice import router as voice_router
from .config import gemini_status
from .db import Base, database_is_reachable, engine
from .roles import router as roles_router
from .schedule.mpxj_reader import java_status, start_java

# Start Java (for MPXJ) here, on the main thread, before any request arrives.
start_java()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create any missing tables when the server starts.
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="SiteSync AI", lifespan=lifespan)
app.include_router(projects_router)
app.include_router(schedule_router)
app.include_router(reports_router)
app.include_router(review_router)
app.include_router(roles_router)
app.include_router(voice_router)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": "SiteSync AI",
        "database": "ok" if database_is_reachable() else "unreachable",
        "java": java_status(),
        "gemini": gemini_status(),
    }
