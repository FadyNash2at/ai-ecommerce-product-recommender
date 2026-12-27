from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import normalize_session_id
from app.database import get_db
from app.models import Interaction, Product, Session
from app.schemas import InteractionCreate, InteractionOut

router = APIRouter(tags=["Interactions"])


async def ensure_session_exists(session_id: str, db: AsyncSession) -> Session:
    """Check if session exists, create one if it doesn't."""
    stmt = select(Session).where(Session.id == session_id)
    res = await db.execute(stmt)
    sess = res.scalar_one_or_none()
    if not sess:
        sess = Session(id=session_id)
        db.add(sess)
        await db.flush()
    return sess


@router.post("/products/like", response_model=InteractionOut)
@router.post("/interactions", response_model=InteractionOut)
async def record_interaction(
    payload: InteractionCreate,
    db: AsyncSession = Depends(get_db),
):
    """
    Record or toggle a like / rating for a product within a session.
    """
    # Verify product exists
    prod_stmt = select(Product).where(Product.id == payload.product_id)
    prod_res = await db.execute(prod_stmt)
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with id {payload.product_id} not found",
        )

    # Ensure session exists in DB
    await ensure_session_exists(payload.session_id, db)

    # Check for existing interaction
    inter_stmt = select(Interaction).where(
        Interaction.session_id == payload.session_id,
        Interaction.product_id == payload.product_id,
    )
    inter_res = await db.execute(inter_stmt)
    interaction = inter_res.scalar_one_or_none()

    if interaction:
        interaction.is_liked = payload.is_liked
        if payload.rating is not None:
            interaction.rating = payload.rating
    else:
        interaction = Interaction(
            session_id=payload.session_id,
            product_id=payload.product_id,
            is_liked=payload.is_liked,
            rating=payload.rating,
        )
        db.add(interaction)

    await db.commit()
    await db.refresh(interaction)

    # Load product relationship for response
    interaction.product = product
    return interaction


@router.get("/interactions/{session_id}", response_model=List[InteractionOut])
async def list_session_interactions(
    session_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Retrieve all recorded interactions for a specific session."""
    session_id = normalize_session_id(session_id)
    stmt = (
        select(Interaction)
        .where(Interaction.session_id == session_id)
        .order_by(Interaction.created_at.desc())
    )
    result = await db.execute(stmt)
    interactions = result.scalars().all()

    # Eager load products for these interactions
    out = []
    for inter in interactions:
        prod_stmt = select(Product).where(Product.id == inter.product_id)
        prod_res = await db.execute(prod_stmt)
        inter.product = prod_res.scalar_one_or_none()
        out.append(inter)

    return out
