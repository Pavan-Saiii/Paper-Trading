from decimal import Decimal
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field



PRICES = {
    "AAPL": Decimal("185.5"),
    "TSLA": Decimal("240.0"),
    "NVDA": Decimal("130.25")
}

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file = ".env", extra= "ignore")

    database_url: str
    redis_url: str
    secret_key: str = Field(min_length = 32)
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

settings = Settings()

