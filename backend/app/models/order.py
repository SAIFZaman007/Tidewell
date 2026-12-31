"""Repair orders imported from the client's export."""

from datetime import date
from decimal import Decimal

from sqlalchemy import Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Order(Base):
    """A repair order. Stores only what support needs: no address, full phone or notes."""

    __tablename__ = "orders"

    order_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    customer_name: Mapped[str] = mapped_column(String(120))
    phone_last4: Mapped[str | None] = mapped_column(String(4))
    email: Mapped[str | None] = mapped_column(String(200))
    zone: Mapped[str | None] = mapped_column(String(1))
    appliance: Mapped[str] = mapped_column(String(40))
    issue: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20))
    technician: Mapped[str | None] = mapped_column(String(60))
    visit_date: Mapped[date | None]
    window: Mapped[str | None] = mapped_column(String(10))
    total: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    paid: Mapped[bool]
