from fastapi import FastAPI
from sqlalchemy.orm import Session
from decimal import Decimal
import asyncio
from contextlib import asynccontextmanager

from api.routes import router
from db.models import Base, PortfolioRow
from db.session import engine
from core.config import settings
from services.order_matcher import run_matcher_loop

@asynccontextmanager
async def lifespan(app: FastAPI):
    matcher_task = asyncio.create_task(
        run_matcher_loop(settings.matcher_poll_interval_seconds)
    )
    try:
        yield
    finally:
        matcher_task.cancel()
        try:
            await matcher_task
        except asyncio.CancelledError:
            pass

app = FastAPI(title="Paper-Trade Engine", lifespan=lifespan)


@app.get("/")
def home():
    return {"message": "Server is alive"}


@app.get("/status")
def status():
    return {"service": "Paper-Trade", "running": True}


app.include_router(router)