import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from google import genai
from google.genai import types

from app.config import settings
from app.models import Product, Interaction
from app.schemas import RecommendationItem, RecommendationResponse, AIMetadata

logger = logging.getLogger("recommender")
logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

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
        session_id: str,
        limit: int,
        db: AsyncSession,
    ) -> RecommendationResponse:
        start_time = time.perf_counter()

        # 1. Fetch user interactions for this session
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

        user_profile_summary = [
            {
                "id": prod.id,
                "title": prod.title,
                "category": prod.category,
                "brand": getattr(prod, "brand", None),
                "user_rating": inter.rating,
                "tags": prod.tags or [],
            }
            for inter, prod in liked_rows[:8]
        ]

        # 2. Fetch candidate products (excluding both positive and negative products)
        cand_stmt = select(Product)
        if exclude_ids:
            cand_stmt = cand_stmt.where(Product.id.not_in(exclude_ids))
        cand_stmt = cand_stmt.order_by(Product.rating_count.desc())

        cand_res = await db.execute(cand_stmt)
        candidates = cand_res.scalars().all()

        # Handle edge case: no candidates left
        if not candidates:
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            return RecommendationResponse(
                session_id=session_id,
                recommendations=[],
                based_on_product_ids=liked_ids,
                source="empty_catalog",
                ai_metadata=AIMetadata(
                    model="Catalog Exhausted",
                    source="empty_catalog",
                    status="no_candidates",
                    latency_ms=latency_ms,
                    generated_at=datetime.now(timezone.utc).isoformat(),
                    user_profile=user_profile_summary,
                    candidate_count=0,
                    summary="All catalog products have already been liked or excluded in this session.",
                ),
            )

        # 3. Cold Start check: User has no positive signals yet
        if not liked_products:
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
            cls._log_ai_event(session_id, "FALLBACK_POPULARITY", metadata.model, latency_ms, [], fallback_items)
            return RecommendationResponse(
                session_id=session_id,
                recommendations=fallback_items,
                based_on_product_ids=[],
                source="fallback_popularity",
                ai_metadata=metadata,
            )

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
                    "Content-Based Similarity Matcher (Heuristic fallback):\n"
                    f"1. Target Categories: {', '.join(liked_categories)}\n"
                    "2. Scoring Formula: Category Match (+3.0 pts) + Tag Overlap (+1.5 pts/tag) + Rating Weight (+0.2 * rating)\n"
                    f"3. Ingested Liked IDs: {liked_ids}"
                ),
                raw_response=json.dumps(
                    {
                        "engine": "heuristic_similarity",
                        "status": "success",
                        "note": "GEMINI_API_KEY is empty. Using deterministic content-based recommender.",
                        "analyzed_categories": liked_categories,
                        "recommendations": [
                            {"id": r.id, "title": r.title, "reason": r.reason}
                            for r in heuristic_items
                        ],
                    },
                    indent=2,
                ),
                summary=f"Heuristic engine analyzed {len(liked_products)} positive item(s). Matched categories ({', '.join(liked_categories)}) and overlapping tags across {len(candidates)} candidates.",
            )
            cls._log_ai_event(session_id, "FALLBACK_HEURISTIC", metadata.model, latency_ms, user_profile_summary, heuristic_items)
            return RecommendationResponse(
                session_id=session_id,
                recommendations=heuristic_items,
                based_on_product_ids=liked_ids,
                source="fallback_heuristic",
                ai_metadata=metadata,
            )

        # 5. Call Google Gemini API
        ai_recommendations, raw_text, prompt_used, error_msg = await cls._call_gemini_api(
            api_key=api_key,
            model_name=settings.GEMINI_MODEL,
            liked_rows=liked_rows,
            candidates=candidates,
            limit=limit,
            disliked_rows=disliked_rows,
        )

        latency_ms = int((time.perf_counter() - start_time) * 1000)

        if ai_recommendations:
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
                summary=f"Gemini analyzed {len(liked_products)} liked product(s) against catalog candidates and generated tailored personalized reasoning.",
            )
            cls._log_ai_event(session_id, "GEMINI", metadata.model, latency_ms, user_profile_summary, ai_recommendations)
            return RecommendationResponse(
                session_id=session_id,
                recommendations=ai_recommendations,
                based_on_product_ids=liked_ids,
                source="gemini",
                ai_metadata=metadata,
            )

        # 6. Fallback if AI call failed
        heuristic_items = cls._build_heuristic_recommendations(
            liked_products, candidates, limit, disliked_products=disliked_products
        )
        metadata = AIMetadata(
            model="Content-Based Heuristic (Gemini Fallback)",
            source="fallback_heuristic",
            status="fallback_due_to_api_error",
            latency_ms=latency_ms,
            generated_at=datetime.now(timezone.utc).isoformat(),
            user_profile=user_profile_summary,
            candidate_count=len(candidates),
            prompt_used=prompt_used,
            raw_response=raw_text or json.dumps({"error": error_msg or "Unknown API error"}, indent=2),
            summary=f"Gemini API returned an error ({error_msg}). Engaged fallback heuristic engine to guarantee seamless recommendations.",
        )
        cls._log_ai_event(session_id, "FALLBACK_HEURISTIC_AFTER_ERROR", metadata.model, latency_ms, user_profile_summary, heuristic_items)
        return RecommendationResponse(
            session_id=session_id,
            recommendations=heuristic_items,
            based_on_product_ids=liked_ids,
            source="fallback_heuristic",
            ai_metadata=metadata,
        )

    @classmethod
    def _log_ai_event(
        cls,
        session_id: str,
        engine: str,
        model: str,
        latency_ms: int,
        user_profile: List[dict],
        recommendations: List[RecommendationItem],
    ):
        """Prints formatted, high-visibility log traces for the developer in terminal."""
        lines = [
            "",
            "╭──────────────────────────────────────────────────────────────────────────╮",
            f"│ 🤖 [AI RECOMMENDER TRACE] Session: {session_id[:12]}...                  │",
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
        cls, candidates: List[Product], limit: int
    ) -> List[RecommendationItem]:
        """Cold-start strategy: return highest rated trending products."""
        top_candidates = sorted(
            candidates, key=lambda p: (p.rating or 0, p.rating_count or 0), reverse=True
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
                    confidence=0.85,
                )
            )
        return recs

    @classmethod
    def _build_heuristic_recommendations(
        cls,
        liked_products: List[Product],
        candidates: List[Product],
        limit: int,
        disliked_products: Optional[List[Product]] = None,
    ) -> List[RecommendationItem]:
        """
        Content-based heuristic recommender: matches categories & tags of liked items,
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

        scored_candidates = []
        for c in candidates:
            score = 0.0
            reasons = []

            # Category match
            if c.category in liked_categories:
                score += 3.0
                reasons.append(f"matches your interest in {c.category}")

            # Tag overlap
            c_tags = set(t.lower() for t in (c.tags or []))
            overlap = liked_tags.intersection(c_tags)
            if overlap:
                score += len(overlap) * 1.5
                reasons.append(f"shares tags: {', '.join(list(overlap)[:2])}")

            # Rating boost
            score += (c.rating or 4.0) * 0.2

            # Disliked penalties (-2.0 for shared category, -1.0 per shared tag)
            if c.category in disliked_categories:
                score -= 2.0
            disliked_overlap = disliked_tags.intersection(c_tags)
            if disliked_overlap:
                score -= len(disliked_overlap) * 1.0

            reason_str = (
                f"Recommended because it {', and '.join(reasons)}"
                if reasons
                else f"Trending pick in {c.category} that pairs well with your selections"
            )

            scored_candidates.append((score, c, reason_str))

        scored_candidates.sort(key=lambda x: x[0], reverse=True)
        top_picks = scored_candidates[:limit]

        recs = []
        for score, p, reason in top_picks:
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
                    confidence=min(0.92, max(0.50, 0.70 + (score * 0.03))),
                )
            )
        return recs

    @classmethod
    async def _call_gemini_api(
        cls,
        api_key: str,
        model_name: str,
        liked_rows: List[Any],
        candidates: List[Product],
        limit: int,
        disliked_rows: Optional[List[Any]] = None,
    ) -> Tuple[Optional[List[RecommendationItem]], Optional[str], str, Optional[str]]:
        """
        Queries Google Gemini Studio to generate grounded recommendations and explanations.
        Returns: (results, raw_text, prompt, error_msg)
        """
        # Prepare concise profiles including user star ratings
        user_profile = []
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

        candidate_catalog = [
            {
                "id": c.id,
                "title": c.title,
                "category": c.category,
                "price": float(c.price),
                "tags": c.tags or [],
            }
            for c in candidates[:20]  # Bound candidate set for optimal latency
        ]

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
4. For each recommendation, provide an engaging, concise 'reason' (1 clear sentence) explaining WHY it complements the user's tastes (e.g. "Pairs perfectly with your noise-cancelling headphones for an immersive audio experience.").
5. Return a JSON object with a single key 'recommendations' containing an array of objects.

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
                timeout=10,
            )

            raw_text = response.text
            parsed_data: Optional[GeminiRecList] = getattr(response, "parsed", None)
            if parsed_data is None and raw_text:
                parsed_data = GeminiRecList.model_validate_json(raw_text)

            if parsed_data is None or not parsed_data.recommendations:
                return None, raw_text, prompt, "Empty recommendations list from Gemini model"

            recs_list = parsed_data.recommendations
            candidate_map = {c.id: c for c in candidates}
            results: List[RecommendationItem] = []
            seen_ids = set()

            for item in recs_list:
                p_id = item.id
                reason = item.reason or "Recommended based on your recent product likes"
                if p_id in candidate_map and p_id not in seen_ids and len(results) < limit:
                    seen_ids.add(p_id)
                    prod = candidate_map[p_id]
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
                            confidence=0.96,
                        )
                    )

            return results if results else None, raw_text, prompt, None

        except asyncio.TimeoutError:
            err_msg = "Gemini API request timed out after 10 seconds"
            logger.warning(err_msg)
            return None, None, prompt, err_msg
        except Exception as exc:
            err_msg = str(exc)
            if api_key and api_key in err_msg:
                err_msg = err_msg.replace(api_key, "[REDACTED]")
            if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY in err_msg:
                err_msg = err_msg.replace(settings.GEMINI_API_KEY, "[REDACTED]")
            logger.error(f"Gemini API request error: {err_msg}")
            return None, None, prompt, err_msg
