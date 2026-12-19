from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from decimal import Decimal
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from datetime import datetime, timezone


from api.schemas import OrderRequest, AlertRequest, PriceUpdateRequest, RegisterRequest, LoginRequest, PriceUpdate
from core.config import settings
from db.models import OrderRow, PortfolioRow, PositionRow, AlertRow, UserRow
from db.session import get_db
from db.redis import redis_client
from core.security import hash_password,verify_password, create_access_tokens, decode_access_tokens
from services.market_data import fetch_live_price,SymbolNotFoundError,MarketFeedUnavailableError,get_quote,normalise_symbol

router = APIRouter()
bearer_scheme = HTTPBearer()

def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
) -> UserRow:
    try:
        user_id = decode_access_tokens(creds.credentials)
    except InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    user = db.get(UserRow, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")

    return user

@router.get("/quotes/{symbol}")
def read_quote(symbol: str):
    try:
       ticker, price, source = get_quote(symbol,allow_stale=True)
    except SymbolNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except MarketFeedUnavailableError as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    return {
        "symbol": ticker,
        "price": price,
        "currency": "INR",
        "source": source
    }


@router.post("/orders", status_code=201)
def place_order(
    order: OrderRequest,
    db: Session = Depends(get_db),
    current_user: UserRow = Depends(get_current_user),
):
    allow_stale = order.order_type == "LIMIT"
    try:
        ticker, live_price, _ = get_quote(order.symbol, allow_stale=allow_stale)
    except SymbolNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except MarketFeedUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    pf = db.scalar(
        select(PortfolioRow)
        .where(PortfolioRow.user_id == current_user.id)
        .with_for_update()
    )
    holdings = db.scalar(
        select(PositionRow).where(
            PositionRow.user_id == current_user.id,
            PositionRow.symbol == ticker,
        )
    )

    available_cash = pf.cash - pf.reserved_cash
    available_shares = (
        holdings.quantity - holdings.reserved_quantity if holdings else 0
    )

    if order.order_type == "MARKET":
        total = live_price * order.quantity

        if order.side == "BUY":
            if total > available_cash:
                raise HTTPException(status_code=400, detail="Insufficient available balance")
            pf.cash -= total
            if holdings is None:
                db.add(
                    PositionRow(
                        user_id=current_user.id,
                        symbol=ticker,
                        quantity=order.quantity,
                    )
                )
            else:
                holdings.quantity += order.quantity
        else:  # MARKET SELL
            if order.quantity > available_shares:
                raise HTTPException(status_code=400, detail="Insufficient available shares")
            pf.cash += total
            holdings.quantity -= order.quantity
            if holdings.quantity == 0 and holdings.reserved_quantity == 0:
                db.delete(holdings)

        new_row = OrderRow(
            user_id=current_user.id,
            symbol=ticker,
            quantity=order.quantity,
            side=order.side,
            order_type="MARKET",
            status="FILLED",
            limit_price=None,
            price=live_price,
            total=total,
            filled_at=datetime.now(timezone.utc),
        )
    else:  # LIMIT order
        if order.side == "BUY":
            reserved_total = order.limit_price * order.quantity
            if reserved_total > available_cash:
                raise HTTPException(status_code=400, detail="Insufficient available balance")
            pf.reserved_cash += reserved_total
        else:  # LIMIT SELL
            if order.quantity > available_shares:
                raise HTTPException(status_code=400, detail="Insufficient available shares")
            holdings.reserved_quantity += order.quantity

        new_row = OrderRow(
            user_id=current_user.id,
            symbol=ticker,
            quantity=order.quantity,
            side=order.side,
            order_type="LIMIT",
            status="PENDING",
            limit_price=order.limit_price,
            price=None,
            total=None,
            filled_at=None,
        )

    db.add(new_row)
    db.commit()
    db.refresh(new_row)
    return new_row



@router.get("/portfolio")
def portfolio(
    db: Session = Depends(get_db),
    current_user: UserRow = Depends(get_current_user),
):
    pf = db.scalar(
        select(PortfolioRow).where(PortfolioRow.user_id == current_user.id)
    )
    positions = db.scalars(
        select(PositionRow).where(PositionRow.user_id == current_user.id)
    ).all()

    return {
        "cash": pf.cash,
        "reserved_cash": pf.reserved_cash,
        "available_cash": pf.cash - pf.reserved_cash,
        "positions": [
            {
                "symbol": pos.symbol,
                "quantity": pos.quantity,
                "reserved_quantity": pos.reserved_quantity,
                "available_quantity": pos.quantity - pos.reserved_quantity,
            }
            for pos in positions
        ],
    }



@router.get("/orders")
def orders(current_user: UserRow = Depends(get_current_user),db: Session = Depends(get_db)):
    return db.scalars(select(OrderRow).where(user_id == current_user.id)).all()


@router.get("/db-check")
def db_check(db: Session = Depends(get_db)):
    db_name = db.execute(text("SELECT current_database()")).scalar()
    return {"connected": True, "database": db_name}

@router.get("/redis-check")
def redis_check():
    return {"connected": redis_client.ping()}

@router.post("/alerts", status_code= 201)
def place_alerts(alerts: AlertRequest, current_user: UserRow = Depends(get_current_user), db: Session = Depends(get_db)):
    ticker = alerts.symbol.upper()

    if ticker not in PRICES:
        raise HTTPException(status_code= 404, detail="Symbol not found")
    new_row = AlertRow(
        symbol = ticker,
        target_price = alerts.target_price,
        direction = alerts.direction,
        user_id = current_user.id
    )
    db.add(new_row)
    db.commit()
    db.refresh(new_row)
    return new_row

@router.get("/alerts")
def get_alerts(current_user: UserRow = Depends(get_current_user),db: Session = Depends(get_db)):
    return db.scalars(select(AlertRow).where(user_id == current_user.id)).all()

@router.put("/prices/{symbol}")
def priceupdate(
    symbol: str,
    new_price: PriceUpdate,
    db: Session = Depends(get_db),
):
    ticker = normalise_symbol(symbol)
    price = new_price.price

    redis_client.setex(
        f"quote:{ticker}", settings.quote_cache_ttl_seconds, str(price)
    )
    redis_client.setex(
        f"quote:stale:{ticker}", settings.stale_cache_ttl_seconds, str(price)
    )

    alerts = db.scalars(
        select(AlertRow).where(
            AlertRow.symbol == ticker,
            AlertRow.triggered == False,
        )
    ).all()
    triggered_ids = []
    for alert in alerts:
        if (alert.direction == "ABOVE" and price >= alert.target_price) or (
            alert.direction == "BELOW" and price <= alert.target_price
        ):
            alert.triggered = True
            triggered_ids.append(alert.id)

    db.commit()
    return {"symbol": ticker, "price": price, "triggered_alerts": triggered_ids}

@router.post("/auth/register", status_code= 201)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.scalar(select(UserRow).where(UserRow.email == body.email))
    if existing is not None:
        raise HTTPException(status_code= 409, detail="Email already registered")

    user = UserRow(
        email = body.email,
        hashed_password = hash_password(body.password)
    )

    db.add(user)
    db.flush()
    db.add(PortfolioRow(user_id = user.id, cash = Decimal("10000")))
    db.commit()
    db.refresh(user)
    
    return {"id": user.id, "email": user.email}


@router.post("/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(UserRow).where(UserRow.email==body.email))

    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=401, detail= "Invalid email or password")

    token = create_access_tokens(user.id)
    return {
        "access_token": token,
        "token_type": "bearer"
    }

@router.get("/auth/me")
def read_me(current_user: UserRow = Depends(get_current_user)):
    return{
        "id": current_user.id,
        "email": current_user.email
    }

@router.delete("/orders/{order_id}")
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: UserRow = Depends(get_current_user),
):
    pf = db.scalar(
        select(PortfolioRow)
        .where(PortfolioRow.user_id == current_user.id)
        .with_for_update()
    )

    order = db.scalar(
        select(OrderRow).where(
            OrderRow.id == order_id,
            OrderRow.user_id == current_user.id,
        )
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != "PENDING":
        raise HTTPException(
            status_code=400, detail="Only PENDING orders can be cancelled"
        )

    if order.side == "BUY":
        pf.reserved_cash -= order.limit_price * order.quantity
    else:
        holdings = db.scalar(
            select(PositionRow).where(
                PositionRow.user_id == current_user.id,
                PositionRow.symbol == order.symbol,
            )
        )
        holdings.reserved_quantity -= order.quantity

    order.status = "CANCELLED"
    db.commit()
    db.refresh(order)
    return order

    