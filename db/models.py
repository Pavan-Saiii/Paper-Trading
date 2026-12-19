from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import Numeric, ForeignKey, UniqueConstraint,func,DateTime,String
from decimal import Decimal
from datetime import datetime


class Base(DeclarativeBase):
    pass


class OrderRow(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    symbol: Mapped[str]
    side: Mapped[str]
    quantity: Mapped[Decimal] = mapped_column(Numeric(12,2))
    order_type: Mapped[str] = mapped_column(String(10), server_default="MARKET")
    status: Mapped[str] = mapped_column(
        String(20), server_default="FILLED", index=True
    )
    limit_price: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    filled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True),
    server_default=func.now(),
    )


class PortfolioRow(Base):
    __tablename__ = "portfolios"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique= True)
    cash: Mapped[Decimal] = mapped_column(Numeric(12,2))
    reserved_cash: Mapped[Decimal] = mapped_column(Numeric(12,2),default=Decimal("0.00"),server_default="0.00")


class PositionRow(Base):
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("user_id", "symbol"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    symbol: Mapped[str]
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    reserved_quantity: Mapped[int] = mapped_column(
        default=0,
        server_default="0",
    )


class AlertRow(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    symbol: Mapped[str]
    target_price: Mapped[Decimal] = mapped_column(Numeric(12,2))
    direction: Mapped[str]
    triggered: Mapped[bool] = mapped_column(default= False)

class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True, index= True)
    hashed_password: Mapped[str]