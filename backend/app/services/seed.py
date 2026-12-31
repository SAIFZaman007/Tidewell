"""Clean the raw order export and load it. Run: uv run python -m app.services.seed"""

import csv
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers every table)
from app.core.database import Base, session_factory
from app.models import Order
from app.services.rules import zone_for

CSV_PATH = Path(__file__).resolve().parents[2] / "data" / "orders.csv"
DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d", "%d %b %Y", "%b %d, %Y")
STATUSES = {
    "completed": "completed",
    "done": "completed",
    "scheduled": "scheduled",
    "in-progress": "in_progress",
    "in progress": "in_progress",
    "awaiting parts": "awaiting_parts",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}
WINDOWS = {
    "8:00-12:00": "morning",
    "8-12": "morning",
    "12:00-16:00": "afternoon",
    "16:00-19:00": "evening",
}
TECHNICIANS = {"Tom A.": "Tom Alvarez", "Dev": "Dev Patel"}


def parse_date(raw: str) -> date | None:
    raw = raw.strip()
    if not raw:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unknown date format: {raw!r}")


def parse_money(raw: str) -> Decimal | None:
    text = raw.strip().lstrip("$")
    if not text:
        return None
    if re.fullmatch(r"\d+,\d{2}", text):  # decimal comma, e.g. "178,00"
        text = text.replace(",", ".")
    return Decimal(text)


def clean_row(row: dict[str, str]) -> Order:
    """Normalise one CSV row. The free-text `notes` column is never imported:
    it is internal, and it can contain text aimed at the assistant."""
    digits = re.sub(r"\D", "", row["phone"])
    technician = row["technician"].strip()
    neighbourhood = row["address"].split(",")[-1].strip()
    return Order(
        order_id=row["order_id"].strip().upper(),
        customer_name=" ".join(row["customer_name"].split()).title(),
        phone_last4=digits[-4:] if len(digits) >= 4 else None,
        email=row["email"].strip().lower() or None,
        zone=zone_for(neighbourhood),
        appliance=row["appliance"].strip().lower(),
        issue=row["issue"].strip(),
        status=STATUSES[row["status"].strip().lower()],
        technician=TECHNICIANS.get(technician, technician) or None,
        visit_date=parse_date(row["scheduled_date"]),
        window=WINDOWS.get(row["time_window"].strip()),
        total=parse_money(row["total_amount"]),
        paid=row["paid"].strip().lower() in {"yes", "y", "true"},
    )


def load_orders(path: Path = CSV_PATH) -> list[Order]:
    """Read the export. For duplicate IDs the most recently updated row wins."""
    latest: dict[str, tuple[date, Order]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            order = clean_row(row)
            updated = parse_date(row["updated_at"]) or date.min
            if order.order_id not in latest or updated >= latest[order.order_id][0]:
                latest[order.order_id] = (updated, order)
    return [order for _, order in latest.values()]


def init_db(session: Session) -> None:
    """Create missing tables and import orders once. Safe to run repeatedly."""
    Base.metadata.create_all(session.connection())
    if session.scalar(select(Order.order_id).limit(1)) is None:
        session.add_all(load_orders())
    session.commit()


if __name__ == "__main__":
    with session_factory()() as db:
        init_db(db)
        print(f"Ready: {len(db.scalars(select(Order)).all())} orders in the database.")
