from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session_id, get_optional_session_id
from app.database import get_db
from app.models import Product
from app.schemas import RecommendationRequest, RecommendationResponse
from app.services.recommender import GeminiRecommenderService

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get("", response_model=RecommendationResponse)
async def get_recommendations_get(
    session_id: str = Depends(get_session_id),
    limit: int = Query(4, ge=1, le=12, description="Number of recommendations to retrieve"),
    refresh: bool = Query(False, description="Bypass cache and force fresh generation"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve personalized product recommendations based on active session's liked products.
    """
    return await GeminiRecommenderService.get_recommendations(
        db=db,
        limit=limit,
        session_id=session_id,
        refresh=refresh,
    )


@router.post("", response_model=RecommendationResponse)
async def get_recommendations_post(
    payload: RecommendationRequest,
    header_session_id: Optional[str] = Depends(get_optional_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    POST variant for retrieving personalized recommendations.
    Accepts product_ids (stateless), session_id, or both.
    """
    session_id = payload.session_id or header_session_id

    if payload.product_ids:
        stmt = select(Product.id).where(Product.id.in_(payload.product_ids))
        res = await db.execute(stmt)
        existing_ids = set(res.scalars().all())
        unknown_ids = [pid for pid in payload.product_ids if pid not in existing_ids]
        if unknown_ids:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown product_ids: {unknown_ids}",
            )

    return await GeminiRecommenderService.get_recommendations(
        db=db,
        limit=payload.limit or 4,
        session_id=session_id,
        product_ids=payload.product_ids,
        refresh=payload.refresh,
    )
