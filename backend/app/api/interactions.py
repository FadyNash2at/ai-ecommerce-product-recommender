from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import normalize_session_id
from app.database import get_db
from app.db_utils import get_insert, ensure_session
from app.models import Interaction, Product
from app.schemas import InteractionCreate, InteractionOut

router = APIRouter(tags=["Interactions"])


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

    # Ensure session exists in DB atomically
    await ensure_session(db, payload.session_id)

    # Upsert interaction atomically on conflict
    insert_fn = get_insert(db.bind.dialect.name)
    ins_stmt = insert_fn(Interaction).values(
        session_id=payload.session_id,
        product_id=payload.product_id,
        is_liked=payload.is_liked,
        rating=payload.rating,
    )
    upsert_stmt = ins_stmt.on_conflict_do_update(
        index_elements=["session_id", "product_id"],
        set_={
            "is_liked": ins_stmt.excluded.is_liked,
            "rating": func.coalesce(ins_stmt.excluded.rating, Interaction.rating),
        },
    )
    await db.execute(upsert_stmt)
    await db.commit()

    # Retrieve stored interaction and attach product for response
    inter_stmt = select(Interaction).where(
        Interaction.session_id == payload.session_id,
        Interaction.product_id == payload.product_id,
    )
    inter_res = await db.execute(inter_stmt)
    interaction = inter_res.scalar_one()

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
