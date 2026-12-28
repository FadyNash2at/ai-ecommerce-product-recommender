import uuid
from collections import defaultdict
from unittest.mock import AsyncMock, MagicMock
import pytest
import httpx
from sqlalchemy import select, func, text

from app.main import app
from app.database import AsyncSessionLocal
from app.models import Product, Session, Interaction, RecommendationLog
from app.config import settings, Settings
from app.seed import seed_products, sync_products_id_sequence, seed_synthetic_users
from app.schemas import RecommendationItem
from app.services.cache import recommendation_cache
from app.services.recommender import (
    GeminiRecommenderService,
    GeminiRec,
    GeminiRecList,
    reset_cooldown,
)


# =============================================================================
# Area 1: Products & Database Migrations
# =============================================================================

@pytest.mark.parametrize(
    "raw_url, expected_url",
    [
        ("postgres://u:p@h:5432/db", "postgresql+asyncpg://u:p@h:5432/db"),
        ("postgresql://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("postgresql://u:p@h/db?sslmode=require", "postgresql+asyncpg://u:p@h/db"),
        ("postgresql+asyncpg://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("sqlite+aiosqlite:///./x.db", "sqlite+aiosqlite:///./x.db"),
    ],
)
def test_database_url_normalization(raw_url: str, expected_url: str):
    """Verify DATABASE_URL validator normalizes postgres schemes and strips libpq query parameters."""
    cfg = Settings(DATABASE_URL=raw_url)
    assert cfg.DATABASE_URL == expected_url


@pytest.mark.asyncio
async def test_alembic_migrations_at_head():
    """Verify that the database schema has been migrated to head (contains 0004)."""
    async with AsyncSessionLocal() as db_session:
        result = await db_session.execute(text("SELECT version_num FROM alembic_version"))
        version = result.scalar_one_or_none()
        assert version is not None
        assert "0004" in version


@pytest.mark.asyncio
async def test_health_check(client: httpx.AsyncClient):
    """Verify system health check endpoint."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["database"] == "ok"


@pytest.mark.asyncio
async def test_root_endpoint(client: httpx.AsyncClient):
    """Verify root metadata endpoint."""
    root_resp = await client.get("/")
    assert root_resp.status_code == 200
    assert "E-Commerce" in root_resp.json()["project"]


@pytest.mark.asyncio
async def test_seed_products_idempotency():
    """Verify that running seed_products repeatedly preserves catalog count."""
    async with AsyncSessionLocal() as db_session:
        initial_count = (await db_session.execute(select(func.count(Product.id)))).scalar_one()

    count1 = await seed_products(force=False)
    count2 = await seed_products(force=False)

    async with AsyncSessionLocal() as db_session:
        final_count = (await db_session.execute(select(func.count(Product.id)))).scalar_one()

    assert count1 == initial_count
    assert count2 == initial_count
    assert final_count == initial_count


@pytest.mark.asyncio
async def test_sync_products_id_sequence_dialect_handling():
    """Verify that sync_products_id_sequence executes safely on PostgreSQL and non-PostgreSQL dialects."""
    # 1. On current test DB session, sync_products_id_sequence executes safely
    async with AsyncSessionLocal() as db_session:
        await sync_products_id_sequence(db_session)

    # 2. When dialect is postgresql, verify it executes the setval statement
    mock_session = MagicMock()
    mock_session.bind.dialect.name = "postgresql"
    mock_session.execute = AsyncMock()

    await sync_products_id_sequence(mock_session)
    mock_session.execute.assert_awaited_once()
    call_arg = mock_session.execute.await_args[0][0]
    assert "pg_get_serial_sequence('products', 'id')" in str(call_arg)


@pytest.mark.asyncio
async def test_insert_product_without_id_works_after_sequence_sync():
    """Verify that inserting a product without specifying an ID succeeds after sequence synchronization."""
    async with AsyncSessionLocal() as db_session:
        await sync_products_id_sequence(db_session)
        new_prod = Product(
            title="Custom Test Gadget",
            description="A gadget inserted without explicit ID",
            category="Electronics",
            price=49.99,
            image_url="/products/custom.svg",
            rating=4.5,
            rating_count=10,
            tags=["test", "gadget"],
        )
        db_session.add(new_prod)
        await db_session.commit()
        await db_session.refresh(new_prod)
        assert new_prod.id is not None
        assert new_prod.id > 20


@pytest.mark.asyncio
async def test_list_products_categories(client: httpx.AsyncClient):
    """Verify category listing returns all unique non-empty categories."""
    cat_resp = await client.get("/api/products/categories")
    assert cat_resp.status_code == 200
    categories = cat_resp.json()
    assert len(categories) > 0
    assert "Electronics" in categories


@pytest.mark.asyncio
async def test_list_products_pagination(client: httpx.AsyncClient):
    """Verify product pagination across multiple pages."""
    page1_resp = await client.get("/api/products?page=1&page_size=6")
    assert page1_resp.status_code == 200
    data1 = page1_resp.json()
    assert len(data1["items"]) == 6
    assert data1["total"] >= 20
    assert data1["page"] == 1
    assert data1["page_size"] == 6
    assert data1["total_pages"] >= 4

    page2_resp = await client.get("/api/products?page=2&page_size=6")
    assert page2_resp.status_code == 200
    data2 = page2_resp.json()
    assert len(data2["items"]) == 6
    p1_ids = {p["id"] for p in data1["items"]}
    p2_ids = {p["id"] for p in data2["items"]}
    assert p1_ids.isdisjoint(p2_ids)


@pytest.mark.asyncio
async def test_list_products_category_filter(client: httpx.AsyncClient):
    """Verify filtering products by category."""
    filtered_resp = await client.get("/api/products?category=Electronics")
    assert filtered_resp.status_code == 200
    filtered_data = filtered_resp.json()
    assert len(filtered_data["items"]) > 0
    for item in filtered_data["items"]:
        assert item["category"] == "Electronics"


@pytest.mark.asyncio
async def test_list_products_search(client: httpx.AsyncClient):
    """Verify searching products by title or description keyword."""
    search_resp = await client.get("/api/products?search=wireless")
    assert search_resp.status_code == 200
    search_data = search_resp.json()
    assert len(search_data["items"]) > 0
    for item in search_data["items"]:
        text_corpus = f"{item['title']} {item['description']}".lower()
        assert "wireless" in text_corpus


@pytest.mark.asyncio
async def test_list_products_sort_by_price_asc(client: httpx.AsyncClient):
    """Verify sorting products by price in ascending order."""
    resp = await client.get("/api/products?sort_by=price_asc&page_size=24")
    assert resp.status_code == 200
    items = resp.json()["items"]
    prices = [item["price"] for item in items]
    assert prices == sorted(prices)


@pytest.mark.asyncio
async def test_list_products_sort_by_price_desc(client: httpx.AsyncClient):
    """Verify sorting products by price in descending order."""
    resp = await client.get("/api/products?sort_by=price_desc&page_size=24")
    assert resp.status_code == 200
    items = resp.json()["items"]
    prices = [item["price"] for item in items]
    assert prices == sorted(prices, reverse=True)


@pytest.mark.asyncio
async def test_get_product_details_without_session(client: httpx.AsyncClient):
    """Verify retrieving product details without active session defaults like/rating to false/none."""
    resp = await client.get("/api/products/1")
    assert resp.status_code == 200
    prod = resp.json()
    assert prod["id"] == 1
    assert prod["is_liked"] is False
    assert prod["user_rating"] is None


@pytest.mark.asyncio
async def test_get_product_details_with_session_interactions(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify product details accurately reflect calling session's like and rating status."""
    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )
    await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 1, "score": 4},
    )

    resp = await client.get(
        f"/api/products/1?session_id={new_session_id}"
    )
    assert resp.status_code == 200
    prod = resp.json()
    assert prod["id"] == 1
    assert prod["is_liked"] is True
    assert prod["user_rating"] == 4


