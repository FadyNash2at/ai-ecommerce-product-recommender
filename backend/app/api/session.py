import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query, Header
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Session, Interaction, Product
from app.schemas import SessionOut, ProductOut

router = APIRouter(prefix="/user", tags=["Session"])


@router.get("/session", response_model=SessionOut)
async def get_user_session(
    session_id: Optional[str] = Query(None, description="Client session UUID"),
    x_session_id: Optional[str] = Header(None, alias="X-Session-ID"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve or initialize the active user session, including liked items and interaction counts.
    """
    active_session_id = session_id or x_session_id

    if not active_session_id:
        active_session_id = str(uuid.uuid4())

    # Find or create session
    stmt = select(Session).where(Session.id == active_session_id)
    res = await db.execute(stmt)
    sess = res.scalar_one_or_none()

    if not sess:
        sess = Session(id=active_session_id)
        db.add(sess)
        await db.commit()
        await db.refresh(sess)

    # Fetch liked products
    inter_stmt = (
        select(Interaction, Product)
        .join(Product, Interaction.product_id == Product.id)
        .where(Interaction.session_id == active_session_id, Interaction.is_liked == True)
        .order_by(Interaction.created_at.desc())
    )
    inter_res = await db.execute(inter_stmt)
    pairs = inter_res.all()

    liked_products = []
    for inter, prod in pairs:
        p_out = ProductOut.model_validate(prod)
        p_out.is_liked = True
        p_out.user_rating = inter.rating
        liked_products.append(p_out)

    # Total interactions count
    count_stmt = select(func.count(Interaction.id)).where(Interaction.session_id == active_session_id)
    count_res = await db.execute(count_stmt)
    total_interactions = count_res.scalar_one()

    return SessionOut(
        id=sess.id,
        created_at=sess.created_at,
        liked_products=liked_products,
        total_interactions=total_interactions,
    )


@router.post("/session/reset", response_model=SessionOut)
async def reset_user_session(
    session_id: str = Query(..., description="Session UUID to reset"),
    db: AsyncSession = Depends(get_db),
):
    """
    Reset all likes and ratings for a session to start fresh.
    """
    await db.execute(delete(Interaction).where(Interaction.session_id == session_id))
    await db.commit()

    return await get_user_session(session_id=session_id, db=db)
