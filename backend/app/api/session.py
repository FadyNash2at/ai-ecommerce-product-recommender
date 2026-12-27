import uuid
from typing import List, Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_session_id,
    get_optional_client_id,
    get_client_id,
)
from app.database import get_db
from app.models import Session, Interaction, Product, RecommendationLog
from app.schemas import (
    SessionCreateRequest,
    SessionOut,
    ProductOut,
    RecommendationLogOut,
    RecommendationLogProduct,
    RecommendationLogItem,
    SessionHistoryResponse,
    ClientSessionItem,
)

router = APIRouter(prefix="/user", tags=["Session"])


async def _build_session_out(db: AsyncSession, session_id: str) -> SessionOut:
    """Helper to query session state and construct full SessionOut model."""
    stmt = select(Session).where(Session.id == session_id)
    res = await db.execute(stmt)
    sess = res.scalar_one_or_none()
    if not sess:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    # Fetch liked products
    liked_stmt = (
        select(Interaction, Product)
        .join(Product, Interaction.product_id == Product.id)
        .where(Interaction.session_id == session_id, Interaction.is_liked == True)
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
        .where(Interaction.session_id == session_id, Interaction.rating.isnot(None))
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
    count_stmt = select(func.count(Interaction.id)).where(Interaction.session_id == session_id)
    count_res = await db.execute(count_stmt)
    total_interactions = count_res.scalar_one()

    # Recent recommendations (up to 3 latest runs)
    rec_stmt = (
        select(RecommendationLog)
        .where(RecommendationLog.session_id == session_id)
        .order_by(RecommendationLog.created_at.desc(), RecommendationLog.id.desc())
        .limit(3)
    )
    rec_res = await db.execute(rec_stmt)
    recent_logs = rec_res.scalars().all()

    all_input_pids = set()
    for log in recent_logs:
        if log.input_product_ids:
            all_input_pids.update(log.input_product_ids)

    title_map = {}
    if all_input_pids:
        p_stmt = select(Product.id, Product.title).where(Product.id.in_(all_input_pids))
        p_res = await db.execute(p_stmt)
        title_map = dict(p_res.all())

    recent_recs = []
    for log in recent_logs:
        input_prods = [
            RecommendationLogProduct(id=pid, title=title_map.get(pid, f"Product #{pid}"))
            for pid in (log.input_product_ids or [])
        ]
        log_items = [
            RecommendationLogItem(
                id=item["id"],
                title=item.get("title", ""),
                reason=item.get("reason", ""),
                also_liked_by=item.get("also_liked_by", 0),
                candidate_source=item.get("candidate_source", "content"),
            )
            for item in (log.items or [])
        ]
        recent_recs.append(
            RecommendationLogOut(
                id=log.id,
                created_at=log.created_at,
                source=log.source,
                model=log.model,
                latency_ms=log.latency_ms,
                input_products=input_prods,
                items=log_items,
            )
        )

    return SessionOut(
        id=sess.id,
        is_synthetic=bool(sess.is_synthetic),
        client_id=sess.client_id,
        display_name=sess.display_name,
        created_at=sess.created_at,
        last_seen_at=sess.last_seen_at,
        liked_products=liked_products,
        rated_products=rated_products,
        total_interactions=total_interactions,
        recent_recommendations=recent_recs,
    )


@router.post("/session", response_model=SessionOut)
async def create_or_resume_session(
    payload: Optional[SessionCreateRequest] = Body(default=None),
    client_id: Optional[str] = Depends(get_optional_client_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new user session or resume an existing one.
    - No session_id: Generates a fresh UUID session with optional display_name and client_id.
    - With session_id: Resumes existing session (403 if synthetic), updates last_seen_at,
      attaches display_name if provided, and binds client_id if not already set.
      If unknown session_id, creates it.
    """
    req = payload or SessionCreateRequest()
    if not req.session_id:
        new_id = str(uuid.uuid4())
        new_sess = Session(
            id=new_id,
            client_id=client_id,
            display_name=req.display_name,
            last_seen_at=func.now(),
            is_synthetic=False,
        )
        db.add(new_sess)
        await db.commit()
        return await _build_session_out(db, new_id)

    target_id = req.session_id
    stmt = select(Session).where(Session.id == target_id)
    res = await db.execute(stmt)
    existing = res.scalar_one_or_none()

    if existing:
        if existing.is_synthetic:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Synthetic demo sessions are read-only",
            )
        existing.last_seen_at = func.now()
        if req.display_name is not None:
            existing.display_name = req.display_name
        if client_id and existing.client_id is None:
            existing.client_id = client_id
        await db.commit()
    else:
        new_sess = Session(
            id=target_id,
            client_id=client_id,
            display_name=req.display_name,
            last_seen_at=func.now(),
            is_synthetic=False,
        )
        db.add(new_sess)
        await db.commit()

    return await _build_session_out(db, target_id)


@router.get("/session", response_model=SessionOut)
async def get_user_session(
    session_id: str = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve active user session details, liked items, rated items, and recent recommendations.
    Strictly read-only; raises 404 if the session does not exist.
    """
    return await _build_session_out(db, session_id)


@router.get("/session/history", response_model=SessionHistoryResponse)
async def get_session_history(
    session_id: str = Depends(get_session_id),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve paginated recommendation history logs for a session, newest first.
    """
    sess_res = await db.execute(select(Session.id).where(Session.id == session_id))
    if not sess_res.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    total_res = await db.execute(
        select(func.count(RecommendationLog.id)).where(RecommendationLog.session_id == session_id)
    )
    total = total_res.scalar_one()

    offset = (page - 1) * page_size
    stmt = (
        select(RecommendationLog)
        .where(RecommendationLog.session_id == session_id)
        .order_by(RecommendationLog.created_at.desc(), RecommendationLog.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    logs = (await db.execute(stmt)).scalars().all()

    all_input_pids = set()
    for log in logs:
        if log.input_product_ids:
            all_input_pids.update(log.input_product_ids)

    title_map = {}
    if all_input_pids:
        p_res = await db.execute(select(Product.id, Product.title).where(Product.id.in_(all_input_pids)))
        title_map = dict(p_res.all())

    items = []
    for log in logs:
        input_prods = [
            RecommendationLogProduct(id=pid, title=title_map.get(pid, f"Product #{pid}"))
            for pid in (log.input_product_ids or [])
        ]
        log_items = [
            RecommendationLogItem(
                id=item["id"],
                title=item.get("title", ""),
                reason=item.get("reason", ""),
                also_liked_by=item.get("also_liked_by", 0),
                candidate_source=item.get("candidate_source", "content"),
            )
            for item in (log.items or [])
        ]
        items.append(
            RecommendationLogOut(
                id=log.id,
                created_at=log.created_at,
                source=log.source,
                model=log.model,
                latency_ms=log.latency_ms,
                input_products=input_prods,
                items=log_items,
            )
        )

    return SessionHistoryResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/sessions", response_model=List[ClientSessionItem])
async def list_client_sessions(
    client_id: str = Depends(get_client_id),
    db: AsyncSession = Depends(get_db),
):
    """
    List up to 50 active sessions belonging to the calling browser client (X-Client-ID required),
    ordered by newest last_seen_at first. Excludes synthetic sessions.
    """
    liked_subq = (
        select(func.count(Interaction.id))
        .where(Interaction.session_id == Session.id, Interaction.is_liked == True)
        .scalar_subquery()
    )
    rated_subq = (
        select(func.count(Interaction.id))
        .where(Interaction.session_id == Session.id, Interaction.rating.isnot(None))
        .scalar_subquery()
    )
    rec_subq = (
        select(func.count(RecommendationLog.id))
        .where(RecommendationLog.session_id == Session.id)
        .scalar_subquery()
    )

    stmt = (
        select(
            Session.id,
            Session.display_name,
            Session.created_at,
            Session.last_seen_at,
            liked_subq.label("liked_count"),
            rated_subq.label("rated_count"),
            rec_subq.label("recommendation_count"),
        )
        .where(Session.client_id == client_id, Session.is_synthetic == False)
        .order_by(Session.last_seen_at.desc())
        .limit(50)
    )

    res = await db.execute(stmt)
    rows = res.all()

    return [
        ClientSessionItem(
            id=r.id,
            display_name=r.display_name,
            created_at=r.created_at,
            last_seen_at=r.last_seen_at,
            liked_count=r.liked_count or 0,
            rated_count=r.rated_count or 0,
            recommendation_count=r.recommendation_count or 0,
        )
        for r in rows
    ]


@router.post("/session/reset", response_model=SessionOut)
async def reset_user_session(
    session_id: str = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Reset all likes, ratings, and recommendation history for a session to start fresh.
    """
    stmt = select(Session).where(Session.id == session_id)
    res = await db.execute(stmt)
    sess = res.scalar_one_or_none()
    if not sess:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if sess.is_synthetic:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Synthetic demo sessions cannot be reset")

    await db.execute(delete(Interaction).where(Interaction.session_id == session_id))
    await db.execute(delete(RecommendationLog).where(RecommendationLog.session_id == session_id))
    sess.last_seen_at = func.now()
    await db.commit()

    return await _build_session_out(db, session_id)
