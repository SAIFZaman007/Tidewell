"""Read and update operations behind the admin dashboard."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Booking, Conversation, Handoff, Message, Refund
from app.schemas.admin import ConversationRow
from app.services.agent.service import staff_active


def list_conversations(db: Session, limit: int, offset: int) -> list[ConversationRow]:
    chats = db.scalars(
        select(Conversation).order_by(Conversation.created_at.desc()).limit(limit).offset(offset)
    ).all()
    rows = []
    for chat in chats:
        mine = Message.conversation_id == chat.id
        open_handoffs = _open_handoffs(db, chat.id)
        first = db.scalar(select(Message.content).where(mine).order_by(Message.id).limit(1))
        rows.append(
            ConversationRow(
                id=chat.id,
                created_at=chat.created_at,
                first_message=(first or "")[:140],
                messages=db.scalar(select(func.count()).select_from(Message).where(mine)),
                open_handoffs=len(open_handoffs),
                status=_status(db, chat.id, open_handoffs),
                reason=open_handoffs[0].reason if open_handoffs else None,
            )
        )
    return rows


def _status(db: Session, conversation_id: str, open_handoffs: Sequence[Handoff]) -> str:
    if not open_handoffs:
        return "assistant"
    return "with_staff" if staff_active(db, conversation_id) else "needs_staff"


def _open_handoffs(db: Session, conversation_id: str) -> Sequence[Handoff]:
    return db.scalars(
        select(Handoff)
        .where(Handoff.conversation_id == conversation_id, Handoff.resolved.is_(False))
        .order_by(Handoff.id)
    ).all()


def transcript(db: Session, conversation_id: str) -> Sequence[Message]:
    return db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)
    ).all()


def conversation_handoffs(db: Session, conversation_id: str) -> Sequence[Handoff]:
    return db.scalars(
        select(Handoff).where(Handoff.conversation_id == conversation_id).order_by(Handoff.id)
    ).all()


def staff_reply(db: Session, conversation_id: str, content: str) -> Message | None:
    """Office staff write in the customer's chat; the assistant then stays quiet until the
    handoffs are resolved. Writing in a chat that was never handed off opens a handoff, so
    the conversation is always visibly with staff while they are in it."""
    if db.get(Conversation, conversation_id) is None:
        return None
    if not _open_handoffs(db, conversation_id):
        db.add(
            Handoff(
                conversation_id=conversation_id,
                category="staff_joined",
                reason="Staff joined the chat",
                summary="Office staff started writing in this chat.",
            )
        )
        db.flush()
    message = Message(conversation_id=conversation_id, role="staff", content=content.strip())
    db.add(message)
    db.commit()
    return message


def resolve_conversation(db: Session, conversation_id: str) -> int:
    """Resolve every open handoff: the assistant answers the customer again."""
    handoffs = _open_handoffs(db, conversation_id)
    for handoff in handoffs:
        handoff.resolved = True
    db.commit()
    return len(handoffs)


def decide_refund(db: Session, refund_id: int, approve: bool) -> Refund | None:
    """A manager's decision on a refund above the assistant's limit. Only refunds that
    are waiting can be decided, so a decision is never changed silently."""
    refund = db.get(Refund, refund_id)
    if refund is None or refund.status != "awaiting_manager":
        return None
    refund.status = "approved" if approve else "declined"
    db.commit()
    return refund


def list_handoffs(db: Session) -> Sequence[Handoff]:
    return db.scalars(
        select(Handoff).order_by(Handoff.resolved, Handoff.id.desc()).limit(500)
    ).all()


def resolve_handoff(db: Session, handoff_id: int) -> bool:
    handoff = db.get(Handoff, handoff_id)
    if handoff is None:
        return False
    handoff.resolved = True
    db.commit()
    return True


def list_bookings(db: Session) -> Sequence[Booking]:
    return db.scalars(select(Booking).order_by(Booking.visit_date, Booking.id).limit(500)).all()


def list_refunds(db: Session) -> Sequence[Refund]:
    return db.scalars(select(Refund).order_by(Refund.id.desc()).limit(500)).all()
