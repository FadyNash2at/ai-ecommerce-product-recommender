from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import normalize_session_id, get_optional_client_id
from app.database import get_db
from app.db_utils import get_insert, ensure_session, assert_not_synthetic
from app.models import Interaction, Product
from app.schemas import LikeRequest, RateRequest, InteractionOut, ProductOut

router = APIRouter(tags=["Interactions"])


@router.post("/products/like", response_model=InteractionOut)
@router.post("/interactions", response_model=InteractionOut)
async def record_like(
    payload: LikeRequest,
    client_id: Optional[str] = Depends(get_optional_client_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Record or toggle a like for a product within a session.
    The rating field is deprecated and kept for backward compatibility.
    If the product is unliked and has no rating, the interaction row is deleted and id=0 is returned.
    """
    # Protect synthetic demo sessions
    await assert_not_synthetic(db, payload.session_id)

    # Verify product exists
    prod_stmt = select(Product).where(Product.id == payload.product_id)
    prod_res = await db.execute(prod_stmt)
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with id {payload.product_id} not found",
        )

    # Ensure session exists in DB atomically with optional client_id
    await ensure_session(db, payload.session_id, client_id=client_id)

    # Upsert interaction atomically on conflict
    insert_fn = get_insert(db.bind.dialect.name)
    if payload.rating is not None:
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
                "rating": ins_stmt.excluded.rating,
                "updated_at": func.now(),
            },
        )
    else:
        ins_stmt = insert_fn(Interaction).values(
            session_id=payload.session_id,
            product_id=payload.product_id,
            is_liked=payload.is_liked,
            rating=None,
        )
        upsert_stmt = ins_stmt.on_conflict_do_update(
            index_elements=["session_id", "product_id"],
            set_={
                "is_liked": ins_stmt.excluded.is_liked,
                "updated_at": func.now(),
            },
        )

    await db.execute(upsert_stmt)
    await db.flush()

    # Retrieve stored interaction and check if it should be cleaned up
    inter_stmt = select(Interaction).where(
        Interaction.session_id == payload.session_id,
        Interaction.product_id == payload.product_id,
    )
    inter_res = await db.execute(inter_stmt)
    interaction = inter_res.scalar_one_or_none()

    if interaction and not interaction.is_liked and interaction.rating is None:
        await db.delete(interaction)
        await db.commit()
        return InteractionOut(
            id=0,
            session_id=payload.session_id,
            product_id=payload.product_id,
            is_liked=False,
            rating=None,
            created_at=None,
            product=ProductOut.model_validate(product),
        )

    await db.commit()
    interaction.product = product
    return interaction


@router.post("/products/rate", response_model=InteractionOut)
async def record_rating(
    payload: RateRequest,
    client_id: Optional[str] = Depends(get_optional_client_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Record, update, or clear (score=None) a rating for a product within a session.
    Does not modify the is_liked state of an existing interaction.
    If the product is unliked and has no rating, the interaction row is deleted and id=0 is returned.
    """
    # Protect synthetic demo sessions
    await assert_not_synthetic(db, payload.session_id)

    # Verify product exists
    prod_stmt = select(Product).where(Product.id == payload.product_id)
    prod_res = await db.execute(prod_stmt)
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with id {payload.product_id} not found",
        )

    # Ensure session exists in DB atomically with optional client_id
    await ensure_session(db, payload.session_id, client_id=client_id)

    # Upsert interaction atomically on conflict
    insert_fn = get_insert(db.bind.dialect.name)
    ins_stmt = insert_fn(Interaction).values(
        session_id=payload.session_id,
        product_id=payload.product_id,
        is_liked=False,
        rating=payload.score,
    )
    upsert_stmt = ins_stmt.on_conflict_do_update(
        index_elements=["session_id", "product_id"],
        set_={
            "rating": payload.score,
            "updated_at": func.now(),
        },
    )

    await db.execute(upsert_stmt)
    await db.flush()

    # Retrieve stored interaction and check if it should be cleaned up
    inter_stmt = select(Interaction).where(
        Interaction.session_id == payload.session_id,
        Interaction.product_id == payload.product_id,
    )
    inter_res = await db.execute(inter_stmt)
    interaction = inter_res.scalar_one_or_none()

    if interaction and not interaction.is_liked and interaction.rating is None:
        await db.delete(interaction)
        await db.commit()
        return InteractionOut(
            id=0,
            session_id=payload.session_id,
            product_id=payload.product_id,
            is_liked=False,
            rating=None,
            created_at=None,
            product=ProductOut.model_validate(product),
        )

    await db.commit()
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
        .order_by(Interaction.updated_at.desc())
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
