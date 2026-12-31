"""Admin dashboard endpoints. Every route requires the admin role."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.database import get_db
from app.models import Role
from app.schemas.admin import (
    BookingOut,
    ConversationDetail,
    ConversationRow,
    HandoffOut,
    MessageOut,
    RefundDecision,
    RefundOut,
    StaffReply,
)
from app.services import admin
from app.services.agent.service import staff_active

router = APIRouter(
    prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_role(Role.ADMIN))]
)


@router.get("/conversations", response_model=list[ConversationRow])
def conversations(
    db: Session = Depends(get_db), limit: int = Query(100, le=500), offset: int = Query(0, ge=0)
):
    return admin.list_conversations(db, limit, offset)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation(conversation_id: str, db: Session = Depends(get_db)):
    """Full transcript, its handoffs, and whether staff have taken over."""
    return ConversationDetail(
        messages=admin.transcript(db, conversation_id),
        handoffs=admin.conversation_handoffs(db, conversation_id),
        with_staff=staff_active(db, conversation_id),
    )


@router.post("/conversations/{conversation_id}/messages", response_model=MessageOut)
def reply(conversation_id: str, body: StaffReply, db: Session = Depends(get_db)):
    """Write to the customer in their chat. The assistant pauses until resolved."""
    message = admin.staff_reply(db, conversation_id, body.content)
    if message is None:
        raise HTTPException(404, "Conversation not found.")
    return message


@router.post("/conversations/{conversation_id}/resolve", status_code=204)
def resolve_conversation(conversation_id: str, db: Session = Depends(get_db)) -> None:
    """Close the conversation's handoffs and give the chat back to the assistant."""
    admin.resolve_conversation(db, conversation_id)


@router.get("/handoffs", response_model=list[HandoffOut])
def handoffs(db: Session = Depends(get_db)):
    return admin.list_handoffs(db)


@router.post("/handoffs/{handoff_id}/resolve", status_code=204)
def resolve(handoff_id: int, db: Session = Depends(get_db)) -> None:
    if not admin.resolve_handoff(db, handoff_id):
        raise HTTPException(404, "Handoff not found.")


@router.get("/bookings", response_model=list[BookingOut])
def bookings(db: Session = Depends(get_db)):
    return admin.list_bookings(db)


@router.get("/refunds", response_model=list[RefundOut])
def refunds(db: Session = Depends(get_db)):
    return admin.list_refunds(db)


@router.post("/refunds/{refund_id}/decision", response_model=RefundOut)
def decide(refund_id: int, body: RefundDecision, db: Session = Depends(get_db)):
    """Approve or decline a refund that is waiting for a manager."""
    refund = admin.decide_refund(db, refund_id, body.approve)
    if refund is None:
        raise HTTPException(409, "This refund is not waiting for a decision.")
    return refund
