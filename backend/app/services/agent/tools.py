"""The actions the model may request. Every check happens here, never in the model."""

import hmac
import re
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import utcnow
from app.models import Booking, Conversation, FailedVerification, Handoff, Order, Refund
from app.services import rules

MAX_FAILS_PER_CONVERSATION = 3
MAX_FAILS_PER_ORDER_PER_DAY = 5
HANDOFF_CATEGORIES = [
    "asked_for_human",
    "technician_complaint",
    "injury_or_damage",
    "legal_or_press",
    "refund",
    "not_in_documents",
    "upset_customer",
    "safety",
    "privacy_request",
    "change_booking",
    "verification_failed",
    "other",
]


def _schema(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


TEXT = {"type": "string"}
JOB = {
    "neighbourhood": TEXT,
    "appliance": {"type": "string", "enum": list(rules.APPLIANCES)},
    "brand": TEXT,
    "is_gas": {"type": "boolean", "description": "True if the appliance uses gas."},
}

TOOL_SCHEMAS = [
    _schema(
        "lookup_order",
        "Verify the customer and return the status of their order. Ask for the order ID and the "
        "last 4 digits of the phone number on it (or the email, if the order has no phone). "
        "Never invent these values.",
        {"order_id": TEXT, "phone_last4": TEXT, "email": TEXT},
        ["order_id"],
    ),
    _schema(
        "find_visit_slots",
        "List free visit windows. Call before offering any date.",
        {**JOB, "earliest_date": {"type": "string", "description": "YYYY-MM-DD"}},
        ["neighbourhood", "appliance", "brand", "is_gas"],
    ),
    _schema(
        "create_booking",
        "Book a visit. Call only after the customer has seen a summary of all details "
        "and clearly agreed.",
        {
            **JOB,
            "customer_name": TEXT,
            "phone": TEXT,
            "address": {"type": "string", "description": "Full street address"},
            "fault": TEXT,
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "window": {"type": "string", "enum": list(rules.WINDOWS)},
            "warranty": {"type": "boolean"},
        },
        [
            "customer_name",
            "phone",
            "address",
            "neighbourhood",
            "appliance",
            "brand",
            "is_gas",
            "fault",
            "date",
            "window",
        ],
    ),
    _schema(
        "request_refund",
        "Apply the refund policy to the order already verified in this chat.",
        {"same_fault_returned": {"type": "boolean"}, "reason": TEXT},
        ["same_fault_returned", "reason"],
    ),
    _schema(
        "handoff_to_office",
        "Pass the conversation to a person in the office.",
        {
            "category": {"type": "string", "enum": HANDOFF_CATEGORIES},
            "reason": {
                "type": "string",
                "description": "One short line for staff, under 12 words, e.g. "
                "'Wants to cancel Friday's visit'.",
            },
            "summary": {
                "type": "string",
                "description": "What the customer asked and what was already said.",
            },
            "contact": {"type": "string", "description": "Name and phone/email if given."},
        },
        ["category", "reason", "summary"],
    ),
]


class Toolbox:
    """Runs tool calls for one conversation."""

    def __init__(self, db: Session, conversation: Conversation, settings: Settings):
        self.db = db
        self.conversation = conversation
        self.now = settings.app_now

    def run(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        handler = getattr(self, f"_{name}", None)
        if handler is None:
            return {"error": "Unknown tool."}
        try:
            return handler(**arguments)
        except rules.RuleError as error:
            return {"error": str(error)}
        except (TypeError, ValueError):
            return {"error": "Some details are missing or in the wrong format."}

    def add_handoff(
        self, category: str, reason: str, summary: str, contact: str | None = None
    ) -> None:
        self.db.add(
            Handoff(
                conversation_id=self.conversation.id,
                category=category[:30],
                reason=_short(reason),
                summary=summary[:2000],
                contact=contact[:200] if contact else None,
            )
        )
        self.db.flush()

    # --- orders -----------------------------------------------------------

    def _lookup_order(self, order_id: str, phone_last4: str = "", email: str = "") -> dict:
        digits = re.sub(r"\D", "", order_id)
        order_id = f"TW-{digits}"[:16]
        if self.conversation.verified_order_id != order_id:
            if not phone_last4 and not email:
                return {"error": "Ask for the last 4 digits of the phone number on the order."}
            failure = self._verify(order_id, phone_last4, email)
            if failure:
                return failure
        return self._order_view(self.db.get(Order, order_id))

    def _verify(self, order_id: str, phone_last4: str, email: str) -> dict | None:
        """Return None on success. Every failure looks the same, so the chat never
        reveals whether an order exists."""
        recent = self.db.scalar(
            select(func.count())
            .select_from(FailedVerification)
            .where(
                FailedVerification.order_id == order_id,
                FailedVerification.created_at > utcnow() - timedelta(days=1),
            )
        )
        locked = (
            self.conversation.failed_verifications >= MAX_FAILS_PER_CONVERSATION
            or recent >= MAX_FAILS_PER_ORDER_PER_DAY
        )
        order = None if locked else self.db.get(Order, order_id)
        matched = False
        if order and order.phone_last4:
            matched = hmac.compare_digest(order.phone_last4.encode(), phone_last4.strip().encode())
        elif order and order.email:
            matched = hmac.compare_digest(order.email.encode(), email.strip().lower().encode())
        if matched:
            self.conversation.verified_order_id = order_id
            return None
        self.conversation.failed_verifications += 1
        self.db.add(FailedVerification(order_id=order_id))
        self.db.flush()
        return {
            "error": "Those details could not be verified. Do not say whether the order "
            "exists. Offer to check the details or pass this to the office."
        }

    def _order_view(self, order: Order) -> dict:
        view: dict[str, Any] = {
            "order_id": order.order_id,
            "appliance": order.appliance,
            "issue": order.issue,
            "status": order.status,
        }
        future = order.visit_date is not None and order.visit_date >= self.now.date()
        # Every date goes out with its weekday, so the model never has to work it out.
        if order.status == "scheduled" and future:
            view["visit_date"] = order.visit_date.isoformat()
            view["weekday"] = order.visit_date.strftime("%A")
            view["window"] = rules.WINDOWS.get(order.window or "")
        elif order.status == "completed":
            view["completed_on"] = order.visit_date.isoformat() if order.visit_date else None
            if order.visit_date:
                view["weekday"] = order.visit_date.strftime("%A")
            view["total"] = str(order.total) if order.total else None
            view["paid"] = order.paid
        elif order.status == "awaiting_parts":
            view["guidance"] = "Waiting for a part. Never give a visit date."
        elif order.status != "cancelled":
            view["guidance"] = "No confirmed next visit. The office must confirm the date."
        return view

    # --- bookings ---------------------------------------------------------

    def _find_visit_slots(
        self,
        neighbourhood: str,
        appliance: str,
        brand: str,
        is_gas: bool,
        earliest_date: str = "",
    ) -> dict:
        zone = rules.check_serviceable(neighbourhood, appliance, brand, is_gas)
        earliest = date.fromisoformat(earliest_date) if earliest_date else self.now.date()
        return {"slots": rules.find_slots(self.db, self.now, zone, appliance, earliest)}

    def _create_booking(
        self,
        customer_name: str,
        phone: str,
        address: str,
        neighbourhood: str,
        appliance: str,
        brand: str,
        is_gas: bool,
        fault: str,
        date: str,
        window: str,
        warranty: bool = False,
    ) -> dict:
        zone = rules.check_serviceable(neighbourhood, appliance, brand, is_gas)
        day = _parse_day(date)
        rules.check_slot(day, window, self.now)
        if len(re.sub(r"\D", "", phone)) < 7:
            raise rules.RuleError("A full phone number is needed.")
        if not all(value.strip() for value in (customer_name, address, brand, fault)):
            raise rules.RuleError("Name, address, brand and fault are all needed.")

        rules.lock_slot(self.db, day, window)
        existing = self.db.scalar(
            select(Booking).where(
                Booking.conversation_id == self.conversation.id,
                Booking.appliance == appliance,
                Booking.visit_date == day,
                Booking.window == window,
            )
        )
        if existing:
            return {"booking_reference": f"BK-{existing.id}", "already_booked": True}
        technician = rules.free_technician(self.db, day, window, zone, appliance)
        if technician is None:
            raise rules.RuleError("That window is full. Call find_visit_slots for other times.")

        booking = Booking(
            conversation_id=self.conversation.id,
            customer_name=customer_name.strip()[:120],
            phone=phone.strip()[:30],
            address=address.strip()[:250],
            neighbourhood=neighbourhood.strip()[:60],
            appliance=appliance,
            brand=brand.strip()[:60],
            fault=fault.strip()[:300],
            visit_date=day,
            window=window,
            technician=technician,
            warranty=warranty,
        )
        self.db.add(booking)
        self.db.flush()
        return {
            "booking_reference": f"BK-{booking.id}",
            "date": day.isoformat(),
            "weekday": day.strftime("%A"),
            "window": rules.WINDOWS[window],
            "travel_fee_usd": int(rules.TRAVEL_FEE[zone]),
            "same_day_surcharge": day == self.now.date(),
        }

    # --- refunds and handoffs ---------------------------------------------

    def _request_refund(self, same_fault_returned: bool, reason: str) -> dict:
        order_id = self.conversation.verified_order_id
        if not order_id:
            raise rules.RuleError("Verify the order with lookup_order first.")
        if not same_fault_returned:
            raise rules.RuleError(
                "The policy refunds only when the same fault has returned. For any other "
                "reason, pass it to the office with handoff_to_office (refund)."
            )
        existing = self.db.scalar(select(Refund).where(Refund.order_id == order_id))
        if existing:
            return {"status": existing.status, "already_requested": True}
        status, amount = rules.assess_refund(self.db.get(Order, order_id), self.now.date())
        self.db.add(
            Refund(
                conversation_id=self.conversation.id,
                order_id=order_id,
                amount=amount,
                reason=reason[:300],
                status=status,
            )
        )
        if status == "awaiting_manager":
            self.add_handoff(
                "refund",
                f"Refund above limit for {order_id} (${amount})",
                f"Customer reports the same fault returned: {reason}",
            )
            return {
                "status": status,
                "tell_customer": "A manager replies within 1 business day. Approval not promised.",
            }
        self.db.flush()
        return {
            "status": status,
            "amount_usd": str(amount),
            "tell_customer": "Refunded to the original payment method in 5 to 7 business days.",
        }

    def _handoff_to_office(
        self, category: str, reason: str, summary: str, contact: str = ""
    ) -> dict:
        if category not in HANDOFF_CATEGORIES:
            category = "other"
        self.add_handoff(category, reason, summary, contact or None)
        return {
            "handed_off": True,
            "tell_customer": "The office replies within one business day. Urgent: (555) 010-0100.",
        }


def _short(reason: str, limit: int = 120) -> str:
    """Keep the handoff reason to one short line, so the office can scan the list."""
    line = " ".join(reason.split()) or "No reason given"
    return line if len(line) <= limit else line[: limit - 1].rstrip() + "…"


def _parse_day(value: str) -> date:
    """`create_booking` has an argument named `date`, which hides the type there."""
    return date.fromisoformat(value)
