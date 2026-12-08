from decimal import Decimal

DATABASE_URL = "postgresql+psycopg://trader:devpassword@localhost:5432/papertrade"
REDIS_URL = "redis://localhost:6379/0"

PRICES = {
    "AAPL": Decimal("185.5"),
    "TSLA": Decimal("240.0"),
    "NVDA": Decimal("130.25")
}

SECRET_KEY = "qwertyuiop[]\;lkjhgfdseazxcvbnmk"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 5