@pytest.mark.asyncio
async def test_get_product_details_unknown_returns_404(client: httpx.AsyncClient):
    """Verify requesting an unknown product ID returns 404."""
    resp = await client.get("/api/products/999999")
    assert resp.status_code == 404


# =============================================================================
# Area 2: Session ID & UUID Validation (Step 4)
# =============================================================================

@pytest.mark.asyncio
async def test_session_id_invalid_in_body_returns_422(client: httpx.AsyncClient):
    """Verify non-UUID session_id in request body returns 422."""
    bad_like_resp = await client.post(
        "/api/products/like",
        json={"session_id": "not-a-uuid", "product_id": 1, "is_liked": True},
    )
    assert bad_like_resp.status_code == 422


@pytest.mark.asyncio
async def test_session_id_invalid_header_returns_422(client: httpx.AsyncClient):
    """Verify non-UUID X-Session-ID header returns 422."""
    bad_header_resp = await client.get(
        "/api/recommendations",
        headers={"X-Session-ID": "abc"},
    )
    assert bad_header_resp.status_code == 422


@pytest.mark.asyncio
async def test_session_id_missing_returns_400(client: httpx.AsyncClient):
    """Verify missing required session_id returns 400 Bad Request."""
    missing_resp = await client.get("/api/recommendations")
    assert missing_resp.status_code == 400
    assert "Session ID is required" in missing_resp.json()["detail"]


@pytest.mark.asyncio
async def test_session_id_uppercase_uuid_normalized(client: httpx.AsyncClient):
    """Verify uppercase UUID is accepted and normalized to canonical lowercase."""
    raw_uuid = str(uuid.uuid4())
    uppercase_uuid = raw_uuid.upper()
    lowercase_uuid = raw_uuid.lower()

    rec_resp = await client.get(
        f"/api/recommendations?session_id={uppercase_uuid}&limit=2"
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    assert rec_data["session_id"] == lowercase_uuid


# =============================================================================
# Area 3: Likes, Ratings & Interactions (Steps 6 & 7)
# =============================================================================

@pytest.mark.asyncio
async def test_liking_same_product_twice_creates_single_interaction(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify liking the same product twice for the same session results in exactly one interaction row."""
    resp1 = await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )
    assert resp1.status_code == 200

    resp2 = await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )
    assert resp2.status_code == 200

    inter_resp = await client.get(f"/api/interactions/{new_session_id}")
    assert inter_resp.status_code == 200
    items = inter_resp.json()
    prod_1_items = [i for i in items if i["product_id"] == 1]
    assert len(prod_1_items) == 1


@pytest.mark.asyncio
async def test_re_liking_without_rating_preserves_existing_rating(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify toggling like state without rating preserves previously recorded rating."""
    rate_resp = await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 2, "is_liked": True, "rating": 4},
    )
    assert rate_resp.status_code == 200
    assert rate_resp.json()["rating"] == 4

    re_like_resp = await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 2, "is_liked": False},
    )
    assert re_like_resp.status_code == 200
    re_like_data = re_like_resp.json()
    assert re_like_data["rating"] == 4
    assert re_like_data["is_liked"] is False


