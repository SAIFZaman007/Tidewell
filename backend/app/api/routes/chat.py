"""Public chat endpoints. History is stored on the server; the browser sends one message.

POST /api/chat            one reply as JSON (simple clients, scripts)
POST /api/chat/stream     the same, streamed as server-sent events (the website uses this)
GET  /api/chat/{id}/messages?after=N   new messages, including replies from office staff

The conversation id is a random UUID that only the customer's browser knows; it is what
gives access to the conversation.
"""

import json
import queue
import threading
from collections.abc import Iterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_db, session_factory
from app.core.rate_limit import client_ip, limiter
from app.models import Conversation, Message
from app.schemas.chat import ChatMessage, ChatRequest, ChatResponse, ChatUpdates
from app.services.agent.service import reply_to, staff_active

router = APIRouter(prefix="/api/chat", tags=["chat"])


def get_session_maker() -> sessionmaker[Session]:
    """The streaming reply runs in a worker thread with its own session (tests override)."""
    return session_factory()


def _open_conversation(
    body: ChatRequest, request: Request, db: Session, settings: Settings
) -> tuple[Conversation, str]:
    """Rate limits, input checks and the conversation (created on the first message)."""
    limiter.check(f"chat:{client_ip(request)}", settings.chat_per_minute, 60)
    limiter.check("chat:all", settings.chat_per_day, 86_400)
    text = body.message.strip()
    if not text:
        raise HTTPException(422, "Message is empty.")
    if body.conversation_id:
        conversation = db.get(Conversation, str(body.conversation_id))
        if conversation is None:
            raise HTTPException(404, "Conversation not found.")
        sent = db.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation.id, Message.role == "user")
        )
        if sent >= settings.max_messages_per_conversation:
            raise HTTPException(429, "This chat is very long. Please call (555) 010-0100.")
    else:
        conversation = Conversation()
        db.add(conversation)
    db.commit()
    return conversation, text


@router.post("", response_model=ChatResponse)
def chat(
    body: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatResponse:
    conversation, text = _open_conversation(body, request, db, settings)
    reply = reply_to(db, conversation, text, settings)
    return ChatResponse(conversation_id=conversation.id, reply=reply, with_staff=reply is None)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/stream")
def chat_stream(
    body: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    make_session: sessionmaker[Session] = Depends(get_session_maker),
) -> StreamingResponse:
    """Events: start {conversation_id}, status {text}, delta {text},
    done {reply, with_staff, last_id}, error {detail}."""
    conversation, text = _open_conversation(body, request, db, settings)
    conversation_id = conversation.id
    events: queue.Queue[str | None] = queue.Queue()

    def work() -> None:
        # The model call runs here, so events can be sent while it is still working.
        try:
            with make_session() as session:
                chat_row = session.get(Conversation, conversation_id)
                reply = reply_to(
                    session,
                    chat_row,
                    text,
                    settings,
                    on_event=lambda kind, value: events.put(
                        _sse("delta" if kind == "text" else "status", {"text": value})
                    ),
                )
                last_id = session.scalar(
                    select(func.max(Message.id)).where(Message.conversation_id == conversation_id)
                )
                events.put(
                    _sse("done", {"reply": reply, "with_staff": reply is None, "last_id": last_id})
                )
        except Exception:  # reply_to already handles model errors; this is a last resort
            events.put(_sse("error", {"detail": "Something went wrong. Please try again."}))
        finally:
            events.put(None)

    def stream() -> Iterator[str]:
        yield _sse("start", {"conversation_id": conversation_id})
        threading.Thread(target=work, daemon=True).start()
        while (item := events.get()) is not None:
            yield item

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        # No caching or proxy buffering, so each event reaches the browser at once.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{conversation_id}/messages", response_model=ChatUpdates)
def updates(
    conversation_id: UUID,
    request: Request,
    after: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> ChatUpdates:
    """Messages newer than `after`, so the chat can show replies from office staff.
    after=0 returns the whole conversation (used to restore a chat after a reload)."""
    limiter.check(f"poll:{client_ip(request)}", 120, 60)
    conversation_id = str(conversation_id)
    if db.get(Conversation, conversation_id) is None:
        raise HTTPException(404, "Conversation not found.")
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.id > after)
        .order_by(Message.id)
        .limit(200)
    ).all()
    return ChatUpdates(
        messages=[ChatMessage.model_validate(row) for row in rows],
        with_staff=staff_active(db, conversation_id),
    )
