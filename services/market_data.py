from decimal import Decimal
import httpx

from core.config import settings
from db.redis import redis_client

class SymbolNotFoundError(Exception):
    pass
class MarketFeedUnavailableError(Exception):
    pass

http_client = httpx.Client(
    timeout=3.0,
    headers={"User-Agent": "Mozilla/5.0"},
)

def normalise_symbol(symbol: str) -> str:
    ticker = symbol.strip().upper()
    if "." not in ticker:
        ticker += ".NS"
    return ticker

def fetch_live_price(symbol: str) -> Decimal:
    try:
        resp = http_client.get(
            f"{settings.market_data_base_url}/{symbol}",
            params={"range": "1d", "interval": "1d"},
        )
    except httpx.HTTPError as exc:
        raise MarketFeedUnavailableError("Price feed unreachable") from exc

    if resp.status_code == 404:
        raise SymbolNotFoundError(f"Symbol not found: {symbol}")
    if resp.status_code != 200:
        raise MarketFeedUnavailableError(f"Upstream returned {resp.status_code}")

    results = resp.json().get("chart", {}).get("result")
    if not results:
        raise SymbolNotFoundError(f"Symbol not found: {symbol}")

    raw_price = results[0].get("meta", {}).get("regularMarketPrice")
    if raw_price is None or raw_price <= 0:
        raise SymbolNotFoundError(f"No valid price for: {symbol}")

    return Decimal(str(raw_price))


def get_quote(symbol: str, allow_stale: bool = True) -> tuple[str, Decimal, str]:
    ticker = normalise_symbol(symbol)
    fresh_key = f"quote:{ticker}"
    stale_key = f"quote:stale:{ticker}"
    cached = redis_client.get(fresh_key)
    if cached is not None:
        return ticker, Decimal(cached), "cache"
    try:
        price = fetch_live_price(ticker)
    except MarketFeedUnavailableError:
        if allow_stale:
            stale = redis_client.get(stale_key)
            if stale is not None:
                return ticker, Decimal(stale), "stale"
        raise
    redis_client.setex(fresh_key, settings.quote_cache_ttl_seconds, str(price))
    redis_client.setex(stale_key,settings.stale_cache_ttl_seconds, str(price))
    return ticker, price, "live"