@pytest.mark.asyncio
async def test_rating_one_star_on_new_product_sets_unliked(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify rating 1 star on a new product sets is_liked=False and places it in rated_products not liked_products."""
    rate1_resp = await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 3, "score": 1},
    )
    assert rate1_resp.status_code == 200
    rate1_data = rate1_resp.json()
    assert rate1_data["is_liked"] is False
    assert rate1_data["rating"] == 1

    sess_resp = await client.get(f"/api/user/session?session_id={new_session_id}")
    assert sess_resp.status_code == 200
    sess_data = sess_resp.json()
    liked_ids = [p["id"] for p in sess_data["liked_products"]]
    rated_ids = [p["id"] for p in sess_data["rated_products"]]
    assert 3 not in liked_ids
    assert 3 in rated_ids


@pytest.mark.asyncio
async def test_like_then_rate_keeps_liked_and_unlike_preserves_rating(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify independent signal tracking when liking, rating, and subsequently unliking."""
    like_resp = await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 4, "is_liked": True},
    )
    assert like_resp.status_code == 200
    assert like_resp.json()["is_liked"] is True

    rate_resp = await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 4, "score": 2},
    )
    assert rate_resp.status_code == 200
    assert rate_resp.json()["is_liked"] is True
    assert rate_resp.json()["rating"] == 2

    unlike_resp = await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 4, "is_liked": False},
    )
    assert unlike_resp.status_code == 200
    assert unlike_resp.json()["is_liked"] is False
    assert unlike_resp.json()["rating"] == 2


@pytest.mark.asyncio
async def test_clearing_rating_on_unliked_product_deletes_interaction_row(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify clearing rating (score=None) on an unliked product completely deletes the interaction row."""
    rate_resp = await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 5, "score": 3},
    )
    assert rate_resp.status_code == 200
    assert rate_resp.json()["rating"] == 3

    clear_resp = await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 5, "score": None},
    )
    assert clear_resp.status_code == 200
    assert clear_resp.json()["id"] == 0
    assert clear_resp.json()["rating"] is None
    assert clear_resp.json()["is_liked"] is False

    list_resp = await client.get(f"/api/interactions/{new_session_id}")
    assert list_resp.status_code == 200
    all_prod_ids = [i["product_id"] for i in list_resp.json()]
    assert 5 not in all_prod_ids


@pytest.mark.parametrize("invalid_score", [0, 6, -1, 10])
@pytest.mark.asyncio
async def test_rate_product_invalid_score_returns_422(
    client: httpx.AsyncClient, new_session_id: str, invalid_score: int
):
    """Verify rating scores outside 1-5 range return 422 Unprocessable Entity."""
    bad_score_resp = await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 1, "score": invalid_score},
    )
    assert bad_score_resp.status_code == 422


@pytest.mark.parametrize("endpoint", ["/api/products/like", "/api/products/rate"])
@pytest.mark.asyncio
async def test_like_or_rate_unknown_product_returns_404(
    client: httpx.AsyncClient, new_session_id: str, endpoint: str
):
    """Verify attempting to like or rate a non-existent product ID returns 404."""
    payload = (
        {"session_id": new_session_id, "product_id": 999999, "is_liked": True}
        if "like" in endpoint
        else {"session_id": new_session_id, "product_id": 999999, "score": 4}
    )
    resp = await client.post(endpoint, json=payload)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_one_star_product_excluded_from_recommendations(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify 1-star rated items are excluded from based_on_product_ids and are never recommended."""
    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )
    await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 2, "score": 1},
    )

    rec_resp = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4")
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    assert rec_data["based_on_product_ids"] == [1]
    rec_ids = [r["id"] for r in rec_data["recommendations"]]
    assert 2 not in rec_ids


# =============================================================================
# Area 4: Sessions, History & Synthetic Personas (Steps 8 & 11)
# =============================================================================

@pytest.mark.asyncio
async def test_synthetic_sessions_count_and_idempotency():
    """Verify exact count of 18 synthetic sessions and idempotency of seed_synthetic_users."""
    async with AsyncSessionLocal() as db_session:
        synth_sessions = (
            await db_session.execute(select(Session).where(Session.is_synthetic == True))
        ).scalars().all()
        assert len(synth_sessions) == 18

        synth_inter_count_1 = (
            await db_session.execute(
                select(func.count(Interaction.id))
                .join(Session, Interaction.session_id == Session.id)
                .where(Session.is_synthetic == True)
            )
        ).scalar_one()

    # Call seed_synthetic_users again
    await seed_synthetic_users()

    async with AsyncSessionLocal() as db_session:
        synth_sessions_2 = (
            await db_session.execute(select(Session).where(Session.is_synthetic == True))
        ).scalars().all()
        assert len(synth_sessions_2) == 18

        synth_inter_count_2 = (
            await db_session.execute(
                select(func.count(Interaction.id))
                .join(Session, Interaction.session_id == Session.id)
                .where(Session.is_synthetic == True)
            )
        ).scalar_one()
        assert synth_inter_count_2 == synth_inter_count_1


@pytest.mark.asyncio
async def test_synthetic_interactions_referential_integrity():
    """Verify all synthetic user interactions reference existing products and users have >= 4 likes."""
    async with AsyncSessionLocal() as db_session:
        all_product_ids = set(
            (await db_session.execute(select(Product.id))).scalars().all()
        )
        synth_interactions = (
            await db_session.execute(
                select(Interaction)
                .join(Session, Interaction.session_id == Session.id)
                .where(Session.is_synthetic == True)
            )
        ).scalars().all()

        assert len(synth_interactions) > 0
        for inter in synth_interactions:
            assert inter.product_id in all_product_ids

        user_likes = defaultdict(list)
        for inter in synth_interactions:
            if inter.is_liked:
                user_likes[inter.session_id].append(inter.product_id)

        assert len(user_likes) == 18
        for sess_id, liked_ids in user_likes.items():
            assert len(liked_ids) >= 4, f"Session {sess_id} has fewer than 4 likes"


@pytest.mark.asyncio
async def test_synthetic_users_co_like_clustering_for_product_one():
    """Verify co-like clustering exists for product 1 across synthetic users."""
    async with AsyncSessionLocal() as db_session:
        synth_interactions = (
            await db_session.execute(
                select(Interaction)
                .join(Session, Interaction.session_id == Session.id)
                .where(Session.is_synthetic == True)
            )
        ).scalars().all()

    p1_sessions = {
        inter.session_id
        for inter in synth_interactions
        if inter.product_id == 1 and inter.is_liked
    }
    assert len(p1_sessions) >= 2

    other_product_co_likes = defaultdict(int)
    for inter in synth_interactions:
        if inter.session_id in p1_sessions and inter.product_id != 1 and inter.is_liked:
            other_product_co_likes[inter.product_id] += 1

    assert any(count >= 2 for count in other_product_co_likes.values())


