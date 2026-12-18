from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from decimal import Decimal
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError

from api.schemas import OrderRequest, AlertRequest, PriceUpdateRequest, RegisterRequest, LoginRequest
from core.config import settings
from db.models import OrderRow, PortfolioRow, PositionRow, AlertRow, UserRow
from db.session import get_db
from db.redis import redis_client
from core.security import hash_password,verify_password, create_access_tokens, decode_access_tokens
from services.market_data import fetch_live_price,SymbolNotFoundError,MarketFeedUnavailableError,get_quote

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
def place_order(order: OrderRequest, db: Session = Depends(get_db),current_user: UserRow = Depends(get_current_user)):
    ticker = order.symbol.upper()
    try:
        ticker, price, _ = get_quote(order.symbol,allow_stale= False)
    except SymbolNotFoundError as exc:
        raise HTTPException(status_code=404,detail= str(exc))
    except MarketFeedUnavailableError as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    
    total = price * order.quantity
    pf = db.scalar(
        select(PortfolioRow)
        .where(PortfolioRow.user_id == current_user.id)
        .with_for_update()
    )
    holdings = db.scalar(
        select(PositionRow).where(PositionRow.user_id == current_user.id, PositionRow.symbol == ticker)
    )

    if order.side == "BUY":
        if total > pf.cash:
            raise HTTPException(status_code=400, detail="Insufficient balance")
        pf.cash -= total
        if holdings is None:
            db.add(PositionRow(user_id=current_user.id, symbol=ticker, quantity=order.quantity))
        else:
            holdings.quantity += order.quantity
    else:  # SELL
        owned = holdings.quantity if holdings else 0
        if order.quantity > owned:
            raise HTTPException(status_code=400, detail="Insufficient shares")
        pf.cash += total3
        remaining = owned - order.quantity
        if remaining == 0:
            db.delete(holdings)
        else:
            holdings.quantity = remaining

    new_row = OrderRow(
        user_id=current_user.id,
        symbol=ticker,
        quantity=order.quantity,
        side=order.side,
        total=total,
        price=price
    )
    db.add(new_row)
    db.commit()
    db.refresh(new_row)
    return new_row


@router.get("/portfolio")
def portfolio(current_user: UserRow = Depends(get_current_user),db: Session = Depends(get_db)):
    pf = db.scalar(select(PortfolioRow).where(PortfolioRow.user_id == current_user.id))
    holdings = db.scalars(
        select(PositionRow).where(PositionRow.user_id == current_user.id)
        ).all()
    return {
        "cash": pf.cash,
        "positions": {row.symbol: row.quantity for row in holdings},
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
def priceupdate(symbol: str, body: PriceUpdateRequest, db:Session = Depends(get_db)):
    ticker = symbol.upper()
    if ticker not in PRICES:
        raise HTTPException(status_code=404, detail="Symbol not found")
        
    PRICES[ticker] = body.price
    cache.delete(f"quote:{ticker}")

    active_alerts = db.scalars(select(AlertRow).where(AlertRow.symbol == ticker, AlertRow.triggered == False).with_for_update()).all()
    fired = []

    for alert in active_alerts:
        if (alert.direction == "ABOVE" and body.price >= alert.target_price) or (alert.direction == "BELOW" and body.price <= alert.target_price):
            alert.triggered = True
            fired.append(alert)
    db.commit()
    return {
        "symbol": ticker,
        "new_price": body.price,
        "triggered_alerts": fired
    }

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
    