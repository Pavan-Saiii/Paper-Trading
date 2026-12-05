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

class PortfolioRow(Base):
    __tablename__ = "portfolios"
    id: Mapped[int] = mapped_column(primary_key=True)
    cash: Mapped[float]

class PositionRow(Base):
    __tablename__ = "positions"
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(unique=True)
    quantity: Mapped[int]

Base.metadata.create_all(engine)

with Session(engine) as session:
    if session.get(PortfolioRow,1) is None:
        session.add(PortfolioRow(id=1, cash = 10000.0))
        session.commit()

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

    with Session(engine) as session:
        pf = session.get(PortfolioRow,1)
        holdings = session.scalar(
            select(PositionRow).where(PositionRow.symbol == ticker)
        )
        if order.side == "BUY":
            if total > pf.cash:
                raise HTTPException(status_code=400, detail="Insufficient balance")
            pf.cash -= total
            if holdings is None:
                session.add(PositionRow(symbol = ticker,quantity = order.quantity))
            else:
                holdings.quantity += order.quantity
            
        else:  # SELL
            owned = holdings.quantity if holdings else 0
            if order.quantity > owned:
                raise HTTPException(status_code=400, detail="Insufficient shares")
            pf.cash += total
            remaining = owned - order.quantity
            if remaining == 0:
                session.delete(holdings)
            else:
                holdings.quantity = remaining


        new_row = OrderRow(symbol = ticker, quantity = order.quantity, side = order.side, total = total, price = PRICES[ticker])
        session.add(new_row)
        session.commit()
        session.refresh(new_row)
    return new_row

'''
error 422 : The request makes on sense
error 400 : current state of system forbids it
error 404 : not found
'''
@app.get("/portfolio")
def portfolio():
    with Session(engine) as session:
        pf = session.get(PortfolioRow,1)
        holdings = session.scalars(select(PositionRow)).all()
    return{
        "cash": pf.cash,
        "positions":{row.symbol : row.quantity for row in holdings}
    }

@app.get("/orders",)
def orders():
    with Session(engine) as session:
        rows = session.scalars(select(OrderRow)).all()
    return rows

@app.get("/db-check")
def db_check():
    with engine.connect() as conn:
        result = conn.execute(text("SELECT current_database()"))
        db = result.scalar()
    return {"connected": True, "database": db }