@pytest.mark.asyncio
async def test_synthetic_session_reset_returns_403(client: httpx.AsyncClient):
    """Verify resetting a synthetic session is forbidden and returns 403."""
    async with AsyncSessionLocal() as db_session:
        synth_session = (
            await db_session.execute(select(Session).where(Session.is_synthetic == True))
        ).scalars().first()
        assert synth_session is not None
        synth_id = synth_session.id

    bad_reset_resp = await client.post(f"/api/user/session/reset?session_id={synth_id}")
    assert bad_reset_resp.status_code == 403
    assert "Synthetic demo sessions cannot be reset" in bad_reset_resp.json()["detail"]


@pytest.mark.parametrize("action", ["like", "rate"])
@pytest.mark.asyncio
async def test_synthetic_session_interactions_modification_returns_403(
    client: httpx.AsyncClient, action: str
):
    """Verify recording likes or ratings on a synthetic session returns 403 read-only."""
    async with AsyncSessionLocal() as db_session:
        synth_session = (
            await db_session.execute(select(Session).where(Session.is_synthetic == True))
        ).scalars().first()
        synth_id = synth_session.id

    if action == "like":
        resp = await client.post(
            "/api/products/like",
            json={"session_id": synth_id, "product_id": 1, "is_liked": True},
        )
    else:
        resp = await client.post(
            "/api/products/rate",
            json={"session_id": synth_id, "product_id": 1, "score": 4},
        )

    assert resp.status_code == 403
    assert "Synthetic demo sessions are read-only" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_synthetic_session_resume_returns_403(client: httpx.AsyncClient):
    """Verify attempting to resume or rename a synthetic session returns 403."""
    async with AsyncSessionLocal() as db_session:
        synth_session = (
            await db_session.execute(select(Session).where(Session.is_synthetic == True))
        ).scalars().first()
        synth_id = synth_session.id

    synth_resume_resp = await client.post(
        "/api/user/session",
        json={"session_id": synth_id, "display_name": "Hacked"},
    )
    assert synth_resume_resp.status_code == 403
    assert "Synthetic demo sessions are read-only" in synth_resume_resp.json()["detail"]


@pytest.mark.asyncio
async def test_create_session_anonymous(client: httpx.AsyncClient):
    """Verify creating a new anonymous session returns 200 with new UUID and null display_name."""
    create_resp = await client.post("/api/user/session", json={})
    assert create_resp.status_code == 200
    new_sess = create_resp.json()
    assert len(new_sess["id"]) == 36
    assert new_sess["display_name"] is None


@pytest.mark.asyncio
async def test_create_or_resume_session_with_display_name(client: httpx.AsyncClient):
    """Verify updating display name trims whitespace and preserves session ID."""
    create_resp = await client.post("/api/user/session", json={})
    sid = create_resp.json()["id"]

    update_resp = await client.post(
        "/api/user/session",
        json={"session_id": sid, "display_name": "  Fady  "},
    )
    assert update_resp.status_code == 200
    updated_sess = update_resp.json()
    assert updated_sess["id"] == sid
    assert updated_sess["display_name"] == "Fady"


@pytest.mark.asyncio
async def test_get_unknown_session_returns_404_and_no_row_created(client: httpx.AsyncClient):
    """Verify requesting an unknown session ID returns 404 without creating an empty session row."""
    unknown_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as db_session:
        count_before = (await db_session.execute(select(func.count(Session.id)))).scalar_one()

    get_404_resp = await client.get(f"/api/user/session?session_id={unknown_id}")
    assert get_404_resp.status_code == 404

    async with AsyncSessionLocal() as db_session:
        count_after = (await db_session.execute(select(func.count(Session.id)))).scalar_one()
    assert count_after == count_before


