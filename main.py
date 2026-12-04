from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
#pydantic helps to defne a python calss describing the exact shape of JSON we expect
from typing import Literal



app = FastAPI()
PRICES = {"AAPL": 185.5, "TSLA": 240.0, "NVDA": 130.25}
ORDERS = []
PORTFOLIO = {"cash": 10000.0, "positions": {}}


class BuyOrder(BaseModel):
    symbol: str
    quantity: int = Field(gt = 0)# filed gt means greater than zero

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
def place_buy_order(order : BuyOrder):
    ticker = order.symbol.upper()
    if ticker not in PRICES:
        raise HTTPException(status_code = 404, detail = "Symbol not found")
    total_cost = PRICES[ticker] * order.quantity
    if total_cost > PORTFOLIO["cash"]:
        raise HTTPException(status_code = 400, detail = "Insufficient balance")
    PORTFOLIO["cash"] -= total_cost
    PORTFOLIO["positions"][ticker] = PORTFOLIO["positions"].get(ticker,0)+ order.quantity
    receipt = {"symbol": ticker, "quantity": order.quantity,"price": PRICES[ticker], "total_cost": total_cost}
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