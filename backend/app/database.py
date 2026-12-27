from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import NullPool
from app.config import settings

# Handle SQLite vs PostgreSQL connection options
engine_kwargs = {}
if settings.DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
    if settings.DB_NULLPOOL:
        engine_kwargs["poolclass"] = NullPool
elif settings.DB_NULLPOOL:
    engine_kwargs["poolclass"] = NullPool  # NO pool_size / max_overflow / pool_pre_ping with NullPool
else:
    engine_kwargs.update(pool_pre_ping=True, pool_size=10, max_overflow=20)

engine = create_async_engine(settings.DATABASE_URL, echo=False, **engine_kwargs)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

Base = declarative_base()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency for providing an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Test/local helper only. Production schema is managed by Alembic."""
    from app import models  # noqa: F401 - ensure models are imported
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
