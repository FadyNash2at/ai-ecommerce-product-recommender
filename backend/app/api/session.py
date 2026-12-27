import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session_id, get_optional_session_id
from app.database import get_db
from app.db_utils import ensure_session
from app.models import Session, Interaction, Product
from app.schemas import SessionOut, ProductOut

router = APIRouter(prefix="/user", tags=["Session"])


@router.get("/session", response_model=SessionOut)
async def get_user_session(
    session_id: Optional[str] = Depends(get_optional_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve or initialize the active user session, including liked items and interaction counts.
    """
    active_session_id = session_id

    if not active_session_id:
        active_session_id = str(uuid.uuid4())

    # Atomically ensure session exists, then read it
    await ensure_session(db, active_session_id)
    await db.commit()

    stmt = select(Session).where(Session.id == active_session_id)
    res = await db.execute(stmt)
    sess = res.scalar_one()

    # Fetch liked products
    liked_stmt = (
        select(Interaction, Product)
        .join(Product, Interaction.product_id == Product.id)
        .where(Interaction.session_id == active_session_id, Interaction.is_liked == True)
        .order_by(Interaction.updated_at.desc())
    )
    liked_res = await db.execute(liked_stmt)
    liked_pairs = liked_res.all()

    liked_products = []
    for inter, prod in liked_pairs:
        p_out = ProductOut.model_validate(prod)
        p_out.is_liked = True
        p_out.user_rating = inter.rating
        liked_products.append(p_out)

    # Fetch rated products
    rated_stmt = (
        select(Interaction, Product)
        .join(Product, Interaction.product_id == Product.id)
        .where(Interaction.session_id == active_session_id, Interaction.rating.isnot(None))
        .order_by(Interaction.updated_at.desc())
    )
    rated_res = await db.execute(rated_stmt)
    rated_pairs = rated_res.all()

    rated_products = []
    for inter, prod in rated_pairs:
        p_out = ProductOut.model_validate(prod)
        p_out.is_liked = inter.is_liked
        p_out.user_rating = inter.rating
        rated_products.append(p_out)

    # Total interactions count
    count_stmt = select(func.count(Interaction.id)).where(Interaction.session_id == active_session_id)
    count_res = await db.execute(count_stmt)
    total_interactions = count_res.scalar_one()

    return SessionOut(
        id=sess.id,
        is_synthetic=bool(sess.is_synthetic),
        created_at=sess.created_at,
        liked_products=liked_products,
        rated_products=rated_products,
        total_interactions=total_interactions,
    )


@router.post("/session/reset", response_model=SessionOut)
async def reset_user_session(
    session_id: str = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Reset all likes and ratings for a session to start fresh.
    """
    stmt = select(Session).where(Session.id == session_id)
    res = await db.execute(stmt)
    sess = res.scalar_one_or_none()
    if sess and sess.is_synthetic:
        raise HTTPException(status_code=403, detail="Synthetic demo sessions cannot be reset")

    await db.execute(delete(Interaction).where(Interaction.session_id == session_id))
    await db.commit()

    return await get_user_session(session_id=session_id, db=db)