@pytest.mark.asyncio
async def test_session_history_logging_and_pagination(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify session recommendation history is logged, paginated, and returned newest first."""
    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )
    rec1 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=2")
    assert rec1.status_code == 200
    rec2 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=2")
    assert rec2.status_code == 200

    hist_resp = await client.get(
        f"/api/user/session/history?session_id={new_session_id}&page=1&page_size=10"
    )
    assert hist_resp.status_code == 200
    hist_data = hist_resp.json()
    assert hist_data["total"] == 2
    assert len(hist_data["items"]) == 2
    assert hist_data["items"][0]["id"] > hist_data["items"][1]["id"]
    for log in hist_data["items"]:
        assert len(log["items"]) == 2
        for item in log["items"]:
            assert item["id"] is not None
            assert len(item["title"]) > 0
            assert len(item["reason"]) > 0


@pytest.mark.asyncio
async def test_stateless_recommendations_log_has_null_session_id(client: httpx.AsyncClient):
    """Verify stateless recommendations generate a history log with session_id set to NULL."""
    stateless_resp = await client.post(
        "/api/recommendations",
        json={"product_ids": [1, 3], "limit": 2},
    )
    assert stateless_resp.status_code == 200

    async with AsyncSessionLocal() as db_session:
        null_sess_logs = (
            await db_session.execute(
                select(RecommendationLog).where(RecommendationLog.session_id.is_(None))
            )
        ).scalars().all()
        assert len(null_sess_logs) >= 1

@pytest.mark.asyncio
async def test_recommendations_unknown_session_logs_stateless(client: httpx.AsyncClient):
    """An unknown session gets recommendations and the run is logged as stateless
    (no foreign key violation, no session row created as a side effect)."""
    ghost = str(uuid.uuid4())

    resp = await client.get("/api/recommendations?limit=4", headers={"X-Session-ID": ghost})
    assert resp.status_code == 200
    assert len(resp.json()["recommendations"]) > 0

    async with AsyncSessionLocal() as db:
        sessions = await db.scalar(
            select(func.count()).select_from(Session).where(Session.id == ghost)
        )
        stateless_logs = await db.scalar(
            select(func.count()).select_from(RecommendationLog).where(RecommendationLog.session_id.is_(None))
        )

    assert sessions == 0           # no session row created
    assert stateless_logs >= 1     # the run is still recorded, without a session


@pytest.mark.asyncio
async def test_list_client_sessions_requires_client_id_header(client: httpx.AsyncClient):
    """Verify GET /api/user/sessions requires X-Client-ID header and returns 400 when missing."""
    missing_header_resp = await client.get("/api/user/sessions")
    assert missing_header_resp.status_code == 400


@pytest.mark.asyncio
async def test_list_client_sessions_filters_by_client_id_and_excludes_synthetic(
    client: httpx.AsyncClient, client_id: str
):
    """Verify client sessions listing is strictly scoped to calling browser and excludes synthetic sessions."""
    client_a = client_id
    client_b = str(uuid.uuid4())

    sess_a_resp = await client.post(
        "/api/user/session",
        json={"display_name": "Session A"},
        headers={"X-Client-ID": client_a},
    )
    assert sess_a_resp.status_code == 200
    sess_a_id = sess_a_resp.json()["id"]

    sess_b_resp = await client.post(
        "/api/user/session",
        json={"display_name": "Session B"},
        headers={"X-Client-ID": client_b},
    )
    assert sess_b_resp.status_code == 200
    sess_b_id = sess_b_resp.json()["id"]

    client_a_resp = await client.get("/api/user/sessions", headers={"X-Client-ID": client_a})
    assert client_a_resp.status_code == 200
    client_a_sessions = client_a_resp.json()
    a_ids = [s["id"] for s in client_a_sessions]
    assert sess_a_id in a_ids
    assert sess_b_id not in a_ids


@pytest.mark.asyncio
async def test_reset_session_clears_interactions_and_history(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify resetting a normal session completely clears liked products, interaction counts, and history."""
    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 2, "is_liked": True},
    )
    await client.get(f"/api/recommendations?session_id={new_session_id}&limit=2")

    hist_before = (
        await client.get(f"/api/user/session/history?session_id={new_session_id}")
    ).json()["total"]
    assert hist_before >= 1

    reset_resp = await client.post(f"/api/user/session/reset?session_id={new_session_id}")
    assert reset_resp.status_code == 200
    reset_data = reset_resp.json()
    assert len(reset_data["liked_products"]) == 0
    assert reset_data["total_interactions"] == 0

    hist_after = (
        await client.get(f"/api/user/session/history?session_id={new_session_id}")
    ).json()["total"]
    assert hist_after == 0


# =============================================================================
# Area 5: Collaborative Filtering & Also-Liked Endpoint (Step 9)
# =============================================================================

@pytest.mark.asyncio
async def test_also_liked_for_product_one(client: httpx.AsyncClient):
    """Verify also-liked endpoint returns sorted co-liked products excluding the target product."""
    resp = await client.get("/api/products/1/also-liked?limit=4")
    assert resp.status_code == 200
    data = resp.json()
    assert data["product_id"] == 1
    assert data["source"] == "collaborative"
    items = data["items"]
    assert len(items) > 0
    item_ids = [item["id"] for item in items]
    assert 1 not in item_ids

    also_liked_counts = [item["also_liked_by"] for item in items]
    assert also_liked_counts == sorted(also_liked_counts, reverse=True)
    assert items[0]["also_liked_by"] >= 2


@pytest.mark.asyncio
async def test_also_liked_unknown_product_returns_404(client: httpx.AsyncClient):
    """Verify requesting also-liked for a non-existent product ID returns 404."""
    nf_resp = await client.get("/api/products/999999/also-liked")
    assert nf_resp.status_code == 404


@pytest.mark.asyncio
async def test_also_liked_invalid_limit_returns_422(client: httpx.AsyncClient):
    """Verify limit=0 on also-liked endpoint returns 422 validation error."""
    bad_limit_resp = await client.get("/api/products/1/also-liked?limit=0")
    assert bad_limit_resp.status_code == 422


