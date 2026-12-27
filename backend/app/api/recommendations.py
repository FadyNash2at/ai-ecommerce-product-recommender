from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session_id
from app.database import get_db
from app.schemas import RecommendationRequest, RecommendationResponse
from app.services.recommender import GeminiRecommenderService

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get("", response_model=RecommendationResponse)
async def get_recommendations_get(
    session_id: str = Depends(get_session_id),
    limit: int = Query(4, ge=1, le=12, description="Number of recommendations to retrieve"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve personalized product recommendations based on active session's liked products.
    """
    return await GeminiRecommenderService.get_recommendations(
        session_id=session_id,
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
