"""One chat turn: call the model, run the tools it asks for, store the reply.

While a turn runs, `on_event(kind, text)` reports progress so the chat can show it live:
  ("status", "Checking your order")  when a tool starts
  ("text", "...")                   each piece of the answer as the model writes it
"""

import logging
import time
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Conversation, Handoff, Message
from app.services.agent.llm import Provider, provider_for
from app.services.agent.prompt import STAFF_PREFIX, build_prompt
from app.services.agent.reply_filter import ReplyFilter
from app.services.agent.tools import TOOL_SCHEMAS, Toolbox

log = logging.getLogger(__name__)

MAX_STEPS = 6
TOOL_NAMES = tuple(tool["name"] for tool in TOOL_SCHEMAS)
FALLBACK = (
    "Sorry, I could not complete that. I have passed this chat to our office, who reply "
    "within one business day. If it is urgent, call (555) 010-0100."
)
# What the customer sees while a tool runs.
TOOL_STATUS = {
    "lookup_order": "Checking your order",
    "find_visit_slots": "Looking for free visit times",
    "create_booking": "Booking your visit",
    "request_refund": "Checking the refund policy",
    "handoff_to_office": "Passing this to our office",
}

EventSink = Callable[[str, str], None]


def _ignore(_kind: str, _text: str) -> None:
    pass


def staff_active(db: Session, conversation_id: str) -> bool:
    """True while office staff have taken over: a staff member has written since the
    oldest handoff that is still open. Resolving the handoffs gives the chat back to the
    assistant."""
    open_since = db.scalar(
        select(func.min(Handoff.created_at)).where(
            Handoff.conversation_id == conversation_id, Handoff.resolved.is_(False)
        )
    )
    if open_since is None:
        return False
    last_staff = db.scalar(
        select(func.max(Message.created_at)).where(
            Message.conversation_id == conversation_id, Message.role == "staff"
        )
    )
    return last_staff is not None and last_staff >= open_since


def model_history(messages: list[Message]) -> list[dict[str, str]]:
    """Stored messages in the shape every provider accepts: only "user" and "assistant"
    roles, alternating. Staff messages become assistant messages marked as from the
    office, and messages in a row from the same side are joined."""
    history: list[dict[str, str]] = []
    for message in messages:
        role = "user" if message.role == "user" else "assistant"
        content = message.content
        if message.role == "staff":
            content = f"{STAFF_PREFIX} {content}"
        if history and history[-1]["role"] == role:
            history[-1]["content"] += f"\n\n{content}"
        else:
            history.append({"role": role, "content": content})
    return history


def reply_to(
    db: Session,
    conversation: Conversation,
    text: str,
    settings: Settings,
    provider: Provider | None = None,
    on_event: EventSink = _ignore,
) -> str | None:
    """Handle one customer message and return the assistant's reply. Commits.
    Returns None when office staff have taken over the chat: the message is stored for
    them and the assistant stays quiet. `provider` defaults to the configured one."""
    history = db.scalars(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)
    ).all()
    db.add(Message(conversation_id=conversation.id, role="user", content=text))
    db.commit()  # keep the customer's message even if the model call fails
    if staff_active(db, conversation.id):
        return None

    messages = model_history([*history, Message(role="user", content=text)])
    toolbox = Toolbox(db, conversation, settings)
    try:
        provider = provider or provider_for(settings)
        if provider is None:
            raise RuntimeError("No AI API key is set (Anthropic, OpenAI or Gemini).")
        answer = _run(provider, settings, conversation, toolbox, messages, on_event)
    except Exception:
        log.exception("Agent turn failed for conversation %s", conversation.id)
        db.rollback()
        answer = ""
    if not answer:
        toolbox.add_handoff("other", "Assistant could not answer", f"Customer wrote: {text}")
        answer = FALLBACK
    db.add(Message(conversation_id=conversation.id, role="assistant", content=answer))
    db.commit()
    return answer


def _run(
    provider: Provider,
    settings: Settings,
    conversation: Conversation,
    toolbox: Toolbox,
    messages: list[dict],
    on_event: EventSink,
) -> str:
    """Let the model call tools until it answers in text, at most MAX_STEPS times.
    Text written before a tool call is kept, so the streamed text and the stored answer
    are always the same. Tool syntax written as text is removed (see reply_filter.py)."""
    session = provider.open(
        build_prompt(settings.app_now, conversation.verified_order_id), messages, TOOL_SCHEMAS
    )
    timer = _TurnTimer(provider)
    written: list[str] = []
    for _ in range(MAX_STEPS):
        reply = ReplyFilter(TOOL_NAMES, on_event, new_paragraph=bool(written))

        def forward(piece: str, reply: ReplyFilter = reply) -> None:
            timer.first_text()
            reply.feed(piece)

        with timer.model():
            turn = session.step(forward)
        text = reply.close()
        if reply.removed:
            log.warning("Removed tool syntax from a reply by %s", timer.label)
        conversation.input_tokens += turn.input_tokens
        conversation.output_tokens += turn.output_tokens
        if text:
            written.append(text)
        if not turn.tool_calls:
            if reply.removed and not text:
                continue  # it wrote a call instead of making one, and nothing else: ask again
            timer.report()
            return "\n\n".join(written)
        results = []
        with timer.tools():
            for call in turn.tool_calls:
                on_event("status", TOOL_STATUS.get(call.name, "Working on it"))
                results.append((call, toolbox.run(call.name, call.arguments)))
            toolbox.db.commit()  # each completed action is durable
        session.add_tool_results(results)
    timer.report()
    return ""


class _TurnTimer:
    """Logs where one turn's time went, for example:
    "turn 2.41s | first words 1.95s | model 1.80s in 2 calls | tools 0.04s | openai/gpt-5.6-luna"
    Model time is waiting for the AI provider; tools are our own code and database."""

    def __init__(self, provider: Provider) -> None:
        self.label = f"{provider.name}/{provider.model}"
        self.start = time.perf_counter()
        self.first: float | None = None
        self.spent = {"model": 0.0, "tools": 0.0}
        self.calls = 0

    def first_text(self) -> None:
        if self.first is None:
            self.first = time.perf_counter() - self.start

    def model(self) -> "_Span":
        self.calls += 1
        return _Span(self.spent, "model")

    def tools(self) -> "_Span":
        return _Span(self.spent, "tools")

    def report(self) -> None:
        first = f"{self.first:.2f}s" if self.first is not None else "none"
        log.info(
            "turn %.2fs | first words %s | model %.2fs in %d calls | tools %.2fs | %s",
            time.perf_counter() - self.start,
            first,
            self.spent["model"],
            self.calls,
            self.spent["tools"],
            self.label,
        )


class _Span:
    """Adds the time spent inside a `with` block to one bucket of a turn's timing."""

    def __init__(self, spent: dict[str, float], key: str) -> None:
        self.spent, self.key = spent, key

    def __enter__(self) -> None:
        self.began = time.perf_counter()

    def __exit__(self, *_: object) -> None:
        self.spent[self.key] += time.perf_counter() - self.began