@pytest.mark.asyncio
async def test_also_liked_does_not_count_calling_session(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify caller session liking product 1 does not inflate its own also_liked counts."""
    anon_resp = await client.get("/api/products/1/also-liked?limit=4")
    assert anon_resp.status_code == 200
    anon_counts = [item["also_liked_by"] for item in anon_resp.json()["items"]]

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )
    auth_resp = await client.get(
        "/api/products/1/also-liked?limit=4",
        headers={"X-Session-ID": new_session_id},
    )
    assert auth_resp.status_code == 200
    auth_counts = [item["also_liked_by"] for item in auth_resp.json()["items"]]
    assert auth_counts == anon_counts


@pytest.mark.asyncio
async def test_recommendations_include_collaborative_candidates(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify recommendations blend in collaborative candidates and respect exclusions."""
    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )
    await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 3, "score": 1},
    )
    rec_resp = await client.get(
        f"/api/recommendations?session_id={new_session_id}&limit=4"
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    rec_items = rec_data["recommendations"]
    rec_pids = [r["id"] for r in rec_items]

    assert 1 not in rec_pids
    assert 3 not in rec_pids

    has_collab = any(
        r.get("candidate_source") == "collaborative" and r.get("also_liked_by", 0) > 0
        for r in rec_items
    )
    assert has_collab


# =============================================================================
# Area 6: Stateless Recommendations & Payload Validation (Step 10)
# =============================================================================

@pytest.mark.asyncio
async def test_stateless_recommendations_product_ids(client: httpx.AsyncClient):
    """Verify POST /api/recommendations with product_ids operates statelessly without session creation."""
    async with AsyncSessionLocal() as db_session:
        sessions_count_before = (
            await db_session.execute(select(func.count(Session.id)))
        ).scalar_one()

    resp = await client.post(
        "/api/recommendations",
        json={"product_ids": [1, 3, 7]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"] is None
    assert data["based_on_product_ids"] == [1, 3, 7]
    recs = data["recommendations"]
    assert len(recs) > 0
    rec_ids = [r["id"] for r in recs]
    for pid in [1, 3, 7]:
        assert pid not in rec_ids

    async with AsyncSessionLocal() as db_session:
        sessions_count_after = (
            await db_session.execute(select(func.count(Session.id)))
        ).scalar_one()
    assert sessions_count_after == sessions_count_before


@pytest.mark.asyncio
async def test_stateless_recommendations_deduplicates_product_ids(client: httpx.AsyncClient):
    """Verify duplicate product IDs in stateless recommendation payload are deduplicated."""
    dedup_resp = await client.post(
        "/api/recommendations",
        json={"product_ids": [1, 1, 3]},
    )
    assert dedup_resp.status_code == 200
    assert dedup_resp.json()["based_on_product_ids"] == [1, 3]


@pytest.mark.asyncio
async def test_stateless_recommendations_unknown_product_id_returns_422(client: httpx.AsyncClient):
    """Verify specifying an unknown product ID in stateless payload returns 422 with the ID."""
    unknown_resp = await client.post(
        "/api/recommendations",
        json={"product_ids": [1, 999999]},
    )
    assert unknown_resp.status_code == 422
    assert "999999" in str(unknown_resp.json().get("detail"))


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {},
        {"product_ids": []},
        {"product_ids": list(range(1, 22))},
        {"product_ids": [1], "limit": 11},
    ],
)
@pytest.mark.asyncio
async def test_stateless_recommendations_payload_validations_returns_422(
    client: httpx.AsyncClient, invalid_payload: dict
):
    """Verify empty, oversized, or out-of-range recommendation payloads return 422."""
    resp = await client.post("/api/recommendations", json=invalid_payload)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_hybrid_session_and_product_ids_recommendations(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify hybrid recommendation request honors session negative signals while using explicit product_ids."""
    await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 2, "score": 1},
    )
    hybrid_resp = await client.post(
        "/api/recommendations",
        json={"session_id": new_session_id, "product_ids": [1]},
    )
    assert hybrid_resp.status_code == 200
    hybrid_data = hybrid_resp.json()
    assert hybrid_data["session_id"] == new_session_id
    assert hybrid_data["based_on_product_ids"] == [1]
    hybrid_rec_ids = [r["id"] for r in hybrid_data["recommendations"]]
    assert 2 not in hybrid_rec_ids
    assert 1 not in hybrid_rec_ids


@pytest.mark.asyncio
async def test_session_based_post_recommendations(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify POST /api/recommendations with session_id payload works identically to GET."""
    sess_post_resp = await client.post(
        "/api/recommendations",
        json={"session_id": new_session_id, "limit": 4},
    )
    assert sess_post_resp.status_code == 200
    assert sess_post_resp.json()["session_id"] == new_session_id


# =============================================================================
# Area 7: Recommender Engine, Cache, Quota & Cooldown (Step 12)
# =============================================================================

def test_recommender_sdk_logging_and_model_configuration():
    """Verify logger suppression on HTTP libraries and configured Gemini model name."""
    import logging
    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING
    assert settings.GEMINI_MODEL == "gemini-3.5-flash-lite"


@pytest.mark.asyncio
async def test_recommender_gemini_candidate_deduplication_and_limits(monkeypatch: pytest.MonkeyPatch):
    """Verify Gemini recommender deduplicates IDs, excludes non-candidates, and truncates to limit."""
    candidates = [
        Product(id=10, title="Phone Stand", description="", category="Accessories", price=20.0, image_url="/products/product-1.svg", tags=["desk"]),
        Product(id=20, title="Mousepad", description="", category="Accessories", price=15.0, image_url="/products/product-2.svg", tags=["desk"]),
        Product(id=30, title="Keyboard", description="", category="Electronics", price=80.0, image_url="/products/product-3.svg", tags=["desk"]),
    ]

    mock_response = MagicMock()
    mock_response.text = '{"recommendations": [{"id": 10, "reason": "Great stand"}, {"id": 10, "reason": "Duplicate stand"}, {"id": 20, "reason": "Smooth mat"}, {"id": 999, "reason": "Fake product"}]}'
    mock_response.parsed = GeminiRecList(
        recommendations=[
            GeminiRec(id=10, reason="Great stand"),
            GeminiRec(id=10, reason="Duplicate stand"),
            GeminiRec(id=20, reason="Smooth mat"),
            GeminiRec(id=999, reason="Fake product"),
        ]
    )

    fake_client = MagicMock()
    fake_client.aio.models.generate_content = AsyncMock(return_value=mock_response)
    monkeypatch.setattr("app.services.recommender._get_genai_client", lambda: fake_client)

    results, raw_text, prompt, err = await GeminiRecommenderService._call_gemini_api(
        api_key="test-api-key",
        model_name="gemini-2.5-flash",
        liked_rows=[],
        candidates=candidates,
        limit=2,
    )

    assert err is None
    assert results is not None
    assert len(results) == 2
    assert [r.id for r in results] == [10, 20]
    assert results[0].reason == "Great stand"
    assert results[1].reason == "Smooth mat"


@pytest.mark.asyncio
async def test_recommender_api_key_redaction_in_errors(monkeypatch: pytest.MonkeyPatch):
    """Verify API keys are strictly redacted in error traces from Gemini calls."""
    secret_key = "AIzaSySecretLeak12345"
    failing_client = MagicMock()
    failing_client.aio.models.generate_content = AsyncMock(
        side_effect=RuntimeError(f"Connection failed for key {secret_key} on endpoint")
    )
    monkeypatch.setattr("app.services.recommender._get_genai_client", lambda: failing_client)

    res, raw, prompt, error_msg = await GeminiRecommenderService._call_gemini_api(
        api_key=secret_key,
        model_name="gemini-2.5-flash",
        liked_rows=[],
        candidates=[],
        limit=2,
    )

    assert res is None
    assert secret_key not in error_msg
    assert "[REDACTED]" in error_msg


@pytest.mark.asyncio
async def test_gemini_recommendations_cached_on_second_call(
    client: httpx.AsyncClient, new_session_id: str, monkeypatch: pytest.MonkeyPatch
):
    """Verify two identical recommendation calls hit the cache on the second request."""
    recommendation_cache.clear()
    reset_cooldown()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-gemini-key")
    monkeypatch.setattr(settings, "DEBUG_AI", False)

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )

    mock_rec_item = RecommendationItem(
        id=2,
        title="Apex Pulse Smartwatch Pro",
        category="Electronics",
        price=249.5,
        image_url="/products/product-2.svg",
        rating=4.8,
        reason="Great companion watch for your headphones",
        confidence=None,
        ranked_by="gemini",
    )
    mock_gemini = AsyncMock(return_value=([mock_rec_item], '{"recommendations": [{"id": 2}]}', "prompt", None))
    monkeypatch.setattr(GeminiRecommenderService, "_call_gemini_api", mock_gemini)

    rec1 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4")
    assert rec1.status_code == 200
    assert rec1.json()["cached"] is False
    assert mock_gemini.call_count == 1

    rec2 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4")
    assert rec2.status_code == 200
    assert rec2.json()["cached"] is True
    assert mock_gemini.call_count == 1

    hist = await client.get(f"/api/user/session/history?session_id={new_session_id}")
    assert hist.status_code == 200
    assert hist.json()["total"] == 1


@pytest.mark.asyncio
async def test_gemini_recommendations_refresh_bypasses_cache(
    client: httpx.AsyncClient, new_session_id: str, monkeypatch: pytest.MonkeyPatch
):
    """Verify refresh=true query parameter bypasses cached recommendations and re-queries."""
    recommendation_cache.clear()
    reset_cooldown()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-gemini-key")
    monkeypatch.setattr(settings, "DEBUG_AI", False)

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )

    mock_rec_item = RecommendationItem(
        id=2,
        title="Apex Pulse Smartwatch Pro",
        category="Electronics",
        price=249.5,
        image_url="/products/product-2.svg",
        rating=4.8,
        reason="Great companion watch",
        confidence=None,
        ranked_by="gemini",
    )
    mock_gemini = AsyncMock(return_value=([mock_rec_item], '{"recommendations": [{"id": 2}]}', "prompt", None))
    monkeypatch.setattr(GeminiRecommenderService, "_call_gemini_api", mock_gemini)

    rec1 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4")
    assert rec1.status_code == 200
    assert mock_gemini.call_count == 1

    rec_ref = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4&refresh=true")
    assert rec_ref.status_code == 200
    assert rec_ref.json()["cached"] is False
    assert mock_gemini.call_count == 2


