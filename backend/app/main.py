"""FastAPI application. Run: uv run uvicorn app.main:app --reload"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import admin, auth, chat
from app.core.config import get_settings
from app.core.database import session_factory
from app.services.agent.llm import resolve
from app.services.seed import init_db
from app.services.users import bootstrap_users

# Show the app's own INFO logs next to uvicorn's (uvicorn configures only its loggers).
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
log = logging.getLogger("tidewell")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()  # fail fast on missing or weak secrets
    chosen = resolve(settings)  # fails fast when LLM_PROVIDER has no key
    if chosen:
        log.info("AI provider: %s, model %s", chosen[0], chosen[2])
    else:
        log.warning("No AI API key set: every chat question is handed to the office.")
    with session_factory()() as db:
        init_db(db)
        bootstrap_users(db, settings)
    yield


app = FastAPI(title="Tidewell API", version="1.1.0", lifespan=lifespan)
# No CORS: both web apps reach the API through their own /api proxy (same origin).
app.include_router(chat.router)
app.include_router(auth.router)
app.include_router(admin.router)


@app.get("/health", tags=["ops"])
def health() -> dict[str, str]:
    return {"status": "ok"}
