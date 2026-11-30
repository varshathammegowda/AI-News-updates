"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import LOG_LEVEL
from app.database import Base, engine
from app.routes.news import router as news_router

logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO), format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="AI News Intelligence API", version="0.1.0", lifespan=lifespan)
app.include_router(news_router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