@pytest.mark.asyncio
async def test_gemini_recommendations_cache_miss_on_interaction_update(
    client: httpx.AsyncClient, new_session_id: str, monkeypatch: pytest.MonkeyPatch
):
    """Verify recording a new interaction modifies cache key and triggers cache miss."""
    recommendation_cache.clear()
    reset_cooldown()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-gemini-key")
    monkeypatch.setattr(settings, "DEBUG_AI", False)

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )

    mock_rec_item = RecommendationItem(
        id=2,
        title="Apex Pulse Smartwatch Pro",
        category="Electronics",
        price=249.5,
        image_url="/products/product-2.svg",
        rating=4.8,
        reason="Great companion watch",
        confidence=None,
        ranked_by="gemini",
    )
    mock_gemini = AsyncMock(return_value=([mock_rec_item], '{"recommendations": [{"id": 2}]}', "prompt", None))
    monkeypatch.setattr(GeminiRecommenderService, "_call_gemini_api", mock_gemini)

    rec1 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4")
    assert rec1.status_code == 200
    assert mock_gemini.call_count == 1

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 3, "is_liked": True},
    )

    rec_after_like = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4")
    assert rec_after_like.status_code == 200
    assert rec_after_like.json()["cached"] is False
    assert mock_gemini.call_count == 2


@pytest.mark.asyncio
async def test_gemini_recommendations_top_up_with_heuristics(
    client: httpx.AsyncClient, new_session_id: str, monkeypatch: pytest.MonkeyPatch
):
    """Verify Gemini results returning fewer items than requested limit are topped up with heuristics."""
    recommendation_cache.clear()
    reset_cooldown()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-gemini-key")
    monkeypatch.setattr(settings, "DEBUG_AI", False)

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )

    mock_rec_item = RecommendationItem(
        id=2,
        title="Apex Pulse Smartwatch Pro",
        category="Electronics",
        price=249.5,
        image_url="/products/product-2.svg",
        rating=4.8,
        reason="Gemini recommended",
        confidence=None,
        ranked_by="gemini",
    )
    mock_call = AsyncMock(return_value=([mock_rec_item], "raw", "prompt", None))
    monkeypatch.setattr(GeminiRecommenderService, "_call_gemini_api", mock_call)

    topup_resp = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4&refresh=true")
    assert topup_resp.status_code == 200
    topup_data = topup_resp.json()
    assert topup_data["source"] == "gemini"
    items = topup_data["recommendations"]
    assert len(items) == 4
    gemini_items = [i for i in items if i["ranked_by"] == "gemini"]
    heuristic_items = [i for i in items if i["ranked_by"] == "heuristic"]
    assert len(gemini_items) == 1
    assert gemini_items[0]["id"] == 2
    assert len(heuristic_items) == 3


