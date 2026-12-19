import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import OrderRow, PortfolioRow, PositionRow
from db.session import engine
from services.market_data import (
    MarketFeedUnavailableError,
    SymbolNotFoundError,
    get_quote,
)

logger = logging.getLogger("uvicorn.error")


def _price_matches(side: str, live_price: Decimal, limit_price: Decimal) -> bool:
    if side == "BUY":
        return live_price <= limit_price
    return live_price >= limit_price


def _try_fill_order(order_id: int, user_id: int, live_price: Decimal) -> bool:
    with Session(engine) as db:
        # Lock PortfolioRow FIRST to match POST /orders and DELETE /orders/{id}
        pf = db.scalar(
            select(PortfolioRow)
            .where(PortfolioRow.user_id == user_id)
            .with_for_update()
        )
        order = db.scalar(
            select(OrderRow)
            .where(
                OrderRow.id == order_id,
                OrderRow.status == "PENDING",
            )
            .with_for_update()
        )

        # Already filled or cancelled concurrently while we were fetching quotes
        if pf is None or order is None or order.limit_price is None:
            return False

        if not _price_matches(order.side, live_price, order.limit_price):
            return False

        actual_total = live_price * order.quantity
        holdings = db.scalar(
            select(PositionRow).where(
                PositionRow.user_id == user_id,
                PositionRow.symbol == order.symbol,
            )
        )

        if order.side == "BUY":
            # Release full original escrow, deduct actual fill cost (price improvement)
            pf.reserved_cash -= order.limit_price * order.quantity
            pf.cash -= actual_total
            if holdings is None:
                db.add(
                    PositionRow(
                        user_id=user_id,
                        symbol=order.symbol,
                        quantity=order.quantity,
                    )
                )
            else:
                holdings.quantity += order.quantity
        else:  # SELL
            if holdings is None:
                return False
            holdings.reserved_quantity -= order.quantity
            holdings.quantity -= order.quantity
            pf.cash += actual_total
            if holdings.quantity == 0 and holdings.reserved_quantity == 0:
                db.delete(holdings)

        order.price = live_price
        order.total = actual_total
        order.status = "FILLED"
        order.filled_at = datetime.now(timezone.utc)

        db.commit()
        logger.info(
            "Filled LIMIT %s order #%s: %s x%s @ %s (limit %s)",
            order.side,
            order.id,
            order.symbol,
            order.quantity,
            live_price,
            order.limit_price,
        )
        return True


def match_pending_orders() -> int:
    with Session(engine) as db:
        pending_orders = db.scalars(
            select(OrderRow)
            .where(OrderRow.status == "PENDING")
            .order_by(OrderRow.created_at.asc())
        ).all()
        candidates = [
            (o.id, o.user_id, o.symbol, o.side, o.limit_price)
            for o in pending_orders
            if o.limit_price is not None
        ]

    if not candidates:
        return 0

    # Fetch each distinct symbol's fresh quote ONCE, outside DB locks (fail-closed)
    unique_symbols = {symbol for _, _, symbol, _, _ in candidates}
    quotes: dict[str, Decimal] = {}
    for symbol in unique_symbols:
        try:
            _, live_price, _ = get_quote(symbol, allow_stale=False)
            quotes[symbol] = live_price
        except (SymbolNotFoundError, MarketFeedUnavailableError) as exc:
            logger.warning("Skipping limit check for %s: %s", symbol, exc)

    filled_count = 0
    for order_id, user_id, symbol, side, limit_price in candidates:
        live_price = quotes.get(symbol)
        if live_price is None:
            continue
        if not _price_matches(side, live_price, limit_price):
            continue
        try:
            if _try_fill_order(order_id, user_id, live_price):
                filled_count += 1
        except Exception:
            logger.exception("Failed to fill pending order #%s", order_id)

    return filled_count


async def run_matcher_loop(interval_seconds: int) -> None:
    logger.info("Order matcher started (interval=%ss)", interval_seconds)
    try:
        while True:
            await asyncio.to_thread(match_pending_orders)
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("Order matcher stopped cleanly")
        raise