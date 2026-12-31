"""What the admin dashboard reads."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ConversationRow(Out):
    id: str
    created_at: datetime
    first_message: str
    messages: int
    open_handoffs: int
    # "assistant": the AI is handling it; "needs_staff": handed off, nobody replied yet;
    # "with_staff": office staff have taken over.
    status: str
    reason: str | None  # reason of the oldest open handoff


class MessageOut(Out):
    id: int
    role: str  # "user" | "assistant" | "staff"
    content: str
    created_at: datetime


class HandoffOut(Out):
    id: int
    conversation_id: str
    category: str
    reason: str
    summary: str
    contact: str | None
    resolved: bool
    created_at: datetime


class BookingOut(Out):
    id: int
    conversation_id: str
    customer_name: str
    phone: str
    address: str
    neighbourhood: str
    appliance: str
    brand: str
    fault: str
    visit_date: date
    window: str
    technician: str
    warranty: bool


class RefundOut(Out):
    id: int
    conversation_id: str
    order_id: str
    amount: Decimal
    reason: str
    status: str
    created_at: datetime


class ConversationDetail(BaseModel):
    messages: list[MessageOut]
    handoffs: list[HandoffOut]
    with_staff: bool


class StaffReply(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class RefundDecision(BaseModel):
    approve: bool
