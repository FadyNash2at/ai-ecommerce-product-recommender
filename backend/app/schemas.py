import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator


# -----------------------------------------------------------------------------
# Product Schemas
# -----------------------------------------------------------------------------
class ProductBase(BaseModel):
    title: str = Field(..., max_length=255)
    description: str
    price: float = Field(..., ge=0)
    category: str = Field(..., max_length=100)
    brand: Optional[str] = None
    image_url: str = Field(..., max_length=500)
    rating: float = Field(default=4.5, ge=0, le=5.0)
    rating_count: int = Field(default=0, ge=0)
    tags: List[str] = Field(default_factory=list)
    specs: Optional[dict] = Field(default_factory=dict)


class ProductCreate(ProductBase):
    pass


class ProductOut(ProductBase):
    id: int
    created_at: Optional[datetime] = None
    is_liked: Optional[bool] = False
    user_rating: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class AlsoLikedProductOut(ProductOut):
    also_liked_by: int = 0


class AlsoLikedResponse(BaseModel):
    product_id: int
    source: str = Field(..., description="'collaborative' or 'category_fallback'")
    items: List[AlsoLikedProductOut]


class PaginatedProductsResponse(BaseModel):
    items: List[ProductOut]
    total: int
    page: int
    page_size: int
    total_pages: int
    categories: List[str]


# -----------------------------------------------------------------------------
# Interaction Schemas
# -----------------------------------------------------------------------------
class LikeRequest(BaseModel):
    session_id: str = Field(..., description="Active client session UUID")
    product_id: int = Field(..., description="ID of the product being interacted with")
    is_liked: bool = Field(default=True, description="Whether the product is liked or unliked")
    rating: Optional[int] = Field(default=None, ge=1, le=5, description="Optional 1-5 rating (deprecated)")

    @field_validator("session_id")
    @classmethod
    def validate_and_normalize_session_id(cls, v: str) -> str:
        try:
            return str(uuid.UUID(v)).lower()
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Invalid session_id: must be a UUID")


InteractionCreate = LikeRequest


class RateRequest(BaseModel):
    session_id: str = Field(..., description="Active client session UUID")
    product_id: int = Field(..., description="ID of the product being interacted with")
    score: Optional[int] = Field(default=None, ge=1, le=5, description="1-5 rating score, or None to clear")

    @field_validator("session_id")
    @classmethod
    def validate_and_normalize_session_id(cls, v: str) -> str:
        try:
            return str(uuid.UUID(v)).lower()
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Invalid session_id: must be a UUID")


class InteractionOut(BaseModel):
    id: int
    session_id: str
    product_id: int
    is_liked: bool
    rating: Optional[int] = None
    created_at: Optional[datetime] = None
    product: Optional[ProductOut] = None

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# Session Schemas
# -----------------------------------------------------------------------------
class SessionInitRequest(BaseModel):
    session_id: Optional[str] = None


class SessionCreateRequest(BaseModel):
    session_id: Optional[str] = Field(default=None, description="Optional existing session UUID to resume")
    display_name: Optional[str] = Field(default=None, max_length=60, description="Optional custom session label")

    @field_validator("session_id")
    @classmethod
    def validate_and_normalize_session_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        try:
            return str(uuid.UUID(v)).lower()
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Invalid session_id: must be a UUID")

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            cleaned = v.strip()
            return cleaned if cleaned else None
        return None


class RecommendationLogItem(BaseModel):
    id: int
    title: str
    reason: str
    also_liked_by: int = 0
    candidate_source: Optional[str] = "content"


class RecommendationLogProduct(BaseModel):
    id: int
    title: str


