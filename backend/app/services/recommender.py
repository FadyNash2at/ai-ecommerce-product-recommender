import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import List, Dict, Any, Optional, Tuple, Set
from pydantic import BaseModel
from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from google import genai
from google.genai import types

from app.config import settings
from app.models import Product, Interaction, Session, RecommendationLog
from app.schemas import RecommendationItem, RecommendationResponse, AIMetadata
from app.services.collaborative import co_liked_products
from app.services.cache import recommendation_cache, recommendation_single_flight

logger = logging.getLogger("recommender")
logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# Module-level 429 rate-limit cooldown timestamp (time.monotonic)
_cooldown_until: float = 0.0


def set_cooldown(seconds: Optional[int] = None) -> None:
    global _cooldown_until
    cooldown_secs = seconds if seconds is not None else settings.GEMINI_COOLDOWN_SECONDS
    _cooldown_until = time.monotonic() + cooldown_secs


def is_in_cooldown() -> bool:
    return time.monotonic() < _cooldown_until


def reset_cooldown() -> None:
    global _cooldown_until
    _cooldown_until = 0.0


def _is_rate_limited_error(exc: Any) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code == 429:
        return True
    msg = str(exc)
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        return True
    return False


def make_cache_key(
    model: str,
    limit: int,
    positive_ids: List[int],
    negative_ids: List[int],
    session_id: Optional[str],
) -> str:
    pos_str = ",".join(str(i) for i in sorted(positive_ids))
    neg_str = ",".join(str(i) for i in sorted(negative_ids))
    sess_str = session_id if session_id else "stateless"
    raw = f"{model}|{limit}|{pos_str}|{neg_str}|{sess_str}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class CandidateItem:
    product: Product
    also_liked_by: int = 0
    because_you_liked: List[int] = field(default_factory=list)
    candidate_source: str = "content"


def _extract_cand_info(c: Any) -> Tuple[Product, int, List[int], str]:
    if isinstance(c, CandidateItem):
        return c.product, c.also_liked_by, c.because_you_liked, c.candidate_source
    if hasattr(c, "product") and isinstance(c.product, Product):
        return (
            c.product,
            getattr(c, "also_liked_by", 0),
            getattr(c, "because_you_liked", []),
            getattr(c, "candidate_source", "content"),
        )
    return (
        c,
        getattr(c, "also_liked_by", 0),
        getattr(c, "because_you_liked", []),
        getattr(c, "candidate_source", "content"),
    )

# Structured Output Schemas for Gemini SDK
class GeminiRec(BaseModel):
    id: int
    reason: str


class GeminiRecList(BaseModel):
    recommendations: List[GeminiRec]


# Module-level lazy client
_genai_client: Optional[genai.Client] = None


def _get_genai_client() -> Optional[genai.Client]:
    """Lazily initializes and returns the Google GenAI client when an API key is available."""
    global _genai_client
    api_key = settings.GEMINI_API_KEY.strip() if settings.GEMINI_API_KEY else ""
    if not api_key:
        return None
    if _genai_client is None:
        _genai_client = genai.Client(api_key=api_key)
    return _genai_client


