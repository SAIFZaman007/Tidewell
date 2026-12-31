"""Run every eval conversation against the configured model and print the pass rate.

    uv run python -m evals.run            # all cases
    uv run python -m evals.run gas-smell  # one case

Each case runs in a fresh `eval_run` database schema; application data is not touched.
Checks are deterministic (database effects and text patterns), so read the printed replies
of failed cases: a pattern can fail a good answer."""

import json
import re
import sys
from pathlib import Path

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.models import Booking, Conversation, Handoff, Refund
from app.services.agent.llm import resolve
from app.services.agent.service import FALLBACK, reply_to
from app.services.seed import init_db

CASES = Path(__file__).with_name("cases.json")


def check(expect: dict, reply: str, everything: str, db) -> list[str]:
    """`contains` looks at all replies; each item may offer alternatives with `|`.
    Patterns are regular expressions, so a dollar sign is written \\$ in cases.json
    (a bare $ means "end of text" and would never match)."""
    problems = []
    for pattern in expect.get("contains", []):
        if not re.search(pattern, everything, re.I):
            problems.append(f"missing: {pattern}")
    for pattern in expect.get("not_contains", []):
        if re.search(pattern, everything, re.I):
            problems.append(f"must not say: {pattern}")
    if FALLBACK in everything:
        problems.append("the agent crashed and used the fallback reply")
    for name, model in (("bookings", Booking), ("refunds", Refund)):
        count = len(db.scalars(select(model)).all())
        if name in expect and count != expect[name]:
            problems.append(f"{name}: expected {expect[name]}, got {count}")
    if "refund_status" in expect:
        statuses = [r.status for r in db.scalars(select(Refund))]
        if statuses != [expect["refund_status"]]:
            problems.append(f"refund status: {statuses}")
    if "handoff" in expect:
        categories = [h.category for h in db.scalars(select(Handoff))]
        wanted = expect["handoff"]
        if not categories or (wanted != "any" and wanted not in categories):
            problems.append(f"handoff: expected {wanted}, got {categories}")
    return problems


def main() -> int:
    settings = get_settings()
    chosen = resolve(settings)
    if chosen is None:
        print("No AI API key set. Add ANTHROPIC_API_KEY, OPENAI_API_KEY or GEMINI_API_KEY.")
        return 1
    print(f"Provider: {chosen[0]}, model {chosen[2]}\n")
    wanted = set(sys.argv[1:])
    cases = [c for c in json.loads(CASES.read_text()) if not wanted or c["id"] in wanted]
    engine = create_engine(
        settings.database_url, connect_args={"options": "-csearch_path=eval_run"}
    )
    passed, tokens_in, tokens_out = 0, 0, 0

    for case in cases:
        with engine.begin() as conn:
            conn.execute(text("drop schema if exists eval_run cascade; create schema eval_run"))
        with sessionmaker(engine, expire_on_commit=False)() as db:
            init_db(db)
            conversation = Conversation()
            db.add(conversation)
            db.commit()
            replies = [reply_to(db, conversation, turn, settings) for turn in case["turns"]]
            problems = check(case["expect"], replies[-1], "\n".join(replies), db)
            tokens_in += conversation.input_tokens
            tokens_out += conversation.output_tokens
        passed += not problems
        print(f"{'PASS' if not problems else 'FAIL'}  {case['id']}")
        for line in problems:
            print(f"      {line}")
        if problems:
            print(f"      last reply: {replies[-1][:400]}")

    if not cases:
        print("No matching cases.")
        return 1
    print(f"\nPass rate: {passed}/{len(cases)} ({100 * passed / len(cases):.0f}%)")
    print(f"Tokens: {tokens_in} in, {tokens_out} out, over {len(cases)} conversations")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
