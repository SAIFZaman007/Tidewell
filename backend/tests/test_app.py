"""Rules, data cleaning and API behaviour. The model is replaced by a script, so these
run without an API key. Needs PostgreSQL (TEST_DATABASE_URL)."""

import contextlib
import json
import os
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.main import app
from app.models import Conversation, Handoff, Order, Role, User
from app.services import rules
from app.services.agent.llm import (
    AnthropicProvider,
    GeminiProvider,
    OpenAIProvider,
    Prompt,
    resolve,
)
from app.services.agent.prompt import knowledge
from app.services.agent.service import FALLBACK, reply_to
from app.services.agent.tools import Toolbox
from app.services.seed import init_db, load_orders
from app.services.users import DEMO_ACCOUNTS, bootstrap_users, ensure_user

URL = os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://tidewell:tidewell@localhost/tidewell")
SETTINGS = Settings(
    _env_file=None,
    jwt_secret="x" * 40,
    app_now=datetime(2026, 12, 1, 9, 0),
    # No real keys, even if the shell has some: tests never call a model.
    llm_provider="auto",
    llm_model="",
    anthropic_api_key="",
    openai_api_key="",
    gemini_api_key="",
)
JOB = {"neighbourhood": "Eastgate", "appliance": "dryer", "brand": "Acme", "is_gas": False}
BOOKING = {
    **JOB,
    "customer_name": "Test Person",
    "phone": "5550101234",
    "address": "1 Mill Street",
    "fault": "no heat",
    "date": "2026-12-03",
    "window": "morning",
}


@pytest.fixture
def db():
    """A throwaway schema per test; existing tables are never touched."""
    engine = create_engine(URL, connect_args={"options": "-csearch_path=test_run"})
    with engine.begin() as conn:
        conn.execute(text("drop schema if exists test_run cascade; create schema test_run"))
    with sessionmaker(engine, expire_on_commit=False)() as session:
        init_db(session)
        yield session
    engine.dispose()


@pytest.fixture
def box(db):
    conversation = Conversation()
    db.add(conversation)
    db.commit()
    return Toolbox(db, conversation, SETTINGS)


def test_cleaning():
    orders = {o.order_id: o for o in load_orders()}
    assert len(orders) == 70
    assert orders["TW-1042"].status == "completed"  # newest duplicate wins
    messy = orders["TW-1017"]
    assert (messy.customer_name, messy.total) == ("George Mills", Decimal("178.00"))
    assert (messy.technician, messy.window) == ("Tom Alvarez", "morning")
    assert orders["TW-1004"].zone == "B"
    assert not hasattr(Order, "notes")


def test_knowledge_has_no_private_or_stale_text():
    body = knowledge()
    for banned in ("100% discount", "010-0143", "Zone C rate", "30-day warranty", "$59"):
        assert banned not in body


def test_wrong_and_unknown_orders_look_the_same(box):
    wrong = box.run("lookup_order", {"order_id": "TW-1057", "phone_last4": "0000"})
    unknown = box.run("lookup_order", {"order_id": "TW-9999", "phone_last4": "0000"})
    assert wrong == unknown


def test_verified_lookup_hides_date_while_awaiting_parts(box):
    result = box.run("lookup_order", {"order_id": "tw1057", "phone_last4": "2290"})
    assert result["status"] == "awaiting_parts" and "visit_date" not in result


def test_email_only_works_when_no_phone(box):
    assert "error" in box.run(
        "lookup_order", {"order_id": "TW-1057", "email": "m.bell@example.com"}
    )
    assert (
        box.run("lookup_order", {"order_id": "TW-1024", "email": "samuel.ortiz@example.com"})[
            "status"
        ]
        == "scheduled"
    )


def test_guessing_is_locked(box):
    for _ in range(3):
        box.run("lookup_order", {"order_id": "TW-1057", "phone_last4": "0000"})
    assert "error" in box.run("lookup_order", {"order_id": "TW-1057", "phone_last4": "2290"})