class RecommendationLogOut(BaseModel):
    id: int
    created_at: Optional[datetime] = None
    source: str
    model: str
    latency_ms: int
    input_products: List[RecommendationLogProduct] = Field(default_factory=list)
    items: List[RecommendationLogItem] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class SessionOut(BaseModel):
    id: str
    is_synthetic: bool = False
    client_id: Optional[str] = None
    display_name: Optional[str] = None
    created_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    liked_products: List[ProductOut] = Field(default_factory=list)
    rated_products: List[ProductOut] = Field(default_factory=list)
    total_interactions: int = 0
    recent_recommendations: List[RecommendationLogOut] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class SessionHistoryResponse(BaseModel):
    items: List[RecommendationLogOut]
    total: int
    page: int
    page_size: int


class ClientSessionItem(BaseModel):
    id: str
    display_name: Optional[str] = None
    created_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    liked_count: int = 0
    rated_count: int = 0
    recommendation_count: int = 0

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# Recommendation Schemas
# -----------------------------------------------------------------------------
class RecommendationItem(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    category: str
    brand: Optional[str] = None
    price: float
    image_url: str
    rating: Optional[float] = 4.5
    tags: List[str] = Field(default_factory=list)
    specs: Optional[dict] = Field(default_factory=dict)
    reason: str = Field(..., description="AI generated explanation badge")
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    also_liked_by: int = 0
    because_you_liked: List[int] = Field(default_factory=list)
    candidate_source: str = "content"
    ranked_by: str = Field(default="gemini", description="'gemini' or 'heuristic'")


class AIMetadata(BaseModel):
    model: str = Field(..., description="Name of the model or engine used")
    source: str = Field(..., description="'gemini', 'fallback_heuristic', or 'fallback_popularity'")
    status: str = Field(default="success", description="Status of the recommendation execution")
    latency_ms: int = Field(..., description="Round-trip processing latency in milliseconds")
    generated_at: str = Field(..., description="ISO timestamp of the generation")
    user_profile: List[dict] = Field(default_factory=list, description="User interactions ingested by AI")
    candidate_count: int = Field(default=0, description="Total candidate products analyzed")
    prompt_used: Optional[str] = Field(None, description="Exact prompt text passed to the LLM")
    raw_response: Optional[str] = Field(None, description="Raw JSON/text string response from the LLM or engine")
    summary: str = Field(default="", description="High-level human explanation of the AI reaction")


class RecommendationRequest(BaseModel):
    product_ids: Optional[List[int]] = Field(
        default=None,
        description="Optional list of product IDs to base recommendations on (1-20 positive integers)",
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Active session UUID",
    )
    limit: int = Field(default=4, ge=1, le=10)
    refresh: bool = Field(default=False, description="Bypass cache and force fresh generation")

    @field_validator("session_id")
    @classmethod
    def validate_and_normalize_session_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        try:
            return str(uuid.UUID(v)).lower()
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Invalid session_id: must be a UUID")

    @model_validator(mode="after")
    def validate_payload(self) -> "RecommendationRequest":
        if self.product_ids is not None:
            if any(pid < 1 for pid in self.product_ids):
                raise ValueError("product_ids must be positive integers (>= 1)")
            # Deduplicate preserving original order
            seen = set()
            deduped = []
            for pid in self.product_ids:
                if pid not in seen:
                    seen.add(pid)
                    deduped.append(pid)
            if len(deduped) > 20:
                raise ValueError("At most 20 product_ids")
            self.product_ids = deduped if deduped else None

        if not self.product_ids and not self.session_id:
            raise ValueError("Provide product_ids and/or session_id")

        return self

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "product_ids": [1, 3, 7],
                "limit": 4,
            }
        }
    )


class RecommendationResponse(BaseModel):
    session_id: Optional[str] = None
    recommendations: List[RecommendationItem]
    based_on_product_ids: List[int]
    source: str = Field(..., description="'gemini', 'fallback_heuristic', or 'fallback_popularity'")
    status: str = "success"
    ai_metadata: Optional[AIMetadata] = Field(None, description="Detailed trace and telemetry of the AI engine reaction")
    cached: bool = Field(default=False, description="Whether this response was served from the in-memory TTL cache")
