from typing import Optional
from fastapi import APIRouter, Depends, Query, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas import RecommendationRequest, RecommendationResponse
from app.services.recommender import GeminiRecommenderService

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get("", response_model=RecommendationResponse)
async def get_recommendations_get(
    session_id: Optional[str] = Query(None, description="Active session UUID"),
    x_session_id: Optional[str] = Header(None, alias="X-Session-ID"),
    limit: int = Query(4, ge=1, le=12, description="Number of recommendations to retrieve"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve personalized product recommendations based on active session's liked products.
    """
    active_session_id = session_id or x_session_id
    if not active_session_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session ID is required via query parameter or X-Session-ID header",
        )

    return await GeminiRecommenderService.get_recommendations(
        session_id=active_session_id,
        limit=limit,
        db=db,
    )


@router.post("", response_model=RecommendationResponse)
async def get_recommendations_post(
    payload: RecommendationRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    POST variant for retrieving personalized recommendations.
    """
    return await GeminiRecommenderService.get_recommendations(
        session_id=payload.session_id,
        limit=payload.limit or 4,
        db=db,
    )
