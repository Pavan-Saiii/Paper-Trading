from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
#pydantic helps to defne a python calss describing the exact shape of JSON we expect
from typing import Literal
#literal locks the filed to exact two strings
from sqlalchemy import create_engine, text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column,Session
#sql alchemy ORM lets PosgreSQL handle as python classes



app = FastAPI()
PRICES = {"AAPL": 185.5, "TSLA": 240.0, "NVDA": 130.25}
ORDERS = []
PORTFOLIO = {"cash": 10000.0, "positions": {}}
DATABASE_URL = "postgresql+psycopg://trader:devpassword@localhost:5432/papertrade"
engine = create_engine(DATABASE_URL)


class Base(DeclarativeBase):
    pass


class OrderRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0)
    # filed gt means greater than zero

class OrderRow(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str]
    side: Mapped[str]
    quantity: Mapped[int]
    price: Mapped[float]
    total: Mapped[float]
Base.metadata.create_all(engine)

@app.get("/")
def home():
    return {"message" : "Server is alive"}

@app.get("/status")
def status():
    return {"service" : "Paper-Trade", "running": True}
    #write the different key values seperated by commas
    # {} gives dynamic url
@app.get("/quotes/{symbol}")
def get_quote(symbol: str):
    ticker = symbol.upper()
    if ticker in PRICES:
        return {"symbol" : ticker, "price" : PRICES[ticker]}
    else:
         raise HTTPException(status_code = 404, detail = "Symbol not found")
    # creating an exception is not throwing it

@app.post("/orders", status_code=201)
def place_order(order: OrderRequest):
    ticker = order.symbol.upper()
    if ticker not in PRICES:
        raise HTTPException(status_code=404, detail="Symbol not found")

    total = PRICES[ticker] * order.quantity

    if order.side == "BUY":
        if total > PORTFOLIO["cash"]:
            raise HTTPException(status_code=400, detail="Insufficient balance")
        PORTFOLIO["cash"] -= total
        PORTFOLIO["positions"][ticker] = PORTFOLIO["positions"].get(ticker, 0) + order.quantity

    else:  # SELL
        owned = PORTFOLIO["positions"].get(ticker, 0)
        if order.quantity > owned:
            raise HTTPException(status_code=400, detail="Insufficient shares")
        PORTFOLIO["cash"] += total
        remaining = owned - order.quantity
        if remaining == 0:
            del PORTFOLIO["positions"][ticker]
        else:
            PORTFOLIO["positions"][ticker] = remaining

    receipt = {
        "symbol": ticker,
        "side": order.side,
        "quantity": order.quantity,
        "price": PRICES[ticker],
        "total": total,
    }
    ORDERS.append(receipt)
    return receipt

'''
error 422 : The request makes on sense
error 400 : current state of system forbids it
error 404 : not found
'''
@app.get("/portfolio")
def porfolio():
    return PORTFOLIO

@app.get("/orders")
def orders():
    return ORDERS

@app.get("/db-check")
def db_check():
    with engine.connect() as conn:
        result = conn.execute(text("SELECT current_database()"))
        db = result.scalar()
    return {"connected": True, "database": db }