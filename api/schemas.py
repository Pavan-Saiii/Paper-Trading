from typing import Literal
from pydantic import BaseModel, Field, model_validator
from decimal import Decimal


class OrderRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: Decimal = Field(gt=0)
    order_type: Literal["MARKET","LIMIT"] = "MARKET"
    limit_price: Decimal | None = Field(default=None,gt = 0)

    @model_validator(mode="after")
    def validate_limit_price(self):
        if self.order_type == "LIMIT" and self.limit_price is None:
            raise ValueError("limit_price i required for LIMIT orders")
        if self.order_type == "MARKET" and slef.limit_price is not None:
            raise ValueError("limit_price must not be set for MARKET orders")
        return self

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

class PriceUpdate(BaseModel):
    price: Decimal = Field(gt=0)