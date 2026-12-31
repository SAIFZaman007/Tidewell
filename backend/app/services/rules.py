"""Business rules from the client's documents, enforced in code, not only in the prompt."""

from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import Booking, Order

ZONES = {
    "A": ("Harlow Bay Central", "Eastgate", "Marlow Heights"),
    "B": ("Pinecrest", "Old Harbor", "Fenwick"),
}
APPLIANCES = (
    "washing machine",
    "dryer",
    "dishwasher",
    "refrigerator",
    "freezer",
    "electric oven",
    "electric cooktop",
    "built-in microwave",
)
UNSUPPORTED_BRANDS = ("vellmar", "osterby")
WINDOWS = {"morning": "8:00-12:00", "afternoon": "12:00-16:00", "evening": "16:00-19:00"}
# Only the dated closures are listed; "national public holidays" are not named in the documents.
HOLIDAYS = {date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1)}
BOOKING_HORIZON_DAYS = 60
JOBS_PER_WINDOW = 2

# name: (zones, appliances, weekdays with Monday=0). Specialists come first so that
# the all-rounder stays free for jobs only he can take.
TECHNICIANS = {
    "Tom Alvarez": ("A", {"washing machine", "dryer", "dishwasher"}, range(0, 5)),
    "Grace Lin": ("AB", {"refrigerator", "freezer"}, range(0, 6)),
    "Dev Patel": ("AB", {"electric oven", "electric cooktop", "built-in microwave"}, range(1, 6)),
    "Sam Okafor": ("AB", set(APPLIANCES), range(0, 4)),
}

DIAGNOSTIC_FEE = Decimal("79")
TRAVEL_FEE = {"A": Decimal("0"), "B": Decimal("25")}
AGENT_REFUND_LIMIT = Decimal("150")
REFUND_WINDOW_DAYS = 14


class RuleError(ValueError):
    """A request that breaks a business rule. The message is safe to show the model."""


def zone_for(neighbourhood: str) -> str | None:
    wanted = neighbourhood.strip().lower()
    return next((z for z, names in ZONES.items() if wanted in (n.lower() for n in names)), None)


def check_serviceable(neighbourhood: str, appliance: str, brand: str, is_gas: bool) -> str:
    """Return the zone, or explain why Tidewell cannot take the job."""
    if is_gas:
        raise RuleError("Tidewell does not repair any gas appliance.")
    if appliance not in APPLIANCES:
        raise RuleError(f"Tidewell does not repair this appliance: {appliance}.")
    if any(name in brand.lower() for name in UNSUPPORTED_BRANDS):
        raise RuleError("Tidewell is not certified to repair Vellmar or Osterby appliances.")
    zone = zone_for(neighbourhood)
    if zone is None:
        raise RuleError(f"{neighbourhood} is outside the service area.")
    return zone


def check_slot(day: date, window: str, now: datetime) -> None:
    today = now.date()
    if window not in WINDOWS:
        raise RuleError("Unknown visit window.")
    if not today <= day <= today + timedelta(days=BOOKING_HORIZON_DAYS):
        raise RuleError(f"Bookings can be made up to {BOOKING_HORIZON_DAYS} days ahead.")
    if day.weekday() == 6:
        raise RuleError("There are no visits on Sunday.")
    if day.weekday() == 5 and window == "evening":
        raise RuleError("Saturday has no evening window.")
    if day in HOLIDAYS:
        raise RuleError("Tidewell is closed on that date.")
    if day == today and (now.hour >= 10 or window == "morning"):
        raise RuleError("Same-day visits need a request before 10:00, for a later window.")


def free_technician(db: Session, day: date, window: str, zone: str, appliance: str) -> str | None:
    for name, (zones, skills, weekdays) in TECHNICIANS.items():
        if zone not in zones or appliance not in skills or day.weekday() not in weekdays:
            continue
        jobs = 0
        for model, extra in ((Order, [Order.status == "scheduled"]), (Booking, [])):
            jobs += db.scalar(
                select(func.count())
                .select_from(model)
                .where(
                    model.technician == name,
                    model.visit_date == day,
                    model.window == window,
                    *extra,
                )
            )
        if jobs < JOBS_PER_WINDOW:
            return name
    return None


def find_slots(
    db: Session, now: datetime, zone: str, appliance: str, earliest: date, limit: int = 4
) -> list[dict[str, str]]:
    slots: list[dict[str, str]] = []
    day = max(earliest, now.date())
    while len(slots) < limit and day <= now.date() + timedelta(days=BOOKING_HORIZON_DAYS):
        for window, hours in WINDOWS.items():
            try:
                check_slot(day, window, now)
            except RuleError:
                continue
            if free_technician(db, day, window, zone, appliance):
                slots.append(
                    {
                        "date": day.isoformat(),
                        "weekday": day.strftime("%A"),
                        "window": window,
                        "hours": hours,
                    }
                )
        day += timedelta(days=1)
    return slots[:limit]


def lock_slot(db: Session, day: date, window: str) -> None:
    """Serialise bookings for one slot until commit, so two chats cannot overfill it."""
    db.execute(text("select pg_advisory_xact_lock(hashtext(:key))"), {"key": f"{day}:{window}"})


def assess_refund(order: Order, today: date) -> tuple[str, Decimal]:
    """Return ("approved" | "awaiting_manager", amount) or raise RuleError."""
    if order.status != "completed" or not order.paid or not order.total or not order.visit_date:
        raise RuleError("Only a completed and paid repair can be refunded.")
    if (today - order.visit_date).days > REFUND_WINDOW_DAYS:
        raise RuleError(
            "The 14-day refund period has passed. Offer a free warranty visit if it applies."
        )
    # The limit applies to the order total (conservative reading of the policy).
    if order.total > AGENT_REFUND_LIMIT:
        return "awaiting_manager", order.total
    if order.total <= DIAGNOSTIC_FEE:
        raise RuleError("This order holds only non-refundable fees. Hand it to the office.")
    # A completed repair had its diagnostic fee waived; travel fees are never refunded.
    return "approved", order.total - TRAVEL_FEE.get(order.zone or "", Decimal("0"))
