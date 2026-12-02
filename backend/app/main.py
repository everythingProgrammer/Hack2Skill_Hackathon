"""SiteSync AI backend. Start it with:  uvicorn app.main:app --reload"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .db import Base, database_is_reachable, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create any missing tables when the server starts.
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="SiteSync AI", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": "SiteSync AI",
        "database": "ok" if database_is_reachable() else "unreachable",
    }
