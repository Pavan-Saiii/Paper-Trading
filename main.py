from fastapi import FastAPI
from sqlalchemy.orm import Session
from decimal import Decimal

from api.routes import router
from db.models import Base, PortfolioRow
from db.session import engine

Base.metadata.create_all(engine)

with Session(engine) as session:
    if session.get(PortfolioRow, 1) is None:
        session.add(PortfolioRow(id=1, cash=Decimal("10000.00")))
        session.commit()

app = FastAPI(title="Paper-Trade Engine")


@app.get("/")
def home():
    return {"message": "Server is alive"}


@app.get("/status")
def status():
    return {"service": "Paper-Trade", "running": True}


app.include_router(router)