class GeminiRecommenderService:
    """
    AI Recommendation engine powered by Google Gemini Studio.
    Provides personalized e-commerce recommendations based on session interaction history.
    """

    @classmethod
    async def get_recommendations(
        cls,
        db: AsyncSession = None,
        limit: int = 4,
        session_id: Optional[str] = None,
        product_ids: Optional[List[int]] = None,
        refresh: bool = False,
        **kwargs,
    ) -> RecommendationResponse:
        refresh = refresh or kwargs.get("refresh", False)

        # Support legacy positional call (session_id, limit, db)
        if isinstance(db, str):
            legacy_session_id = db
            legacy_limit = limit
            legacy_db = kwargs.get("db", session_id)
            db = legacy_db
            limit = legacy_limit
            session_id = legacy_session_id

        start_time = time.perf_counter()

        liked_rows: List[Tuple[Any, Product]] = []
        disliked_rows: List[Tuple[Any, Product]] = []
        liked_products: List[Product] = []
        disliked_products: List[Product] = []
        liked_ids: List[int] = []
        disliked_ids: List[int] = []
        session_liked_ids: List[int] = []

        # 1. Determine user profile: product_ids (stateless) takes precedence over session likes
        if product_ids:
            positive_ids = list(product_ids)
            stmt = select(Product).where(Product.id.in_(positive_ids))
            res = await db.execute(stmt)
            prod_map = {p.id: p for p in res.scalars().all()}
            liked_products = [prod_map[pid] for pid in positive_ids if pid in prod_map]
            liked_ids = [p.id for p in liked_products]
            liked_rows = [(SimpleNamespace(rating=None), p) for p in liked_products]

            if session_id:
                inter_stmt = (
                    select(Interaction, Product)
                    .join(Product, Interaction.product_id == Product.id)
                    .where(Interaction.session_id == session_id)
                    .order_by(Interaction.updated_at.desc())
                )
                inter_res = await db.execute(inter_stmt)
                all_rows = inter_res.all()

                session_liked_ids = [
                    prod.id
                    for inter, prod in all_rows
                    if inter.is_liked or (inter.rating is not None and inter.rating >= 4)
                ]
                disliked_rows = [
                    (inter, prod)
                    for inter, prod in all_rows
                    if (inter.rating is not None and inter.rating <= 2) and not inter.is_liked
                ]
                disliked_products = [prod for _, prod in disliked_rows]
                disliked_ids = [p.id for p in disliked_products]

            exclude_ids = list(set(liked_ids + disliked_ids + session_liked_ids))

        elif session_id:
            inter_stmt = (
                select(Interaction, Product)
                .join(Product, Interaction.product_id == Product.id)
                .where(Interaction.session_id == session_id)
                .order_by(Interaction.updated_at.desc())
            )
            inter_res = await db.execute(inter_stmt)
            all_rows = inter_res.all()

            # Classify interactions: positive (liked or rating >= 4), negative (rating <= 2 and not liked)
            liked_rows = [
                (inter, prod)
                for inter, prod in all_rows
                if inter.is_liked or (inter.rating is not None and inter.rating >= 4)
            ]
            disliked_rows = [
                (inter, prod)
                for inter, prod in all_rows
                if (inter.rating is not None and inter.rating <= 2) and not inter.is_liked
            ]

            liked_products = [prod for _, prod in liked_rows]
            disliked_products = [prod for _, prod in disliked_rows]

            liked_ids = [p.id for p in liked_products]
            disliked_ids = [p.id for p in disliked_products]
            exclude_ids = list(set(liked_ids + disliked_ids))
        else:
            exclude_ids = []

        user_profile_summary = [
            {
                "id": prod.id,
                "title": prod.title,
                "category": prod.category,
                "brand": getattr(prod, "brand", None),
                "user_rating": getattr(inter, "rating", None),
                "tags": prod.tags or [],
            }
            for inter, prod in liked_rows[:8]
        ]

        # 2. Cold Start check: User has no positive signals yet
        if not liked_products:
            cand_stmt = select(Product)
            if disliked_ids:
                cand_stmt = cand_stmt.where(Product.id.not_in(disliked_ids))
            cand_stmt = cand_stmt.order_by(Product.rating_count.desc())

            cand_res = await db.execute(cand_stmt)
            candidates = cand_res.scalars().all()

            if not candidates:
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                empty_metadata = AIMetadata(
                    model="Catalog Exhausted",
                    source="empty_catalog",
                    status="no_candidates",
                    latency_ms=latency_ms,
                    generated_at=datetime.now(timezone.utc).isoformat(),
                    user_profile=user_profile_summary,
                    candidate_count=0,
                    summary="All catalog products have already been liked or excluded in this session.",
                )
                if not settings.DEBUG_AI:
                    empty_metadata.prompt_used = None
                    empty_metadata.raw_response = None
                return RecommendationResponse(
                    session_id=session_id,
                    recommendations=[],
                    based_on_product_ids=liked_ids,
                    source="empty_catalog",
                    ai_metadata=empty_metadata,
                    cached=False,
                )

            latency_ms = int((time.perf_counter() - start_time) * 1000)
            fallback_items = cls._build_cold_start_recommendations(candidates, limit)
            metadata = AIMetadata(
                model="Cold-Start Popularity Engine",
                source="fallback_popularity",
                status="success",
                latency_ms=latency_ms,
                generated_at=datetime.now(timezone.utc).isoformat(),
                user_profile=[],
                candidate_count=len(candidates),
                prompt_used=(
                    "Cold-Start Rule: Session has 0 positive items.\n"
                    "Action: Scored candidates by rating score and review volume to suggest popular trending products."
                ),
                raw_response=json.dumps(
                    {
                        "strategy": "popularity_ranking",
                        "criteria": "rating >= 4.5 and review_count desc",
                        "selected_ids": [p.id for p in fallback_items],
                    },
                    indent=2,
                ),
                summary="Cold-start state: No products have positive signals yet. Displaying top-rated trending items across the catalog.",
            )
            if not settings.DEBUG_AI:
                metadata.prompt_used = None
                metadata.raw_response = None

            cls._log_ai_event(session_id, "FALLBACK_POPULARITY", metadata.model, latency_ms, [], fallback_items)
            await cls._record_log(
                db=db,
                session_id=session_id,
                input_product_ids=[],
                negative_product_ids=disliked_ids,
                recommendations=fallback_items,
                source="fallback_popularity",
                model=metadata.model,
                latency_ms=latency_ms,
            )
            return RecommendationResponse(
                session_id=session_id,
                recommendations=fallback_items,
                based_on_product_ids=[],
                source="fallback_popularity",
                ai_metadata=metadata,
                cached=False,
            )

        # Cache check for engaged users:
        cache_key = make_cache_key(settings.GEMINI_MODEL, limit, liked_ids, disliked_ids, session_id)
        if not refresh:
            cached_resp = recommendation_cache.get(cache_key)
            if cached_resp is not None:
                hit_resp = cached_resp.model_copy(deep=True)
                hit_resp.cached = True
                if hit_resp.ai_metadata:
                    hit_resp.ai_metadata.latency_ms = int((time.perf_counter() - start_time) * 1000)
                cls._log_ai_event(session_id, "GEMINI (CACHE_HIT)", hit_resp.ai_metadata.model, hit_resp.ai_metadata.latency_ms, user_profile_summary, hit_resp.recommendations)
                return hit_resp

        async with recommendation_single_flight.acquire(cache_key):
            # Double-check cache after acquiring single-flight lock
            if not refresh:
                cached_resp = recommendation_cache.get(cache_key)
                if cached_resp is not None:
                    hit_resp = cached_resp.model_copy(deep=True)
                    hit_resp.cached = True
                    if hit_resp.ai_metadata:
                        hit_resp.ai_metadata.latency_ms = int((time.perf_counter() - start_time) * 1000)
                    cls._log_ai_event(session_id, "GEMINI (CACHE_HIT)", hit_resp.ai_metadata.model, hit_resp.ai_metadata.latency_ms, user_profile_summary, hit_resp.recommendations)
                    return hit_resp

            # 3. Candidate Generation for engaged users: Collaborative + Content
            # 3.1 Collaborative candidates via co-likes
            co_results = await co_liked_products(
                db=db,
                seed_product_ids=liked_ids,
                exclude_session_id=session_id,
                exclude_product_ids=set(exclude_ids),
                limit=15,
            )

            co_candidates: List[CandidateItem] = []
            co_pids = [item["product_id"] for item in co_results]
            if co_pids:
                p_stmt = select(Product).where(Product.id.in_(co_pids))
                p_res = await db.execute(p_stmt)
                p_map = {p.id: p for p in p_res.scalars().all()}
                for item in co_results:
                    pid = item["product_id"]
                    if pid in p_map:
                        co_candidates.append(
                            CandidateItem(
                                product=p_map[pid],
                                also_liked_by=item["also_liked_by"],
                                because_you_liked=item["because_you_liked"],
                                candidate_source="collaborative",
                            )
                        )

            # 3.2 Content-based candidates to fill up to 20
            needed = 20 - len(co_candidates)
            chosen_ids = set(exclude_ids) | {c.product.id for c in co_candidates}
            content_candidates: List[CandidateItem] = []

            if needed > 0:
                content_stmt = select(Product)
                if chosen_ids:
                    content_stmt = content_stmt.where(Product.id.not_in(chosen_ids))
                content_res = await db.execute(content_stmt)
                all_content_pool = content_res.scalars().all()

                liked_categories = {p.category for p in liked_products}
                liked_tags = set()
                for p in liked_products:
                    if p.tags:
                        liked_tags.update(t.lower() for t in p.tags)

                scored_pool = []
                for p in all_content_pool:
                    score = 0.0
                    if p.category in liked_categories:
                        score += 3.0
                    p_tags = set(t.lower() for t in (p.tags or []))
                    score += len(liked_tags.intersection(p_tags)) * 1.5
                    score += (p.rating or 4.0) * 0.2
                    scored_pool.append((score, p))

                scored_pool.sort(key=lambda x: (x[0], x[1].rating_count or 0), reverse=True)
                for _, p in scored_pool[:needed]:
                    content_candidates.append(
                        CandidateItem(
                            product=p,
                            also_liked_by=0,
                            because_you_liked=[],
                            candidate_source="content",
                        )
                    )

            candidates: List[CandidateItem] = co_candidates + content_candidates

            # Handle edge case: no candidates left
            if not candidates:
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                exhausted_metadata = AIMetadata(
                    model="Catalog Exhausted",
                    source="empty_catalog",
                    status="no_candidates",
                    latency_ms=latency_ms,
                    generated_at=datetime.now(timezone.utc).isoformat(),
                    user_profile=user_profile_summary,
                    candidate_count=0,
                    summary="All catalog products have already been liked or excluded in this session.",
                )
                if not settings.DEBUG_AI:
                    exhausted_metadata.prompt_used = None
                    exhausted_metadata.raw_response = None
                return RecommendationResponse(
                    session_id=session_id,
                    recommendations=[],
                    based_on_product_ids=liked_ids,
                    source="empty_catalog",
                    ai_metadata=exhausted_metadata,
                    cached=False,
                )

            collab_count = len(co_candidates)
            content_count = len(content_candidates)
            cand_breakdown = f"{collab_count} collaborative + {content_count} content candidates analyzed"

            # 4. Check if Gemini API Key is configured
            api_key = settings.GEMINI_API_KEY.strip() if settings.GEMINI_API_KEY else None
            if not api_key:
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                heuristic_items = cls._build_heuristic_recommendations(
                    liked_products, candidates, limit, disliked_products=disliked_products
                )
                liked_categories = sorted(list({p.category for p in liked_products}))
                metadata = AIMetadata(
                    model="Content-Based Heuristic Engine",
                    source="fallback_heuristic",
                    status="success",
                    latency_ms=latency_ms,
                    generated_at=datetime.now(timezone.utc).isoformat(),
                    user_profile=user_profile_summary,
                    candidate_count=len(candidates),
                    prompt_used=(
                        "Collaborative + Content Similarity Matcher (Heuristic fallback):\n"
                        f"1. Target Categories: {', '.join(liked_categories)}\n"
                        "2. Scoring Formula: Co-like Boost (+1.5 * min(also_liked_by, 4)) + Category Match (+3.0) + Tag Overlap (+1.5/tag)\n"
                        f"3. Ingested Liked IDs: {liked_ids}\n"
                        f"4. Candidate Breakdown: {cand_breakdown}"
                    ),
                    raw_response=json.dumps(
                        {
                            "engine": "heuristic_similarity",
                            "status": "success",
                            "note": "GEMINI_API_KEY is empty. Using deterministic collaborative & content-based recommender.",
                            "analyzed_categories": liked_categories,
                            "candidates_breakdown": cand_breakdown,
                            "recommendations": [
                                {
                                    "id": r.id,
                                    "title": r.title,
                                    "reason": r.reason,
                                    "also_liked_by": r.also_liked_by,
                                    "candidate_source": r.candidate_source,
                                }
                                for r in heuristic_items
                            ],
                        },
                        indent=2,
                    ),
                    summary=f"Heuristic engine analyzed {len(liked_products)} positive item(s) ({cand_breakdown}). Matched categories ({', '.join(liked_categories)}) and co-like history across {len(candidates)} candidates.",
                )
                if not settings.DEBUG_AI:
                    metadata.prompt_used = None
                    metadata.raw_response = None

                cls._log_ai_event(session_id, "FALLBACK_HEURISTIC", metadata.model, latency_ms, user_profile_summary, heuristic_items)
                await cls._record_log(
                    db=db,
                    session_id=session_id,
                    input_product_ids=liked_ids,
                    negative_product_ids=disliked_ids,
                    recommendations=heuristic_items,
                    source="fallback_heuristic",
                    model=metadata.model,
                    latency_ms=latency_ms,
                )
                return RecommendationResponse(
                    session_id=session_id,
                    recommendations=heuristic_items,
                    based_on_product_ids=liked_ids,
                    source="fallback_heuristic",
                    ai_metadata=metadata,
                    cached=False,
                )

            # Check 429 rate limit cooldown
            if is_in_cooldown():
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                heuristic_items = cls._build_heuristic_recommendations(
                    liked_products, candidates, limit, disliked_products=disliked_products
                )
                metadata = AIMetadata(
                    model="Content-Based Heuristic (Rate Limit Cooldown)",
                    source="fallback_heuristic",
                    status="fallback_rate_limited",
                    latency_ms=latency_ms,
                    generated_at=datetime.now(timezone.utc).isoformat(),
                    user_profile=user_profile_summary,
                    candidate_count=len(candidates),
                    prompt_used="Gemini API in cooldown due to HTTP 429 rate limit.",
                    raw_response=json.dumps({"status": "cooldown", "reason": "429_rate_limited"}, indent=2),
                    summary=f"AI quota cooldown active ({settings.GEMINI_COOLDOWN_SECONDS}s). Displaying high-relevance heuristic recommendations ({cand_breakdown}).",
                )
                if not settings.DEBUG_AI:
                    metadata.prompt_used = None
                    metadata.raw_response = None

                cls._log_ai_event(session_id, "FALLBACK_RATE_LIMITED", metadata.model, latency_ms, user_profile_summary, heuristic_items)
                await cls._record_log(
                    db=db,
                    session_id=session_id,
                    input_product_ids=liked_ids,
                    negative_product_ids=disliked_ids,
                    recommendations=heuristic_items,
                    source="fallback_heuristic",
                    model=metadata.model,
                    latency_ms=latency_ms,
                )
                return RecommendationResponse(
                    session_id=session_id,
                    recommendations=heuristic_items,
                    based_on_product_ids=liked_ids,
                    source="fallback_heuristic",
                    ai_metadata=metadata,
                    cached=False,
                )

            # 5. Call Google Gemini API
            try:
                ai_recommendations, raw_text, prompt_used, error_msg = await cls._call_gemini_api(
                    api_key=api_key,
                    model_name=settings.GEMINI_MODEL,
                    liked_rows=liked_rows,
                    candidates=candidates,
                    limit=limit,
                    disliked_rows=disliked_rows,
                )
            except Exception as exc:
                if _is_rate_limited_error(exc):
                    set_cooldown(settings.GEMINI_COOLDOWN_SECONDS)
                    logger.warning(
                        f"Gemini API rate limit reached (429/RESOURCE_EXHAUSTED). Entering cooldown for {settings.GEMINI_COOLDOWN_SECONDS}s."
                    )
                ai_recommendations = None
                raw_text = None
                prompt_used = None
                error_msg = str(exc)

            latency_ms = int((time.perf_counter() - start_time) * 1000)

            if ai_recommendations:
                # Top up if Gemini returned fewer items than requested limit
                top_up_items = []
                if len(ai_recommendations) < limit:
                    heuristic_all = cls._build_heuristic_recommendations(
                        liked_products, candidates, limit, disliked_products=disliked_products
                    )
                    gemini_ids = {r.id for r in ai_recommendations}
                    needed = limit - len(ai_recommendations)
                    for h_item in heuristic_all:
                        if h_item.id not in gemini_ids:
                            h_item.ranked_by = "heuristic"
                            top_up_items.append(h_item)
                            if len(top_up_items) == needed:
                                break
                    ai_recommendations = ai_recommendations + top_up_items

                if top_up_items:
                    summary_str = f"{len(ai_recommendations) - len(top_up_items)} ranked by Gemini, {len(top_up_items)} filled by heuristic. {cand_breakdown}."
                else:
                    summary_str = f"Gemini analyzed {len(liked_products)} liked product(s) against candidates ({cand_breakdown}) and generated personalized collaborative reasoning."

                metadata = AIMetadata(
                    model=f"Google Gemini Studio ({settings.GEMINI_MODEL})",
                    source="gemini",
                    status="success",
                    latency_ms=latency_ms,
                    generated_at=datetime.now(timezone.utc).isoformat(),
                    user_profile=user_profile_summary,
                    candidate_count=min(len(candidates), 20),
                    prompt_used=prompt_used,
                    raw_response=raw_text,
                    summary=summary_str,
                )
                if not settings.DEBUG_AI:
                    metadata.prompt_used = None
                    metadata.raw_response = None

                final_resp = RecommendationResponse(
                    session_id=session_id,
                    recommendations=ai_recommendations,
                    based_on_product_ids=liked_ids,
                    source="gemini",
                    ai_metadata=metadata,
                    cached=False,
                )
                recommendation_cache.set(cache_key, final_resp)

                cls._log_ai_event(session_id, "GEMINI", metadata.model, latency_ms, user_profile_summary, ai_recommendations)
                await cls._record_log(
                    db=db,
                    session_id=session_id,
                    input_product_ids=liked_ids,
                    negative_product_ids=disliked_ids,
                    recommendations=ai_recommendations,
                    source="gemini",
                    model=metadata.model,
                    latency_ms=latency_ms,
                )
                return final_resp

            # 6. Fallback if AI call failed completely
            is_rate_limited = is_in_cooldown() or (error_msg and ("429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg))
            if is_rate_limited and not is_in_cooldown():
                set_cooldown(settings.GEMINI_COOLDOWN_SECONDS)
                logger.warning(
                    f"Gemini API rate limit reached (429/RESOURCE_EXHAUSTED). Entering cooldown for {settings.GEMINI_COOLDOWN_SECONDS}s."
                )

            fallback_status = "fallback_rate_limited" if is_rate_limited else "fallback_due_to_api_error"

            heuristic_items = cls._build_heuristic_recommendations(
                liked_products, candidates, limit, disliked_products=disliked_products
            )
            metadata = AIMetadata(
                model="Content-Based Heuristic (Gemini Fallback)",
                source="fallback_heuristic",
                status=fallback_status,
                latency_ms=latency_ms,
                generated_at=datetime.now(timezone.utc).isoformat(),
                user_profile=user_profile_summary,
                candidate_count=len(candidates),
                prompt_used=prompt_used,
                raw_response=raw_text or json.dumps({"error": error_msg or "Unknown API error"}, indent=2),
                summary=f"Gemini API returned an error ({error_msg}). Engaged fallback heuristic engine ({cand_breakdown}) to guarantee seamless recommendations.",
            )
            if not settings.DEBUG_AI:
                metadata.prompt_used = None
                metadata.raw_response = None

            cls._log_ai_event(session_id, "FALLBACK_HEURISTIC_AFTER_ERROR", metadata.model, latency_ms, user_profile_summary, heuristic_items)
            await cls._record_log(
                db=db,
                session_id=session_id,
                input_product_ids=liked_ids,
                negative_product_ids=disliked_ids,
                recommendations=heuristic_items,
                source="fallback_heuristic",
                model=metadata.model,
                latency_ms=latency_ms,
            )
            return RecommendationResponse(
                session_id=session_id,
                recommendations=heuristic_items,
                based_on_product_ids=liked_ids,
                source="fallback_heuristic",
                ai_metadata=metadata,
                cached=False,
            )

    @classmethod
    async def _record_log(
        cls,
        db: Optional[AsyncSession],
        session_id: Optional[str],
        input_product_ids: List[int],
        negative_product_ids: List[int],
        recommendations: List[RecommendationItem],
        source: str,
        model: str,
        latency_ms: int,
    ):
        """Asynchronously record a recommendation run in recommendation_logs table without blocking or failing recommendations."""
        if db is None or source == "empty_catalog" or not recommendations:
            return
        try:
            if session_id:
                await db.execute(
                    update(Session)
                    .where(Session.id == session_id)
                    .values(last_seen_at=func.now())
                )
            items_payload = [
                {
                    "id": r.id,
                    "title": r.title,
                    "reason": r.reason,
                    "also_liked_by": getattr(r, "also_liked_by", 0),
                    "candidate_source": getattr(r, "candidate_source", "content"),
                }
                for r in recommendations
            ]
            log_entry = RecommendationLog(
                session_id=session_id,
                input_product_ids=input_product_ids,
                negative_product_ids=negative_product_ids,
                items=items_payload,
                source=source,
                model=model,
                latency_ms=latency_ms,
            )
            db.add(log_entry)
            await db.commit()
        except Exception as exc:
            logger.warning(f"Failed to record recommendation log: {exc}")
            await db.rollback()

    @classmethod
    def _log_ai_event(
        cls,
        session_id: Optional[str],
        engine: str,
        model: str,
        latency_ms: int,
        user_profile: List[dict],
        recommendations: List[RecommendationItem],
    ):
        """Prints formatted, high-visibility log traces for the developer in terminal."""
        sess_label = session_id[:12] if session_id else "stateless"
        lines = [
            "",
            "╭──────────────────────────────────────────────────────────────────────────╮",
            f"│ 🤖 [AI RECOMMENDER TRACE] Session: {sess_label:<15}                 │",
            f"│ ⚡ Engine: {engine} | Model: {model}                                     │",
            f"│ ⏱️  Round-trip Latency: {latency_ms}ms                                    │",
        ]
        if user_profile:
            lines.append("│ 👤 User Liked Profile:                                                   │")
            for p in user_profile[:4]:
                rating_badge = f" [Rated: {p['user_rating']}★]" if p.get("user_rating") else ""
                lines.append(f"│   • [#{p['id']}] {p['title'][:36]:<36} ({p['category']}){rating_badge}")
        lines.append(f"│ 🎯 Generated {len(recommendations)} Recommendations:                                      │")
        for r in recommendations:
            lines.append(f"│   → [#{r.id}] {r.title[:28]:<28} | \"{r.reason[:40]}...\"")
        lines.append("╰──────────────────────────────────────────────────────────────────────────╯")
        lines.append("")
        logger.info("\n".join(lines))

    @classmethod
    def _build_cold_start_recommendations(
        cls, candidates: List[Any], limit: int
    ) -> List[RecommendationItem]:
        """Cold-start strategy: return highest rated trending products."""
        unwrapped = []
        for c in candidates:
            p, also_liked_by, because_you_liked, candidate_source = _extract_cand_info(c)
            unwrapped.append(p)

        top_candidates = sorted(
            unwrapped, key=lambda p: (p.rating or 0, p.rating_count or 0), reverse=True
        )[:limit]

        recs = []
        for p in top_candidates:
            recs.append(
                RecommendationItem(
                    id=p.id,
                    title=p.title,
                    description=p.description,
                    category=p.category,
                    brand=getattr(p, "brand", None),
                    price=p.price,
                    image_url=p.image_url,
                    rating=p.rating,
                    tags=p.tags or [],
                    specs=getattr(p, "specs", {}) or {},
                    reason=f"Popular favorite in {p.category} with {p.rating}★ rating",
                    confidence=None,
                    also_liked_by=0,
                    because_you_liked=[],
                    candidate_source="content",
                    ranked_by="heuristic",
                )
            )
        return recs

    @classmethod
    def _build_heuristic_recommendations(
        cls,
        liked_products: List[Product],
        candidates: List[Any],
        limit: int,
        disliked_products: Optional[List[Product]] = None,
    ) -> List[RecommendationItem]:
        """
        Content & collaborative heuristic recommender: incorporates peer co-like evidence
        (+1.5 * min(also_liked_by, 4)), matches categories & tags of liked items,
        while penalising items matching disliked categories or tags.
        """
        liked_categories = {p.category for p in liked_products}
        liked_tags = set()
        for p in liked_products:
            if p.tags:
                liked_tags.update(t.lower() for t in p.tags)

        disliked_categories = {p.category for p in (disliked_products or [])}
        disliked_tags = set()
        for p in (disliked_products or []):
            if p.tags:
                disliked_tags.update(t.lower() for t in p.tags)

        seed_id_to_title = {p.id: p.title for p in liked_products}

        scored_candidates = []
        for c in candidates:
            prod, also_liked_by, because_you_liked, candidate_source = _extract_cand_info(c)
            score = 0.0
            reasons = []

            # Collaborative co-like boost
            if also_liked_by > 0:
                score += 1.5 * min(also_liked_by, 4)

            # Category match
            if prod.category in liked_categories:
                score += 3.0
                reasons.append(f"matches your interest in {prod.category}")

            # Tag overlap
            c_tags = set(t.lower() for t in (prod.tags or []))
            overlap = liked_tags.intersection(c_tags)
            if overlap:
                score += len(overlap) * 1.5
                reasons.append(f"shares tags: {', '.join(list(overlap)[:2])}")

            # Rating boost
            score += (prod.rating or 4.0) * 0.2

            # Disliked penalties (-2.0 for shared category, -1.0 per shared tag)
            if prod.category in disliked_categories:
                score -= 2.0
            disliked_overlap = disliked_tags.intersection(c_tags)
            if disliked_overlap:
                score -= len(disliked_overlap) * 1.0

            # Explanation reason generation
            if also_liked_by > 0:
                first_seed_id = because_you_liked[0] if because_you_liked else None
                first_title = seed_id_to_title.get(first_seed_id)
                if first_title:
                    reason_str = f"Users who liked {first_title} also liked this"
                else:
                    reason_str = f"Shoppers who share your tastes frequently co-liked this"
            elif reasons:
                reason_str = f"Recommended because it {', and '.join(reasons)}"
            else:
                reason_str = f"Trending pick in {prod.category} that pairs well with your selections"

            scored_candidates.append(
                (score, prod, reason_str, also_liked_by, because_you_liked, candidate_source)
            )

        scored_candidates.sort(key=lambda x: x[0], reverse=True)
        top_picks = scored_candidates[:limit]

        recs = []
        for score, p, reason, also_liked_by, because_you_liked, candidate_source in top_picks:
            recs.append(
                RecommendationItem(
                    id=p.id,
                    title=p.title,
                    description=p.description,
                    category=p.category,
                    brand=getattr(p, "brand", None),
                    price=p.price,
                    image_url=p.image_url,
                    rating=p.rating,
                    tags=p.tags or [],
                    specs=getattr(p, "specs", {}) or {},
                    reason=reason,
                    confidence=None,
                    also_liked_by=also_liked_by,
                    because_you_liked=because_you_liked,
                    candidate_source=candidate_source,
                    ranked_by="heuristic",
                )
            )
        return recs

    @classmethod
    async def _call_gemini_api(
        cls,
        api_key: str,
        model_name: str,
        liked_rows: List[Any],
        candidates: List[Any],
        limit: int,
        disliked_rows: Optional[List[Any]] = None,
    ) -> Tuple[Optional[List[RecommendationItem]], Optional[str], str, Optional[str]]:
        """
        Queries Google Gemini Studio to generate grounded recommendations and explanations.
        Returns: (results, raw_text, prompt, error_msg)
        """
        # Prepare concise profiles including user star ratings
        user_profile = []
        seed_id_to_title = {}
        for inter, p in liked_rows[:8]:
            profile_entry: Dict[str, Any] = {
                "id": p.id,
                "title": p.title,
                "category": p.category,
                "tags": p.tags or [],
            }
            if getattr(inter, "rating", None):
                profile_entry["user_rating_stars"] = inter.rating
            user_profile.append(profile_entry)
            seed_id_to_title[p.id] = p.title

        disliked_profile = []
        for inter, p in (disliked_rows or [])[:8]:
            disliked_entry: Dict[str, Any] = {
                "id": p.id,
                "title": p.title,
                "category": p.category,
                "tags": p.tags or [],
                "user_rating_stars": getattr(inter, "rating", None),
            }
            disliked_profile.append(disliked_entry)

        candidate_map = {}
        candidate_catalog = []
        for c in candidates[:20]:  # Bound candidate set for optimal latency
            prod, also_liked_by, because_you_liked, candidate_source = _extract_cand_info(c)
            candidate_map[prod.id] = (prod, also_liked_by, because_you_liked, candidate_source)
            because_titles = [
                seed_id_to_title[sid] for sid in because_you_liked if sid in seed_id_to_title
            ]
            candidate_catalog.append(
                {
                    "id": prod.id,
                    "title": prod.title,
                    "category": prod.category,
                    "price": float(prod.price),
                    "tags": prod.tags or [],
                    "also_liked_by": also_liked_by,
                    "because_you_liked": because_titles,
                }
            )

        prompt = f"""You are an expert e-commerce personalization and product recommendation AI.
Analyze the user's liked products and ratings, take into account any disliked items to avoid, then select the top {limit} best matching items from the Candidate Catalog.

User Liked Products:
{json.dumps(user_profile, indent=2)}

Disliked products (AVOID recommending similar items):
{json.dumps(disliked_profile, indent=2)}

Candidate Catalog:
{json.dumps(candidate_catalog, indent=2)}

CRITICAL RULES:
1. ONLY recommend products that exist in the Candidate Catalog. Use their EXACT 'id'.
2. DO NOT hallucinate, invent, or modify IDs or titles.
3. Avoid products very similar to disliked items unless strongly supported by liked items.
4. Prefer candidates with strong also_liked_by evidence when they fit the user's taste.
5. When also_liked_by > 0, the reason should reference it, e.g. 'Shoppers who liked <title> also liked this...'.
6. For each recommendation, provide an engaging, concise 'reason' (1 clear sentence) explaining WHY it complements the user's tastes.
7. Return a JSON object with a single key 'recommendations' containing an array of objects.

JSON Schema:
{{
  "recommendations": [
    {{
      "id": <integer id from Candidate Catalog>,
      "reason": "<1-sentence personalized explanation>"
    }}
  ]
}}
"""

        endpoint_removed = True  # Replaced raw REST endpoint with google-genai SDK

        client = _get_genai_client()
        if client is None and api_key:
            client = genai.Client(api_key=api_key)

        if client is None:
            return None, None, prompt, "Gemini API client could not be initialized (missing API key)"

        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=settings.GEMINI_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.3,
                        response_mime_type="application/json",
                        response_schema=GeminiRecList,
                    ),
                ),
                timeout=settings.GEMINI_TIMEOUT_SECONDS,
            )

            raw_text = response.text
            parsed_data: Optional[GeminiRecList] = getattr(response, "parsed", None)
            if parsed_data is None and raw_text:
                parsed_data = GeminiRecList.model_validate_json(raw_text)

            if parsed_data is None or not parsed_data.recommendations:
                return None, raw_text, prompt, "Empty recommendations list from Gemini model"

            recs_list = parsed_data.recommendations
            results: List[RecommendationItem] = []
            seen_ids = set()

            for item in recs_list:
                p_id = item.id
                reason = item.reason or "Recommended based on your recent product likes"
                if p_id in candidate_map and p_id not in seen_ids and len(results) < limit:
                    seen_ids.add(p_id)
                    prod, also_liked_by, because_you_liked, candidate_source = candidate_map[p_id]
                    results.append(
                        RecommendationItem(
                            id=prod.id,
                            title=prod.title,
                            description=prod.description,
                            category=prod.category,
                            brand=getattr(prod, "brand", None),
                            price=prod.price,
                            image_url=prod.image_url or "",
                            rating=prod.rating,
                            tags=prod.tags or [],
                            specs=getattr(prod, "specs", {}) or {},
                            reason=reason,
                            confidence=None,
                            also_liked_by=also_liked_by,
                            because_you_liked=because_you_liked,
                            candidate_source=candidate_source,
                            ranked_by="gemini",
                        )
                    )

            return results if results else None, raw_text, prompt, None

        except asyncio.TimeoutError:
            err_msg = f"Gemini API request timed out after {settings.GEMINI_TIMEOUT_SECONDS} seconds"
            logger.warning(err_msg)
            return None, None, prompt, err_msg
        except Exception as exc:
            if _is_rate_limited_error(exc):
                set_cooldown(settings.GEMINI_COOLDOWN_SECONDS)
                logger.warning(
                    f"Gemini API rate limit reached (429/RESOURCE_EXHAUSTED). Entering cooldown for {settings.GEMINI_COOLDOWN_SECONDS}s."
                )
            err_msg = str(exc)
            if api_key and api_key in err_msg:
                err_msg = err_msg.replace(api_key, "[REDACTED]")
            if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY in err_msg:
                err_msg = err_msg.replace(settings.GEMINI_API_KEY, "[REDACTED]")
            logger.error(f"Gemini API request error: {err_msg}")
            return None, None, prompt, err_msg
