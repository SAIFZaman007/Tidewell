# Tidewell Appliance Repair

A customer website with an AI chat assistant, and an admin dashboard.

| Folder | What it is | Address |
|---|---|---|
| `backend/` | FastAPI, PostgreSQL, the agent, business rules, evals | http://localhost:8000/docs |
| `frontend/` | Customer landing page and chat (Next.js, TypeScript) | http://localhost:3000 |
| `dashboard/` | Admin view: handoffs, conversations, bookings, refunds | http://localhost:3001 |

## Run everything with one command
Needs only Docker.

```bash
docker compose up --build
```

Optional: copy `.env.example` to `.env` first and add **one** AI key. Without a key the
site and dashboard work, but the chat hands every question to the office.

## AI provider
Set one key; the backend detects it on start and logs `AI provider: <name>, model <model>`.

| Key | Provider | Default model |
|---|---|---|
| `ANTHROPIC_API_KEY` | Anthropic | `claude-haiku-5-5` |
| `OPENAI_API_KEY` | OpenAI | `gpt-5.6-luna` |
| `GEMINI_API_KEY` | Google Gemini | `gemini-3.5-flash-lite` |

- With several keys set, the first in this table wins. `LLM_PROVIDER=openai` (or
  `anthropic`, `gemini`) chooses one; startup fails if that provider has no key.
- `LLM_MODEL` overrides the default model of the chosen provider.
- `LLM_REASONING_EFFORT` (`none`…`high`) sets how long reasoning models think. Empty uses a
  tuned default (`low` for `gpt-5.6-luna`); lower is faster.
- Without Docker, `GOOGLE_API_KEY` also works for Gemini if `GEMINI_API_KEY` is not set at all.
- Code: `backend/app/services/agent/llm.py`. The tools, rules and prompt are the same for
  every provider; only the API calls differ.

## Demo login
Created only when `SEED_DEMO=true` (the default in `docker-compose.yml`).

| Where | Username | Password | Role |
|---|---|---|---|
| Dashboard, http://localhost:3001 | `admin` | `Tidewell-Demo-2026` | admin |

Customers do not log in. To check an order in the chat they give the order number and the
last 4 digits of the phone number on it, for example order `TW-1001`.

**Before anything public:** set `SEED_DEMO=false`, set a real `JWT_SECRET`, and create the
first admin with `ADMIN_USERNAME` and `ADMIN_PASSWORD`.

## Try the main flows
- **Order status:** ask "Where is my order?" and give an order id and the last 4 digits of the
  phone number on it, both from `backend/data/orders.csv` (fictional test data).
- **Refund the assistant approves:** order `TW-1031`, phone digits `3306`, "the same fault came
  back" → $70 approved. **Refund for a manager:** `TW-1006`, `3900` → waits in Refunds.
- **Handoff and live reply:** ask the chat for a person. In the dashboard open the handoff,
  reply, and the message appears in the customer's chat; "Resolve and hand back" returns the
  chat to the assistant.

## Backend layout
```
backend/app/
  main.py            app, startup (tables, orders, accounts)
  core/              config, database, security (Argon2id, JWT), rate limiting
  models/            SQLAlchemy tables: orders, conversations, handoffs, bookings, refunds, users
  schemas/           Pydantic request and response models
  services/          business logic: rules, data cleaning, users, admin queries
    agent/           prompt, tools, model loop, llm.py (Anthropic, OpenAI, Gemini)
  api/
    deps.py          signed-in user and require_role()
    routes/          chat (JSON, streaming, polling), auth, admin (incl. staff replies)
```
Roles live in `models/user.py` (`Role`). Admin routes use `require_role(Role.ADMIN)`; adding a
role is one enum value plus the routes that allow it.

## Develop without Docker
Needs Node.js 22+, [uv](https://docs.astral.sh/uv/) and PostgreSQL. One terminal for each:

```bash
docker compose up -d db                              # or your own PostgreSQL
cd backend && cp .env.example .env && uv sync && uv run uvicorn app.main:app --reload
cd frontend && npm ci && npm run dev                  # http://localhost:3000
cd dashboard && npm ci && npm run dev                 # http://localhost:3001
```

The backend creates the tables, loads the cleaned orders and creates accounts on start.
To reset: `docker compose down -v`. The app treats "now" as 1 December 2026, 09:00
(`APP_NOW`), as the brief requires.

## Evals
Need the database and one AI key. The run prints which provider and model it used;
run it once per provider to compare them.

```bash
cd backend && uv run python -m evals.run              # 18 conversations, pass rate and tokens
cd backend && uv run python -m evals.run gas-smell    # one case
docker compose exec backend python -m evals.run       # same, inside Docker
```

## Checks
```bash
cd backend && uv run pytest -q && uv run ruff check .   # no API key needed
cd frontend && npm run typecheck && npm run build
cd dashboard && npm run typecheck && npm run build
```