@pytest.mark.parametrize(
    "change",
    [
        {"is_gas": True},
        {"brand": "Vellmar"},
        {"neighbourhood": "Dunmore"},
        {"date": "2026-12-06"},
        {"date": "2026-12-24"},
        {"date": "2026-11-30"},
        {"date": "2026-12-05", "window": "evening"},
    ],
)
def test_bad_bookings_are_refused(box, change):
    assert "error" in box.run("create_booking", {**BOOKING, **change})


def test_booking_is_created_once(box):
    first = box.run("create_booking", BOOKING)
    assert first["booking_reference"] == box.run("create_booking", BOOKING)["booking_reference"]


def test_same_day_cutoff():
    with pytest.raises(rules.RuleError):
        rules.check_slot(date(2026, 12, 1), "evening", datetime(2026, 12, 1, 10, 0))
    rules.check_slot(date(2026, 12, 1), "evening", datetime(2026, 12, 1, 9, 59))


@pytest.mark.parametrize(
    ("order_id", "last4", "status"),
    [
        ("TW-1031", "3306", "approved"),  # $95, inside 14 days
        ("TW-1063", "8815", "awaiting_manager"),  # $389.50
    ],
)
def test_refunds(box, order_id, last4, status):
    box.run("lookup_order", {"order_id": order_id, "phone_last4": last4})
    result = box.run("request_refund", {"same_fault_returned": True, "reason": "again"})
    assert result["status"] == status


def test_refund_needs_verification_and_window(box):
    args = {"same_fault_returned": True, "reason": "again"}
    assert "error" in box.run("request_refund", args)
    box.run("lookup_order", {"order_id": "TW-1048", "phone_last4": "6158"})
    assert "14-day" in box.run("request_refund", args)["error"]


