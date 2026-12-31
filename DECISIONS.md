# Decisions (DRAFT: review, edit in your own words, keep to one page)

## How it works
One agent, five tools, server-side history. The 18 knowledge documents fit in the prompt, so
there is no vector database. **Money, identity and booking rules are enforced in code**; the
prompt only guides the conversation.

## Handing over to a person
A handoff records a one-line reason (cut to 120 characters) and a summary for Lena. Staff can
reply in the customer's chat from the dashboard: from then on the assistant stays quiet until
staff resolve the handoff. No new tables were needed: "with staff" means a staff message is
newer than the oldest open handoff. The customer's chat polls for staff replies every few
seconds; the random conversation id is what gives access to it.

## Speed
Replies stream word by word, with a progress line ("Checking your order…") while tools run.
The documents are small (about 3,000 tokens) and cached, so they are not the slow part:
thinking time and round trips are. OpenAI's default model thinks at "medium" effort by
default; I set "low" (`LLM_REASONING_EFFORT` changes it).

## Accounts and roles
Customers have no accounts (the brief allows skipping them); the chat checks identity per
order instead. Dashboard users are stored in the database with Argon2id password hashes and a
role (only `admin` today). The session is a signed JWT in an httpOnly SameSite=Strict cookie,
and every request re-reads the user, so disabling an account works at once. Demo accounts
exist only when `SEED_DEMO=true`.

## AI providers
Anthropic, OpenAI and Gemini sit behind one small interface (`agent/llm.py`); the provider
is picked from whichever key is set. Each keeps its own message format inside a turn, so
provider data such as Gemini thought signatures goes back unchanged. All business checks
stay in the tools, so switching provider cannot loosen a rule. Run the evals per provider:
the same prompt can behave differently on each.

## Unclear points and what I chose
- **Refund limit ($150):** applied to the order total, the cautious reading. Above it, the
  request waits for a manager, who approves or declines it in the dashboard.
- **Refund amount:** total minus the area travel fee, assuming the diagnostic fee was waived.
  Small totals where this cannot be worked out go to the office.
- **Verification:** order number plus last 4 phone digits (email only if no phone). Locks after
  3 failures in a chat, or 5 for one order in a day. The error never says which part was wrong.
- **Cancel or reschedule:** handed to the office.
- **Refund for another reason** (not the same fault returning): handed to the office.
- **Holidays:** only the dates given in the documents.

## Data problems
- Four date formats, a decimal comma, mixed status and time-window spellings, short technician
  names: normalised in `app/seed.py`.
- Duplicate orders: the newest `updated_at` wins.
- Missing zones or phones, and "in progress" jobs with past dates: kept as they are; the agent
  gives no visit date for jobs in progress or awaiting parts.
- Stale FAQ answers, the old price list, blog posts with outdated claims: corrected or left out.
- Internal documents and the order `notes` column: never loaded.
- Instructions planted in the data (a hidden comment in the promotions page, a note on one
  order): removed or never imported.

## Cut, and why
Stripe, email, SMS and customer accounts (the brief allows skipping them), database migrations
(`create_all` is enough for one version), account management screens, live push (polling
is enough at this volume).

## Cost of one conversation
Estimate, not measured: under $0.01 with Claude Haiku 5.5. OpenAI and Gemini costs differ
by model. **Replace with the token totals printed by the eval run.**

## Known limits
The rate limiter is per process, and its per-address limit can be spoofed; the daily total
limit does not depend on the address. Eval checks are text and database patterns, so a good
answer can fail and a poor one can pass.

## Eval result
**Not yet run.** Add the pass rate, what failed and what you changed.

## With two more days
Migrations, a model-graded eval check, reschedule and cancel tools, shared rate
limiting, monitoring of handoffs and cost.

## AI tools
Built with help from Claude. Say here what you reviewed and changed yourself.
