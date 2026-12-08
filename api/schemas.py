from typing import Literal
from pydantic import BaseModel, Field
from decimal import Decimal


class OrderRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: Decimal = Field(gt=0)

class AlertRequest(BaseModel):
    symbol: str
    target_price: Decimal = Field(gt=0)
    direction: Literal["ABOVE","BELOW"]

class PriceUpdateRequest(BaseModel):
    price: Decimal = Field(gt=0)

class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)

class LoginRequest(BaseModel):
    email: str
    password: str