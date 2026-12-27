from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
import sqlalchemy.dialects.postgresql
import sqlalchemy.dialects.sqlite

from app.models import Session


def get_insert(dialect_name: str):
    """Return the dialect-specific insert callable for PostgreSQL or SQLite."""
    if dialect_name == "postgresql":
        return sqlalchemy.dialects.postgresql.insert
    elif dialect_name == "sqlite":
        return sqlalchemy.dialects.sqlite.insert
    else:
        raise NotImplementedError(f"Unsupported database dialect: {dialect_name}")


async def ensure_session(
    db: AsyncSession,
    session_id: str,
    client_id: Optional[str] = None,
) -> None:
    """Ensure a session exists using atomic ON CONFLICT DO NOTHING.
    Attaches client_id on insert, or updates it if client_id was previously NULL.
    Never sets is_synthetic to True.
    """
    insert_fn = get_insert(db.bind.dialect.name)
    values = {"id": session_id}
    if client_id:
        values["client_id"] = client_id

    stmt = insert_fn(Session).values(**values).on_conflict_do_nothing(index_elements=["id"])
    await db.execute(stmt)

    if client_id:
        update_stmt = (
            update(Session)
            .where(Session.id == session_id, Session.client_id.is_(None))
            .values(client_id=client_id)
        )
        await db.execute(update_stmt)


async def assert_not_synthetic(db: AsyncSession, session_id: str) -> None:
    """Raise HTTP 403 if the session is a synthetic demo session."""
    stmt = select(Session.is_synthetic).where(Session.id == session_id)
    res = await db.execute(stmt)
    is_synth = res.scalar_one_or_none()
    if is_synth is True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Synthetic demo sessions are read-only",
        )
