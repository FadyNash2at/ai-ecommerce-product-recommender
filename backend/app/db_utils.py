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


async def ensure_session(db: AsyncSession, session_id: str) -> None:
    """Ensure a session exists using atomic ON CONFLICT DO NOTHING."""
    insert_fn = get_insert(db.bind.dialect.name)
    stmt = insert_fn(Session).values(id=session_id).on_conflict_do_nothing(index_elements=["id"])
    await db.execute(stmt)
