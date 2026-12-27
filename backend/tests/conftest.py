import os
os.environ.setdefault("DB_NULLPOOL", "true")

import uuid
import asyncio
from typing import AsyncGenerator
import pytest
import httpx
from sqlalchemy import text

from app.config import settings
import app.database as db_module
from app.main import app
from app.seed import seed_products, seed_synthetic_users
from app.services.cache import recommendation_cache
from app.services.recommender import reset_cooldown
import app.services.recommender as recommender_module

_schema_initialized = False


@pytest.fixture(autouse=True)
def guard_gemini_and_key(monkeypatch):
    """
    Ensure settings.GEMINI_API_KEY is empty by default and reset any cached client.
    Safeguard: Fails immediately if the real google-genai Client is ever instantiated.
    """
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(recommender_module, "_genai_client", None)

    def fail_on_real_client(*args, **kwargs):
        pytest.fail(
            "Safety violation: Real google.genai.Client was instantiated during testing! "
            "All Gemini API calls must be mocked."
        )

    from google import genai
    monkeypatch.setattr(genai, "Client", fail_on_real_client)


@pytest.fixture(autouse=True)
async def clean_and_seed_db():
    """
    Before EACH test:
    - Ensure schema is initialized on SQLite
    - Clear recommendation cache and rate-limit cooldown
    - TRUNCATE tables RESTART IDENTITY CASCADE on PostgreSQL (or DELETE on SQLite)
    - Seed mock products and synthetic persona users
    After EACH test:
    - Clear cache and cooldown again
    """
    global _schema_initialized
    if not _schema_initialized:
        if settings.DATABASE_URL.startswith("sqlite"):
            try:
                from alembic import command
                from alembic.config import Config
                alembic_cfg = Config("alembic.ini")
                await asyncio.to_thread(command.upgrade, alembic_cfg, "head")
            except Exception:
                await db_module.init_db()
        _schema_initialized = True

    recommendation_cache.clear()
    reset_cooldown()

    async with db_module.AsyncSessionLocal() as session:
        if settings.DATABASE_URL.startswith("sqlite"):
            for table in ["recommendation_logs", "interactions", "sessions", "products"]:
                try:
                    await session.execute(text(f"DELETE FROM {table}"))
                except Exception:
                    pass
            await session.commit()
        else:
            await session.execute(
                text(
                    "TRUNCATE TABLE products, sessions, interactions, recommendation_logs "
                    "RESTART IDENTITY CASCADE"
                )
            )
            await session.commit()

    await seed_products(force=False)
    await seed_synthetic_users()

    yield

    recommendation_cache.clear()
    reset_cooldown()


@pytest.fixture
def new_session_id() -> str:
    """Provides a fresh UUID4 session identifier string."""
    return str(uuid.uuid4())


@pytest.fixture
def client_id() -> str:
    """Provides a fresh UUID4 client identifier string."""
    return str(uuid.uuid4())


@pytest.fixture
async def client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Provides an asynchronous HTTP test client bound to the FastAPI application."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
