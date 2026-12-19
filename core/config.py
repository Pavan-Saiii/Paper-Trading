from decimal import Decimal
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file = ".env", extra= "ignore")

    database_url: str
    redis_url: str
    secret_key: str = Field(min_length = 32)
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    market_data_base_url: str = "https://query1.finance.yahoo.com/v8/finance/chart"
    quote_cache_ttl_seconds: int = 30
    stale_cache_ttl_seconds: int = 3600
    matcher_poll_interval_seconds: int = 5

settings = Settings()