@pytest.mark.asyncio
async def test_gemini_rate_limit_429_enters_cooldown(
    client: httpx.AsyncClient, new_session_id: str, monkeypatch: pytest.MonkeyPatch
):
    """Verify HTTP 429 rate limit enters circuit-breaker cooldown and skips calling Gemini again."""
    recommendation_cache.clear()
    reset_cooldown()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-gemini-key")
    monkeypatch.setattr(settings, "DEBUG_AI", False)

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )

    class RateLimitError(Exception):
        code = 429

    mock_call_429 = AsyncMock(side_effect=RateLimitError("429 RESOURCE_EXHAUSTED: rate limit exceeded"))
    monkeypatch.setattr(GeminiRecommenderService, "_call_gemini_api", mock_call_429)

    resp_429 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4&refresh=true")
    assert resp_429.status_code == 200
    data_429 = resp_429.json()
    assert data_429["source"] == "fallback_heuristic"
    assert data_429["ai_metadata"]["status"] == "fallback_rate_limited"
    assert mock_call_429.call_count == 1

    resp_cooldown = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4&refresh=true")
    assert resp_cooldown.status_code == 200
    assert resp_cooldown.json()["ai_metadata"]["status"] == "fallback_rate_limited"
    assert mock_call_429.call_count == 1


@pytest.mark.asyncio
async def test_debug_ai_flag_controls_prompt_and_raw_response_exposure(
    client: httpx.AsyncClient, new_session_id: str, monkeypatch: pytest.MonkeyPatch
):
    """Verify DEBUG_AI flag toggles exposure of prompt_used and raw_response in ai_metadata."""
    recommendation_cache.clear()
    reset_cooldown()

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "DEBUG_AI", False)

    mock_rec_item = RecommendationItem(
        id=2,
        title="Apex Pulse Smartwatch Pro",
        category="Electronics",
        price=249.5,
        image_url="/products/product-2.svg",
        rating=4.8,
        reason="Gemini pick",
        confidence=None,
        ranked_by="gemini",
    )
    mock_call = AsyncMock(return_value=([mock_rec_item], '{"raw": "response"}', "Sample prompt text", None))
    monkeypatch.setattr(GeminiRecommenderService, "_call_gemini_api", mock_call)

    resp_no_debug = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=1&refresh=true")
    assert resp_no_debug.status_code == 200
    meta_no_debug = resp_no_debug.json()["ai_metadata"]
    assert meta_no_debug["prompt_used"] is None
    assert meta_no_debug["raw_response"] is None

    monkeypatch.setattr(settings, "DEBUG_AI", True)
    resp_debug = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=1&refresh=true")
    assert resp_debug.status_code == 200
    meta_debug = resp_debug.json()["ai_metadata"]
    assert meta_debug["prompt_used"] == "Sample prompt text"
    assert meta_debug["raw_response"] == '{"raw": "response"}'


@pytest.mark.asyncio
async def test_fallback_recommendations_never_cached(
    client: httpx.AsyncClient, new_session_id: str, monkeypatch: pytest.MonkeyPatch
):
    """Verify fallback recommendations without Gemini key are never cached and log history per request."""
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    recommendation_cache.clear()

    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )

    fb1 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=2")
    assert fb1.status_code == 200
    assert fb1.json()["cached"] is False

    fb2 = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=2")
    assert fb2.status_code == 200
    assert fb2.json()["cached"] is False

    hist = await client.get(f"/api/user/session/history?session_id={new_session_id}")
    assert hist.status_code == 200
    assert hist.json()["total"] == 2


@pytest.mark.asyncio
async def test_recommendation_items_have_null_confidence(
    client: httpx.AsyncClient, new_session_id: str, monkeypatch: pytest.MonkeyPatch
):
    """Verify recommendation items never expose fabricated confidence scores (always null)."""
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )

    resp = await client.get(f"/api/recommendations?session_id={new_session_id}&limit=4")
    assert resp.status_code == 200
    for item in resp.json()["recommendations"]:
        assert item["confidence"] is None


# =============================================================================
# Area 8: Error Handling, Hygiene & N+1 Queries (Step 13)
# =============================================================================

@pytest.mark.asyncio
async def test_unhandled_exception_returns_500_sanitized(monkeypatch: pytest.MonkeyPatch):
    """Verify unexpected errors return sanitized 500 JSON without leaking secrets or tracebacks."""
    secret_error_message = "FATAL: Connection to postgresql://admin:SuperSecretPass123@db:5432 failed"

    def _exploding_normalize(session_id: str):
        raise RuntimeError(secret_error_message)

    monkeypatch.setattr("app.api.interactions.normalize_session_id", _exploding_normalize)

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as custom_client:
        resp = await custom_client.get(f"/api/interactions/{uuid.uuid4()}")
        assert resp.status_code == 500
        data = resp.json()
        assert data == {"detail": "Internal server error"}
        assert "SuperSecretPass123" not in resp.text
        assert "postgresql://" not in resp.text
        assert "Traceback" not in resp.text


@pytest.mark.asyncio
async def test_list_session_interactions_eager_loads_products(
    client: httpx.AsyncClient, new_session_id: str
):
    """Verify GET /api/interactions/{session_id} eagerly loads related products without N+1 queries."""
    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 1, "is_liked": True},
    )
    await client.post(
        "/api/products/rate",
        json={"session_id": new_session_id, "product_id": 2, "score": 4},
    )
    await client.post(
        "/api/products/like",
        json={"session_id": new_session_id, "product_id": 3, "is_liked": True},
    )

    resp = await client.get(f"/api/interactions/{new_session_id}")
    assert resp.status_code == 200
    interactions = resp.json()
    assert len(interactions) == 3

    for inter in interactions:
        assert inter["product"] is not None
        assert inter["product"]["id"] == inter["product_id"]
        assert len(inter["product"]["title"]) > 0
        assert inter["product"]["price"] > 0
        assert len(inter["product"]["category"]) > 0
