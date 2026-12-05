from typing import Literal
from pydantic import BaseModel, Field
from decimal import Decimal


class OrderRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: Decimal = Field(gt=0)