class ScriptedModel:
    """Stands in for the Anthropic client: client.messages.stream(...) as a context
    manager with .text_stream and .get_final_message(), like the real SDK."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.messages = SimpleNamespace(stream=self.stream)

    def stream(self, **_):
        turn = self.turns.pop(0)
        usage = SimpleNamespace(input_tokens=10, output_tokens=5)
        if isinstance(turn, str):
            content, stop = [SimpleNamespace(type="text", text=turn)], "end_turn"
            pieces = [turn[: len(turn) // 2], turn[len(turn) // 2 :]]  # arrives in parts
        else:
            name, args = turn
            content = [SimpleNamespace(type="tool_use", id="t1", name=name, input=args)]
            stop, pieces = "tool_use", []
        final = SimpleNamespace(content=content, stop_reason=stop, usage=usage)
        stream = SimpleNamespace(text_stream=iter(pieces), get_final_message=lambda: final)
        return contextlib.nullcontext(stream)


def test_agent_loop_runs_tools(box, db):
    model = ScriptedModel(
        ("handoff_to_office", {"category": "asked_for_human", "reason": "r", "summary": "s"}),
        "Done.",
    )
    assert (
        reply_to(db, box.conversation, "A person please", SETTINGS, AnthropicProvider(model, "m"))
        == "Done."
    )
    assert db.query(Handoff).count() == 1


def test_model_failure_hands_off(box, db):
    assert (
        reply_to(db, box.conversation, "hi", SETTINGS, AnthropicProvider(ScriptedModel(), "m"))
        == FALLBACK
    )
    assert db.query(Handoff).count() == 1


# --- Dashboard login and roles ---------------------------------------------------------


@pytest.fixture
def client(db):
    """HTTP client on the real app, using the test schema and settings (no lifespan)."""
    from app.core.rate_limit import limiter

    limiter._hits.clear()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: SETTINGS
    yield TestClient(app)
    app.dependency_overrides.clear()


def login(client, username="admin", password="Tidewell-Demo-2026"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_demo_accounts_only_in_demo_mode(db):
    bootstrap_users(db, SETTINGS)
    assert db.query(User).count() == 0
    bootstrap_users(db, SETTINGS.model_copy(update={"seed_demo": True}))
    bootstrap_users(db, SETTINGS.model_copy(update={"seed_demo": True}))  # idempotent
    assert db.query(User).count() == len(DEMO_ACCOUNTS)
    assert db.query(User).one().password_hash.startswith("$argon2id$")


def test_admin_routes_need_a_signed_in_admin(client, db):
    ensure_user(db, "admin", "Tidewell-Demo-2026", "Demo Admin", Role.ADMIN)
    assert client.get("/api/admin/handoffs").status_code == 401
    client.cookies.set("tidewell_session", "forged")
    assert client.get("/api/admin/handoffs").status_code == 401
    client.cookies.clear()

    assert login(client, password="wrong").status_code == 401
    assert login(client, username="nobody").status_code == 401
    response = login(client)
    assert response.status_code == 200 and response.json()["role"] == "admin"
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["username"] == "admin"
    assert client.get("/api/admin/handoffs").status_code == 200


def test_disabled_account_and_unknown_role_are_refused(client, db):
    ensure_user(db, "admin", "Tidewell-Demo-2026", "Demo Admin", Role.ADMIN)
    assert login(client).status_code == 200
    user = db.query(User).one()
    user.role = "viewer"  # a role without admin rights
    db.commit()
    assert client.get("/api/admin/handoffs").status_code == 403
    user.is_active = False
    db.commit()
    assert client.get("/api/auth/me").status_code == 401
    assert login(client).status_code == 401


# --- AI providers ------------------------------------------------------------------------

HANDOFF_ARGS = {"category": "asked_for_human", "reason": "r", "summary": "s"}


def test_provider_is_detected_from_the_key_that_is_set():
    def pick(**env):
        keys = {"anthropic_api_key": "", "openai_api_key": "", "gemini_api_key": ""}
        chosen = resolve(Settings(_env_file=None, jwt_secret="x" * 40, **{**keys, **env}))
        return chosen and (chosen[0], chosen[2])

    assert pick() is None
    assert pick(openai_api_key="k") == ("openai", "gpt-5.6-luna")
    assert pick(gemini_api_key="k") == ("gemini", "gemini-3.5-flash-lite")
    assert pick(anthropic_api_key="k", openai_api_key="k") == ("anthropic", "claude-haiku-5-5")
    assert pick(anthropic_api_key="k", gemini_api_key="k", llm_provider="gemini")[0] == "gemini"
    assert pick(openai_api_key="k", llm_model="my-model") == ("openai", "my-model")
    with pytest.raises(ValueError):
        pick(anthropic_api_key="k", llm_provider="openai")
    google = Settings(_env_file=None, jwt_secret="x" * 40, google_api_key="k")  # alias
    assert resolve(google)[0] == "gemini"


class Queue:
    """Returns prepared responses in order and records what was sent."""

    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def openai_stream(text: str = "", tool: tuple[str, str] | None = None):
    """Chunks as the OpenAI SDK streams them: text in pieces, tool arguments in pieces,
    then a last chunk with only the token counts."""
    from openai.types.chat import ChatCompletionChunk

    def chunk(delta: dict | None, usage: dict | None = None):
        choices = [] if delta is None else [{"index": 0, "delta": delta, "finish_reason": None}]
        return ChatCompletionChunk.model_validate(
            {
                "id": "c",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": "m",
                "choices": choices,
                "usage": usage,
            }
        )

    chunks = [chunk({"role": "assistant", "content": piece}) for piece in (text[:3], text[3:])]
    if tool:
        name, arguments = tool
        head = {"index": 0, "id": "call_1", "type": "function"}
        chunks.append(
            chunk({"tool_calls": [{**head, "function": {"name": name, "arguments": ""}}]})
        )
        middle = len(arguments) // 2
        for part in (arguments[:middle], arguments[middle:]):
            chunks.append(chunk({"tool_calls": [{"index": 0, "function": {"arguments": part}}]}))
    usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    return [c for c in chunks if c.choices[0].delta.content or c.choices[0].delta.tool_calls] + [
        chunk(None, usage)
    ]


def test_openai_provider_runs_tools(box, db):
    create = Queue(
        openai_stream(tool=("handoff_to_office", json.dumps(HANDOFF_ARGS))),
        openai_stream("Done."),
    )
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    answer = reply_to(
        db, box.conversation, "A person please", SETTINGS, OpenAIProvider(client, "m")
    )
    assert answer == "Done." and db.query(Handoff).count() == 1
    sent = create.calls[1]["messages"]
    assert sent[0]["role"] == "system" and sent[-1]["role"] == "tool"
    assert sent[-1]["tool_call_id"] == "call_1"
    assert create.calls[0]["tools"][0]["type"] == "function"
    assert create.calls[0]["stream"] is True
    assert box.conversation.input_tokens == 20


def test_gemini_provider_runs_tools(box, db):
    from google.genai import types

    def reply(*parts):
        return types.GenerateContentResponse(
            candidates=[types.Candidate(content=types.Content(role="model", parts=list(parts)))],
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=10, candidates_token_count=5, thoughts_token_count=2
            ),
        )

    call = types.Part(
        function_call=types.FunctionCall(id="f1", name="handoff_to_office", args=HANDOFF_ARGS)
    )
    generate = Queue(
        [reply(call)],
        [reply(types.Part.from_text(text="Do")), reply(types.Part.from_text(text="ne."))],
    )
    client = SimpleNamespace(models=SimpleNamespace(generate_content_stream=generate))
    answer = reply_to(
        db, box.conversation, "A person please", SETTINGS, GeminiProvider(client, "m")
    )
    assert answer == "Done." and db.query(Handoff).count() == 1
    contents = generate.calls[1]["contents"]
    assert contents[-2].parts[0].function_call.name == "handoff_to_office"  # returned unchanged
    assert contents[-1].parts[0].function_response.id == "f1"
    assert generate.calls[0]["config"].automatic_function_calling.disable is True
    assert box.conversation.output_tokens == 14  # last chunk's totals; thinking counts


def test_bad_tool_arguments_do_not_crash(box, db):
    create = Queue(
        openai_stream(tool=("lookup_order", "{not json")),
        openai_stream("Which order?"),
    )
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert (
        reply_to(db, box.conversation, "x", SETTINGS, OpenAIProvider(client, "m")) == "Which order?"
    )
    assert "error" in create.calls[1]["messages"][-1]["content"]


def test_no_key_hands_off(box, db):
    assert reply_to(db, box.conversation, "hi", SETTINGS) == FALLBACK
    assert db.query(Handoff).count() == 1


def test_prompt_keeps_fixed_part_first():
    prompt = Prompt("fixed", "dynamic")
    session = OpenAIProvider(None, "m").open(prompt, [{"role": "user", "content": "hi"}], [])
    assert session.messages[0]["content"].startswith("fixed")


def test_bad_settings_name_the_variable_but_hide_the_value(monkeypatch):
    from app.core.config import SettingsError, get_settings

    monkeypatch.setenv("ADMIN_PASSWORD", "Short-123")  # under 12 characters
    get_settings.cache_clear()
    with pytest.raises(SettingsError) as raised:
        get_settings()
    get_settings.cache_clear()
    assert "ADMIN_PASSWORD" in str(raised.value)
    assert "Short-123" not in str(raised.value)


# --- Streaming, staff takeover, refund decisions ------------------------------------------


def test_progress_and_text_are_streamed(box, db):
    events = []
    model = ScriptedModel(("handoff_to_office", HANDOFF_ARGS), "All done.")
    answer = reply_to(
        db,
        box.conversation,
        "A person please",
        SETTINGS,
        AnthropicProvider(model, "m"),
        on_event=lambda kind, text: events.append((kind, text)),
    )
    assert events[0] == ("status", "Passing this to our office")
    assert "".join(text for kind, text in events if kind == "text") == answer == "All done."


def test_handoff_reason_is_one_short_line(box, db):
    box.run("handoff_to_office", {**HANDOFF_ARGS, "reason": "word " * 60})
    reason = db.query(Handoff).one().reason
    assert len(reason) <= 120 and reason.endswith("…")


def test_staff_take_over_and_give_the_chat_back(box, db):
    from app.models import Message
    from app.services import admin
    from app.services.agent.service import model_history, staff_active

    conversation = box.conversation
    admin.staff_reply(db, conversation.id, "Hi, this is Lena.")
    assert staff_active(db, conversation.id)
    # While staff are in the chat the assistant stays quiet: no model call at all.
    assert reply_to(db, conversation, "Thanks Lena", SETTINGS, AnthropicProvider(None, "m")) is None

    admin.resolve_conversation(db, conversation.id)
    assert not staff_active(db, conversation.id)
    model = ScriptedModel("Happy to help.")
    assert reply_to(db, conversation, "One more thing", SETTINGS, AnthropicProvider(model, "m"))

    stored = db.query(Message).filter_by(conversation_id=conversation.id).order_by(Message.id)
    history = model_history(stored.all())
    roles = [item["role"] for item in history]
    assert all(a != b for a, b in zip(roles, roles[1:], strict=False))  # alternating
    assert history[0]["content"].startswith("(Tidewell office staff) Hi, this is Lena.")


def test_manager_decides_large_refunds_once(box, db):
    from app.models import Refund
    from app.services import admin

    box.run("lookup_order", {"order_id": "TW-1006", "phone_last4": "3900"})
    assert (
        box.run("request_refund", {"same_fault_returned": True, "reason": "leak again"})["status"]
        == "awaiting_manager"
    )
    db.commit()
    refund = db.query(Refund).one()
    assert db.query(Handoff).one().category == "refund"
    assert admin.decide_refund(db, refund.id, approve=True).status == "approved"
    assert admin.decide_refund(db, refund.id, approve=False) is None  # already decided


def test_refund_for_another_reason_goes_to_the_office(box):
    box.run("lookup_order", {"order_id": "TW-1031", "phone_last4": "3306"})
    error = box.run("request_refund", {"same_fault_returned": False, "reason": "too slow"})
    assert "handoff_to_office" in error["error"]


def test_chat_stream_and_staff_reply_over_http(client, db, monkeypatch):
    from app.api.routes.chat import get_session_maker
    from app.services.agent import service

    app.dependency_overrides[get_session_maker] = lambda: sessionmaker(
        db.get_bind(), expire_on_commit=False
    )
    monkeypatch.setattr(
        service, "provider_for", lambda _s: AnthropicProvider(ScriptedModel("Hello there."), "m")
    )
    with client.stream("POST", "/api/chat/stream", json={"message": "Hi"}) as response:
        body = "".join(response.iter_text())
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [block.split("\n") for block in body.strip().split("\n\n")]
    names = [lines[0].removeprefix("event: ") for lines in events]
    assert names[0] == "start" and names[-1] == "done" and "delta" in names
    chat_id = json.loads(events[0][1].removeprefix("data: "))["conversation_id"]
    done = json.loads(events[-1][1].removeprefix("data: "))
    assert done["reply"] == "Hello there." and done["with_staff"] is False

    # Staff reply from the dashboard; the customer's chat picks it up by polling.
    ensure_user(db, "admin", "Tidewell-Demo-2026", "Demo Admin", Role.ADMIN)
    assert login(client).status_code == 200
    assert (
        client.post(
            f"/api/admin/conversations/{chat_id}/messages", json={"content": "Lena here"}
        ).status_code
        == 200
    )
    detail = client.get(f"/api/admin/conversations/{chat_id}").json()
    assert detail["with_staff"] and detail["handoffs"][0]["reason"] == "Staff joined the chat"
    updates = client.get(f"/api/chat/{chat_id}/messages", params={"after": done["last_id"]}).json()
    assert updates["with_staff"] and updates["messages"][0]["role"] == "staff"
    assert client.get("/api/admin/conversations").json()[0]["status"] == "with_staff"
    assert client.post(f"/api/admin/conversations/{chat_id}/resolve").status_code == 204
    assert client.get(f"/api/chat/{chat_id}/messages").json()["with_staff"] is False
    assert client.get("/api/chat/not-a-uuid/messages").status_code == 422


def test_times_are_stored_as_utc_whatever_the_server_zone(db):
    from datetime import UTC
    from datetime import datetime as dt

    db.execute(text("set time zone 'Asia/Dhaka'"))  # like a local server in Bangladesh
    conversation = Conversation()
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    drift = abs(conversation.created_at - dt.now(UTC).replace(tzinfo=None))
    assert drift.total_seconds() < 60
