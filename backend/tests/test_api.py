import pytest
import uuid
import httpx
from app.database import init_db
from app.main import app
from app.seed import seed_products, seed_synthetic_users
from app.services.cache import recommendation_cache
from app.services.recommender import reset_cooldown


@pytest.fixture(autouse=True)
async def ensure_db():
    await init_db()
    await seed_products(force=False)
    await seed_synthetic_users()


@pytest.fixture(autouse=True)
def clear_cache_and_cooldown():
    recommendation_cache.clear()
    reset_cooldown()
    yield
    recommendation_cache.clear()
    reset_cooldown()


@pytest.mark.asyncio
async def test_health_and_root():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"

        root_resp = await client.get("/")
        assert root_resp.status_code == 200
        assert "E-Commerce" in root_resp.json()["project"]


@pytest.mark.asyncio
async def test_list_products_and_categories():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Categories
        cat_resp = await client.get("/api/products/categories")
        assert cat_resp.status_code == 200
        categories = cat_resp.json()
        assert len(categories) > 0
        assert "Electronics" in categories

        # Products list
        prod_resp = await client.get("/api/products?page=1&page_size=6")
        assert prod_resp.status_code == 200
        data = prod_resp.json()
        assert len(data["items"]) == 6
        assert data["total"] >= 20

        # Filter by category
        filtered_resp = await client.get("/api/products?category=Electronics")
        assert filtered_resp.status_code == 200
        filtered_data = filtered_resp.json()
        for item in filtered_data["items"]:
            assert item["category"] == "Electronics"


@pytest.mark.asyncio
async def test_interaction_and_session():
    transport = httpx.ASGITransport(app=app)
    session_id = str(uuid.uuid4())

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Like product #1
        like_resp = await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 1, "is_liked": True, "rating": 5},
        )
        assert like_resp.status_code == 200
        like_data = like_resp.json()
        assert like_data["is_liked"] is True
        assert like_data["rating"] == 5

        # 2. Check session info
        sess_resp = await client.get(f"/api/user/session?session_id={session_id}")
        assert sess_resp.status_code == 200
        sess_data = sess_resp.json()
        assert sess_data["id"] == session_id
        assert len(sess_data["liked_products"]) == 1
        assert sess_data["liked_products"][0]["id"] == 1

        # 3. Recommendations for this session
        recom_resp = await client.get(f"/api/recommendations?session_id={session_id}&limit=3")
        assert recom_resp.status_code == 200
        recom_data = recom_resp.json()
        assert len(recom_data["recommendations"]) > 0
        assert recom_data["session_id"] == session_id
        # Ensure product #1 is not recommended to itself
        rec_ids = [r["id"] for r in recom_data["recommendations"]]
        assert 1 not in rec_ids
        for rec in recom_data["recommendations"]:
            assert "reason" in rec and len(rec["reason"]) > 0


@pytest.mark.asyncio
async def test_recommender_service_sdk_and_security(monkeypatch):
    import logging
    from unittest.mock import AsyncMock, MagicMock
    from app.models import Product
    from app.config import settings
    from app.services.recommender import (
        GeminiRecommenderService,
        GeminiRec,
        GeminiRecList,
        _get_genai_client,
    )

    # 1. Verify logger levels for HTTP libraries
    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING
    assert settings.GEMINI_MODEL == "gemini-3.5-flash-lite"

    # 2. Test candidate validation, deduplication, and limit handling in _call_gemini_api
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
    # Product #10 should not be duplicated, product #999 should not be present
    assert [r.id for r in results] == [10, 20]
    assert results[0].reason == "Great stand"
    assert results[1].reason == "Smooth mat"

    # 3. Test API key redaction in error handling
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
        candidates=candidates,
        limit=2,
    )

    assert res is None
    assert secret_key not in error_msg
    assert "[REDACTED]" in error_msg


@pytest.mark.asyncio
async def test_session_id_uuid_validation():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. POST /api/products/like with session_id "not-a-uuid" -> 422
        bad_like_resp = await client.post(
            "/api/products/like",
            json={"session_id": "not-a-uuid", "product_id": 1, "is_liked": True},
        )
        assert bad_like_resp.status_code == 422

        # 2. GET /api/recommendations with header X-Session-ID "abc" -> 422
        bad_header_resp = await client.get(
            "/api/recommendations",
            headers={"X-Session-ID": "abc"},
        )
        assert bad_header_resp.status_code == 422

        # 3. An uppercase UUID is accepted and the response session_id is lowercase
        raw_uuid = str(uuid.uuid4())
        uppercase_uuid = raw_uuid.upper()
        lowercase_uuid = raw_uuid.lower()

        rec_resp = await client.get(
            f"/api/recommendations?session_id={uppercase_uuid}&limit=2"
        )
        assert rec_resp.status_code == 200
        rec_data = rec_resp.json()
        assert rec_data["session_id"] == lowercase_uuid


@pytest.mark.asyncio
async def test_interaction_upsert_and_rating_preservation():
    transport = httpx.ASGITransport(app=app)
    session_id = str(uuid.uuid4())

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Liking the same product twice for the same session -> both 200
        resp1 = await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 1, "is_liked": True},
        )
        assert resp1.status_code == 200

        resp2 = await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 1, "is_liked": True},
        )
        assert resp2.status_code == 200

        # GET /api/interactions/{session_id} returns exactly 1 interaction for that product
        inter_resp = await client.get(f"/api/interactions/{session_id}")
        assert inter_resp.status_code == 200
        items = inter_resp.json()
        prod_1_items = [i for i in items if i["product_id"] == 1]
        assert len(prod_1_items) == 1

        # 2. Like with rating 4, then like again without rating -> rating is still 4
        rate_resp = await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 2, "is_liked": True, "rating": 4},
        )
        assert rate_resp.status_code == 200
        assert rate_resp.json()["rating"] == 4

        re_like_resp = await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 2, "is_liked": False},
        )
        assert re_like_resp.status_code == 200
        re_like_data = re_like_resp.json()
        assert re_like_data["rating"] == 4
        assert re_like_data["is_liked"] is False


@pytest.mark.asyncio
async def test_seed_products_idempotency():
    from sqlalchemy import select, func
    from app.models import Product
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        initial_count = (await session.execute(select(func.count(Product.id)))).scalar_one()

    # Call seed_products(force=False) twice
    count1 = await seed_products(force=False)
    count2 = await seed_products(force=False)

    async with AsyncSessionLocal() as session:
        final_count = (await session.execute(select(func.count(Product.id)))).scalar_one()

    assert count1 == initial_count
    assert count2 == initial_count
    assert final_count == initial_count


@pytest.mark.asyncio
async def test_sync_products_id_sequence(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock
    from app.seed import sync_products_id_sequence
    from app.database import AsyncSessionLocal

    # 1. On SQLite (default local test db), sync_products_id_sequence skips safely
    async with AsyncSessionLocal() as session:
        assert session.bind.dialect.name == "sqlite"
        await sync_products_id_sequence(session)

    # 2. When dialect is postgresql, it executes the setval statement
    mock_session = MagicMock()
    mock_session.bind.dialect.name = "postgresql"
    mock_session.execute = AsyncMock()

    await sync_products_id_sequence(mock_session)
    mock_session.execute.assert_awaited_once()
    call_arg = mock_session.execute.await_args[0][0]
    assert "pg_get_serial_sequence('products', 'id')" in str(call_arg)


@pytest.mark.asyncio
async def test_separated_like_and_rating_signals():
    transport = httpx.ASGITransport(app=app)
    session_id = str(uuid.uuid4())

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Rate 1 star on a new product -> is_liked false; it is NOT in session liked_products but IS in rated_products
        rate1_resp = await client.post(
            "/api/products/rate",
            json={"session_id": session_id, "product_id": 3, "score": 1},
        )
        assert rate1_resp.status_code == 200
        rate1_data = rate1_resp.json()
        assert rate1_data["is_liked"] is False
        assert rate1_data["rating"] == 1

        sess_resp = await client.get(f"/api/user/session?session_id={session_id}")
        assert sess_resp.status_code == 200
        sess_data = sess_resp.json()
        liked_ids = [p["id"] for p in sess_data["liked_products"]]
        rated_ids = [p["id"] for p in sess_data["rated_products"]]
        assert 3 not in liked_ids
        assert 3 in rated_ids

        # 2. Like, then rate 2 -> still liked. Unlike -> rating 2 kept
        like4_resp = await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 4, "is_liked": True},
        )
        assert like4_resp.status_code == 200
        assert like4_resp.json()["is_liked"] is True

        rate4_resp = await client.post(
            "/api/products/rate",
            json={"session_id": session_id, "product_id": 4, "score": 2},
        )
        assert rate4_resp.status_code == 200
        assert rate4_resp.json()["is_liked"] is True
        assert rate4_resp.json()["rating"] == 2

        unlike4_resp = await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 4, "is_liked": False},
        )
        assert unlike4_resp.status_code == 200
        assert unlike4_resp.json()["is_liked"] is False
        assert unlike4_resp.json()["rating"] == 2

        # 3. Rate then rate with score null on an unliked product -> no interaction row left
        rate5_resp = await client.post(
            "/api/products/rate",
            json={"session_id": session_id, "product_id": 5, "score": 3},
        )
        assert rate5_resp.status_code == 200
        assert rate5_resp.json()["rating"] == 3

        clear5_resp = await client.post(
            "/api/products/rate",
            json={"session_id": session_id, "product_id": 5, "score": None},
        )
        assert clear5_resp.status_code == 200
        assert clear5_resp.json()["id"] == 0
        assert clear5_resp.json()["rating"] is None
        assert clear5_resp.json()["is_liked"] is False

        list_resp = await client.get(f"/api/interactions/{session_id}")
        assert list_resp.status_code == 200
        all_prod_ids = [i["product_id"] for i in list_resp.json()]
        assert 5 not in all_prod_ids

        # 4. Rate score 6 -> 422; rate product 999999 -> 404
        bad_score_resp = await client.post(
            "/api/products/rate",
            json={"session_id": session_id, "product_id": 1, "score": 6},
        )
        assert bad_score_resp.status_code == 422

        not_found_resp = await client.post(
            "/api/products/rate",
            json={"session_id": session_id, "product_id": 999999, "score": 4},
        )
        assert not_found_resp.status_code == 404

        # 5. Recommendations: like product A, rate product B 1 star -> based_on_product_ids == [A] and B is not recommended
        rec_session = str(uuid.uuid4())
        await client.post(
            "/api/products/like",
            json={"session_id": rec_session, "product_id": 1, "is_liked": True},
        )
        await client.post(
            "/api/products/rate",
            json={"session_id": rec_session, "product_id": 2, "score": 1},
        )

        rec_resp = await client.get(f"/api/recommendations?session_id={rec_session}&limit=4")
        assert rec_resp.status_code == 200
        rec_data = rec_resp.json()
        assert rec_data["based_on_product_ids"] == [1]
        rec_ids = [r["id"] for r in rec_data["recommendations"]]
        assert 2 not in rec_ids


@pytest.mark.asyncio
async def test_synthetic_users_and_session_protection():
    from collections import defaultdict
    from sqlalchemy import select, func
    from app.models import Product, Session, Interaction
    from app.database import AsyncSessionLocal

    # 1. Exactly 18 synthetic sessions exist; calling seed_synthetic_users twice keeps counts unchanged
    async with AsyncSessionLocal() as session:
        synth_sessions = (
            await session.execute(select(Session).where(Session.is_synthetic == True))
        ).scalars().all()
        assert len(synth_sessions) == 18

        synth_inter_count_1 = (
            await session.execute(
                select(func.count(Interaction.id))
                .join(Session, Interaction.session_id == Session.id)
                .where(Session.is_synthetic == True)
            )
        ).scalar_one()

    # Call seed_synthetic_users again
    await seed_synthetic_users()

    async with AsyncSessionLocal() as session:
        synth_sessions_2 = (
            await session.execute(select(Session).where(Session.is_synthetic == True))
        ).scalars().all()
        assert len(synth_sessions_2) == 18

        synth_inter_count_2 = (
            await session.execute(
                select(func.count(Interaction.id))
                .join(Session, Interaction.session_id == Session.id)
                .where(Session.is_synthetic == True)
            )
        ).scalar_one()
        assert synth_inter_count_2 == synth_inter_count_1

        # 2. Every synthetic interaction references an existing product
        all_product_ids = set(
            (await session.execute(select(Product.id))).scalars().all()
        )
        synth_interactions = (
            await session.execute(
                select(Interaction)
                .join(Session, Interaction.session_id == Session.id)
                .where(Session.is_synthetic == True)
            )
        ).scalars().all()

        assert len(synth_interactions) > 0
        for inter in synth_interactions:
            assert inter.product_id in all_product_ids

        # 3. Each synthetic user has at least 4 liked products
        user_likes = defaultdict(list)
        for inter in synth_interactions:
            if inter.is_liked:
                user_likes[inter.session_id].append(inter.product_id)

        assert len(user_likes) == 18
        for sess_id, liked_ids in user_likes.items():
            assert len(liked_ids) >= 4, f"Session {sess_id} has fewer than 4 likes"

        # 4. Co-like data exists: for product 1, at least one OTHER product is liked by >= 2 synthetic users who also liked product 1
        p1_sessions = {
            inter.session_id
            for inter in synth_interactions
            if inter.product_id == 1 and inter.is_liked
        }
        assert len(p1_sessions) >= 2, "Product 1 should be liked by at least 2 synthetic users"

        other_product_co_likes = defaultdict(int)
        for inter in synth_interactions:
            if inter.session_id in p1_sessions and inter.product_id != 1 and inter.is_liked:
                other_product_co_likes[inter.product_id] += 1

        assert any(
            count >= 2 for count in other_product_co_likes.values()
        ), f"Expected at least one co-liked product with >= 2 users, got {dict(other_product_co_likes)}"

        # Pick one synthetic session for reset protection testing
        synthetic_session_id = synth_sessions[0].id

    # 5. Reset of a synthetic session -> 403; reset of a normal session still works
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Reset synthetic session -> 403 Forbidden
        bad_reset_resp = await client.post(
            f"/api/user/session/reset?session_id={synthetic_session_id}"
        )
        assert bad_reset_resp.status_code == 403
        assert "Synthetic demo sessions cannot be reset" in bad_reset_resp.json()["detail"]

        # Reset normal user session -> 200 OK
        normal_session_id = str(uuid.uuid4())
        await client.post(
            "/api/products/like",
            json={"session_id": normal_session_id, "product_id": 1, "is_liked": True},
        )
        good_reset_resp = await client.post(
            f"/api/user/session/reset?session_id={normal_session_id}"
        )
        assert good_reset_resp.status_code == 200
        assert good_reset_resp.json()["liked_products"] == []
        assert good_reset_resp.json()["total_interactions"] == 0
        assert good_reset_resp.json()["is_synthetic"] is False


@pytest.mark.asyncio
async def test_collaborative_recommendations_and_also_liked_endpoint():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. also-liked for product 1: 200, product 1 not in items, items sorted by also_liked_by desc, source "collaborative", first item also_liked_by >= 2
        anon_resp = await client.get("/api/products/1/also-liked?limit=4")
        assert anon_resp.status_code == 200
        anon_data = anon_resp.json()
        assert anon_data["product_id"] == 1
        assert anon_data["source"] == "collaborative"
        items = anon_data["items"]
        assert len(items) > 0
        item_ids = [item["id"] for item in items]
        assert 1 not in item_ids

        also_liked_counts = [item["also_liked_by"] for item in items]
        # Check sorted descending
        assert also_liked_counts == sorted(also_liked_counts, reverse=True)
        assert items[0]["also_liked_by"] >= 2

        # 2. also-liked for 999999 -> 404; limit 0 -> 422
        nf_resp = await client.get("/api/products/999999/also-liked")
        assert nf_resp.status_code == 404

        bad_limit_resp = await client.get("/api/products/1/also-liked?limit=0")
        assert bad_limit_resp.status_code == 422

        # 3. A new session that likes product 1 and calls also-liked with its X-Session-ID:
        # counts are not inflated by its own like (compare with anonymous call)
        user_session_id = str(uuid.uuid4())
        await client.post(
            "/api/products/like",
            json={"session_id": user_session_id, "product_id": 1, "is_liked": True},
        )
        auth_resp = await client.get(
            "/api/products/1/also-liked?limit=4",
            headers={"X-Session-ID": user_session_id},
        )
        assert auth_resp.status_code == 200
        auth_data = auth_resp.json()
        auth_counts = [item["also_liked_by"] for item in auth_data["items"]]
        assert auth_counts == also_liked_counts

        # 4. Recommendations for a session that likes product 1:
        # at least one item has candidate_source "collaborative" and also_liked_by > 0;
        # liked/disliked products are never recommended
        await client.post(
            "/api/products/rate",
            json={"session_id": user_session_id, "product_id": 3, "score": 1},
        )  # dislike product 3
        rec_resp = await client.get(
            f"/api/recommendations?session_id={user_session_id}&limit=4"
        )
        assert rec_resp.status_code == 200
        rec_data = rec_resp.json()
        rec_items = rec_data["recommendations"]
        rec_pids = [r["id"] for r in rec_items]

        # Product 1 (liked) and Product 3 (disliked) must never be recommended
        assert 1 not in rec_pids
        assert 3 not in rec_pids

        # At least one item has candidate_source == "collaborative" and also_liked_by > 0
        has_collab = any(
            r.get("candidate_source") == "collaborative" and r.get("also_liked_by", 0) > 0
            for r in rec_items
        )
        assert has_collab, f"Expected collaborative recommendation item in: {rec_items}"


@pytest.mark.asyncio
async def test_stateless_recommendations_and_product_ids_payload(monkeypatch):
    from sqlalchemy import select, func
    from app.models import Session
    from app.database import AsyncSessionLocal
    from app.config import settings

    # Ensure GEMINI_API_KEY is empty for deterministic heuristic testing
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Check initial sessions count
        async with AsyncSessionLocal() as session:
            sessions_count_before = (
                await session.execute(select(func.count(Session.id)))
            ).scalar_one()

        # 1. POST {"product_ids":[1,3,7]} -> 200; session_id is null; based_on_product_ids == [1,3,7];
        # no recommended id in {1,3,7}; every item has id, title and a non-empty reason.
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
        for r in recs:
            assert r["id"] is not None
            assert len(r["title"]) > 0
            assert len(r["reason"]) > 0

        # Verify stateless call created no new row in sessions
        async with AsyncSessionLocal() as session:
            sessions_count_after = (
                await session.execute(select(func.count(Session.id)))
            ).scalar_one()
        assert sessions_count_after == sessions_count_before

        # 2. POST {"product_ids":[1,1,3]} -> based_on_product_ids == [1,3]
        dedup_resp = await client.post(
            "/api/recommendations",
            json={"product_ids": [1, 1, 3]},
        )
        assert dedup_resp.status_code == 200
        assert dedup_resp.json()["based_on_product_ids"] == [1, 3]

        # 3. POST {"product_ids":[1,999999]} -> 422 and detail mentions 999999
        unknown_resp = await client.post(
            "/api/recommendations",
            json={"product_ids": [1, 999999]},
        )
        assert unknown_resp.status_code == 422
        assert "999999" in str(unknown_resp.json().get("detail"))

        # 4. POST {} -> 422; POST {"product_ids":[]} -> 422; POST with 21 ids -> 422; limit 11 -> 422
        empty_resp = await client.post("/api/recommendations", json={})
        assert empty_resp.status_code == 422

        empty_list_resp = await client.post("/api/recommendations", json={"product_ids": []})
        assert empty_list_resp.status_code == 422

        too_many_resp = await client.post(
            "/api/recommendations",
            json={"product_ids": list(range(1, 22))},
        )
        assert too_many_resp.status_code == 422

        bad_limit_resp = await client.post(
            "/api/recommendations",
            json={"product_ids": [1], "limit": 11},
        )
        assert bad_limit_resp.status_code == 422

        # 5. Session + product_ids: the session rates product 2 with 1 star;
        # POST {"session_id": sid, "product_ids":[1]} -> product 2 is not recommended; based_on_product_ids == [1]
        sid = str(uuid.uuid4())
        await client.post(
            "/api/products/rate",
            json={"session_id": sid, "product_id": 2, "score": 1},
        )
        hybrid_resp = await client.post(
            "/api/recommendations",
            json={"session_id": sid, "product_ids": [1]},
        )
        assert hybrid_resp.status_code == 200
        hybrid_data = hybrid_resp.json()
        assert hybrid_data["session_id"] == sid
        assert hybrid_data["based_on_product_ids"] == [1]
        hybrid_rec_ids = [r["id"] for r in hybrid_data["recommendations"]]
        assert 2 not in hybrid_rec_ids
        assert 1 not in hybrid_rec_ids

        # 6. Existing session-based POST still passes
        sess_post_resp = await client.post(
            "/api/recommendations",
            json={"session_id": sid, "limit": 4},
        )
        assert sess_post_resp.status_code == 200
        assert sess_post_resp.json()["session_id"] == sid


@pytest.mark.asyncio
async def test_session_management_history_and_synthetic_protection(monkeypatch):
    from sqlalchemy import select, func
    from app.models import Session, RecommendationLog
    from app.database import AsyncSessionLocal
    from app.config import settings

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. POST /api/user/session {} -> 200 with a new UUID
        create_resp = await client.post("/api/user/session", json={})
        assert create_resp.status_code == 200
        new_sess = create_resp.json()
        sid = new_sess["id"]
        assert len(sid) == 36
        assert new_sess["display_name"] is None

        # POST with that id and display_name "Fady" -> same id, name set
        update_resp = await client.post(
            "/api/user/session",
            json={"session_id": sid, "display_name": "  Fady  "},
        )
        assert update_resp.status_code == 200
        updated_sess = update_resp.json()
        assert updated_sess["id"] == sid
        assert updated_sess["display_name"] == "Fady"

        # 2. GET /api/user/session for an unknown UUID -> 404 and no row created
        unknown_id = str(uuid.uuid4())
        async with AsyncSessionLocal() as db_session:
            count_before = (await db_session.execute(select(func.count(Session.id)))).scalar_one()

        get_404_resp = await client.get(f"/api/user/session?session_id={unknown_id}")
        assert get_404_resp.status_code == 404

        async with AsyncSessionLocal() as db_session:
            count_after = (await db_session.execute(select(func.count(Session.id)))).scalar_one()
        assert count_after == count_before

        # 3. Two GET /api/recommendations calls -> history total == 2, newest first, items have id/title/reason
        await client.post(
            "/api/products/like",
            json={"session_id": sid, "product_id": 1, "is_liked": True},
        )
        rec_resp_1 = await client.get(f"/api/recommendations?session_id={sid}&limit=2")
        assert rec_resp_1.status_code == 200
        rec_resp_2 = await client.get(f"/api/recommendations?session_id={sid}&limit=2")
        assert rec_resp_2.status_code == 200

        hist_resp = await client.get(f"/api/user/session/history?session_id={sid}&page=1&page_size=10")
        assert hist_resp.status_code == 200
        hist_data = hist_resp.json()
        assert hist_data["total"] == 2
        assert len(hist_data["items"]) == 2
        # Check newest first
        assert hist_data["items"][0]["id"] > hist_data["items"][1]["id"]
        for log in hist_data["items"]:
            assert len(log["items"]) == 2
            for item in log["items"]:
                assert item["id"] is not None
                assert len(item["title"]) > 0
                assert len(item["reason"]) > 0

        # 4. Stateless POST {"product_ids":[1,3]} -> one log row with session_id NULL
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

        # 5. GET /api/user/sessions with client A lists only A's sessions (not client B's, not synthetic); missing header -> 400
        client_a = str(uuid.uuid4())
        client_b = str(uuid.uuid4())

        # Create session for Client A
        sess_a_resp = await client.post(
            "/api/user/session",
            json={"display_name": "Session A"},
            headers={"X-Client-ID": client_a},
        )
        assert sess_a_resp.status_code == 200
        sess_a_id = sess_a_resp.json()["id"]

        # Create session for Client B
        sess_b_resp = await client.post(
            "/api/user/session",
            json={"display_name": "Session B"},
            headers={"X-Client-ID": client_b},
        )
        assert sess_b_resp.status_code == 200
        sess_b_id = sess_b_resp.json()["id"]

        # Missing header -> 400
        missing_header_resp = await client.get("/api/user/sessions")
        assert missing_header_resp.status_code == 400

        # Client A requests sessions
        client_a_resp = await client.get("/api/user/sessions", headers={"X-Client-ID": client_a})
        assert client_a_resp.status_code == 200
        client_a_sessions = client_a_resp.json()
        a_ids = [s["id"] for s in client_a_sessions]
        assert sess_a_id in a_ids
        assert sess_b_id not in a_ids

        # 6. Reset clears interactions and history
        await client.post(
            "/api/products/like",
            json={"session_id": sess_a_id, "product_id": 2, "is_liked": True},
            headers={"X-Client-ID": client_a},
        )
        await client.get(f"/api/recommendations?session_id={sess_a_id}&limit=2")

        hist_before = (
            await client.get(f"/api/user/session/history?session_id={sess_a_id}")
        ).json()["total"]
        assert hist_before >= 1

        reset_resp = await client.post(f"/api/user/session/reset?session_id={sess_a_id}")
        assert reset_resp.status_code == 200
        reset_data = reset_resp.json()
        assert len(reset_data["liked_products"]) == 0
        assert reset_data["total_interactions"] == 0

        hist_after = (
            await client.get(f"/api/user/session/history?session_id={sess_a_id}")
        ).json()["total"]
        assert hist_after == 0

        # 7. Like/rate on a synthetic session -> 403; POST /api/user/session resume of a synthetic id -> 403
        async with AsyncSessionLocal() as db_session:
            synth_session = (
                await db_session.execute(select(Session).where(Session.is_synthetic == True))
            ).scalars().first()
            assert synth_session is not None
            synth_id = synth_session.id

        synth_like_resp = await client.post(
            "/api/products/like",
            json={"session_id": synth_id, "product_id": 1, "is_liked": True},
        )
        assert synth_like_resp.status_code == 403
        assert "Synthetic demo sessions are read-only" in synth_like_resp.json()["detail"]

        synth_rate_resp = await client.post(
            "/api/products/rate",
            json={"session_id": synth_id, "product_id": 1, "score": 4},
        )
        assert synth_rate_resp.status_code == 403
        assert "Synthetic demo sessions are read-only" in synth_rate_resp.json()["detail"]

        synth_resume_resp = await client.post(
            "/api/user/session",
            json={"session_id": synth_id, "display_name": "Hacked"},
        )
        assert synth_resume_resp.status_code == 403
        assert "Synthetic demo sessions are read-only" in synth_resume_resp.json()["detail"]


@pytest.mark.asyncio
async def test_gemini_quota_protection_and_cache(monkeypatch):
    from unittest.mock import AsyncMock
    from app.config import settings
    from app.services.recommender import GeminiRecommenderService
    from app.schemas import RecommendationItem

    recommendation_cache.clear()
    reset_cooldown()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-gemini-key")
    monkeypatch.setattr(settings, "DEBUG_AI", False)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create user session and like product 1
        sess_resp = await client.post("/api/user/session", json={})
        sid = sess_resp.json()["id"]
        await client.post(
            "/api/products/like",
            json={"session_id": sid, "product_id": 1, "is_liked": True},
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

        # 1. Two identical GET calls -> mock called once; second response cached=true; history total == 1.
        rec1 = await client.get(f"/api/recommendations?session_id={sid}&limit=4")
        assert rec1.status_code == 200
        data1 = rec1.json()
        assert data1["cached"] is False
        assert mock_gemini.call_count == 1

        rec2 = await client.get(f"/api/recommendations?session_id={sid}&limit=4")
        assert rec2.status_code == 200
        data2 = rec2.json()
        assert data2["cached"] is True
        assert mock_gemini.call_count == 1  # Not called again!

        # History total == 1 (cache hit doesn't write to history log)
        hist = await client.get(f"/api/user/session/history?session_id={sid}")
        assert hist.status_code == 200
        assert hist.json()["total"] == 1

        # 2. refresh=true -> mock called again; cached=false.
        rec_ref = await client.get(f"/api/recommendations?session_id={sid}&limit=4&refresh=true")
        assert rec_ref.status_code == 200
        data_ref = rec_ref.json()
        assert data_ref["cached"] is False
        assert mock_gemini.call_count == 2

        # 3. After liking another product, the next call is a cache miss (key changed).
        await client.post(
            "/api/products/like",
            json={"session_id": sid, "product_id": 3, "is_liked": True},
        )
        rec_after_like = await client.get(f"/api/recommendations?session_id={sid}&limit=4")
        assert rec_after_like.status_code == 200
        assert rec_after_like.json()["cached"] is False
        assert mock_gemini.call_count == 3


@pytest.mark.asyncio
async def test_gemini_top_up_and_rate_limit_cooldown(monkeypatch):
    from unittest.mock import AsyncMock
    from app.config import settings
    from app.services.recommender import GeminiRecommenderService
    from app.schemas import RecommendationItem

    recommendation_cache.clear()
    reset_cooldown()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-gemini-key")
    monkeypatch.setattr(settings, "DEBUG_AI", False)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sess_resp = await client.post("/api/user/session", json={})
        sid = sess_resp.json()["id"]
        await client.post(
            "/api/products/like",
            json={"session_id": sid, "product_id": 1, "is_liked": True},
        )

        # 4. Mock returns 1 valid id (2) with limit 4 ->
        # 4 items, 1 ranked_by "gemini", 3 ranked_by "heuristic", source "gemini".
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

        topup_resp = await client.get(f"/api/recommendations?session_id={sid}&limit=4&refresh=true")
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

        # 5. Mock raises an error with code 429 -> fallback with status "fallback_rate_limited";
        # next call within cooldown does NOT call the mock.
        class RateLimitError(Exception):
            code = 429

        mock_call_429 = AsyncMock(side_effect=RateLimitError("429 RESOURCE_EXHAUSTED: rate limit exceeded"))
        monkeypatch.setattr(GeminiRecommenderService, "_call_gemini_api", mock_call_429)

        resp_429 = await client.get(f"/api/recommendations?session_id={sid}&limit=4&refresh=true")
        assert resp_429.status_code == 200
        data_429 = resp_429.json()
        assert data_429["source"] == "fallback_heuristic"
        assert data_429["ai_metadata"]["status"] == "fallback_rate_limited"
        assert mock_call_429.call_count == 1

        # Next call within cooldown should skip calling mock_call_429 completely!
        resp_cooldown = await client.get(f"/api/recommendations?session_id={sid}&limit=4&refresh=true")
        assert resp_cooldown.status_code == 200
        assert resp_cooldown.json()["ai_metadata"]["status"] == "fallback_rate_limited"
        assert mock_call_429.call_count == 1  # Still 1! Mock was not invoked again.


@pytest.mark.asyncio
async def test_debug_ai_and_fallback_never_cached_and_no_fake_confidence(monkeypatch):
    from unittest.mock import AsyncMock
    from app.config import settings
    from app.services.recommender import GeminiRecommenderService
    from app.schemas import RecommendationItem

    recommendation_cache.clear()
    reset_cooldown()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sess_resp = await client.post("/api/user/session", json={})
        sid = sess_resp.json()["id"]
        await client.post(
            "/api/products/like",
            json={"session_id": sid, "product_id": 1, "is_liked": True},
        )

        # 6. DEBUG_AI false -> prompt_used and raw_response are null; DEBUG_AI true -> present.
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

        resp_no_debug = await client.get(f"/api/recommendations?session_id={sid}&limit=1&refresh=true")
        assert resp_no_debug.status_code == 200
        meta_no_debug = resp_no_debug.json()["ai_metadata"]
        assert meta_no_debug["prompt_used"] is None
        assert meta_no_debug["raw_response"] is None

        monkeypatch.setattr(settings, "DEBUG_AI", True)
        resp_debug = await client.get(f"/api/recommendations?session_id={sid}&limit=1&refresh=true")
        assert resp_debug.status_code == 200
        meta_debug = resp_debug.json()["ai_metadata"]
        assert meta_debug["prompt_used"] == "Sample prompt text"
        assert meta_debug["raw_response"] == '{"raw": "response"}'

        # 7. Fallback results (no key) are never cached (two calls -> both cached=false, history total == 2)
        monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
        recommendation_cache.clear()

        # Reset session history
        await client.post(f"/api/user/session/reset?session_id={sid}")
        await client.post(
            "/api/products/like",
            json={"session_id": sid, "product_id": 1, "is_liked": True},
        )

        fb1 = await client.get(f"/api/recommendations?session_id={sid}&limit=2")
        assert fb1.status_code == 200
        assert fb1.json()["cached"] is False

        fb2 = await client.get(f"/api/recommendations?session_id={sid}&limit=2")
        assert fb2.status_code == 200
        assert fb2.json()["cached"] is False

        hist = await client.get(f"/api/user/session/history?session_id={sid}")
        assert hist.status_code == 200
        assert hist.json()["total"] == 2

        # 8. No item has a hard-coded confidence (all null)
        for item in fb1.json()["recommendations"]:
            assert item["confidence"] is None


@pytest.mark.asyncio
async def test_unhandled_exception_returns_500_sanitized(monkeypatch):
    """
    Verify that an unexpected runtime error inside a route returns a clean
    500 Internal server error JSON response and does not leak stack traces or internal secrets.
    """
    secret_error_message = "FATAL: Connection to postgresql://admin:SuperSecretPass123@db:5432 failed"

    # Monkeypatch a function inside the interactions route to raise an unexpected runtime error
    def _exploding_normalize(session_id: str):
        raise RuntimeError(secret_error_message)

    monkeypatch.setattr("app.api.interactions.normalize_session_id", _exploding_normalize)

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(f"/api/interactions/{uuid.uuid4()}")
        assert resp.status_code == 500
        data = resp.json()
        assert data == {"detail": "Internal server error"}
        # Ensure no internal error strings, SQL, or secrets leak into the client response
        assert "SuperSecretPass123" not in resp.text
        assert "postgresql://" not in resp.text
        assert "Traceback" not in resp.text


@pytest.mark.asyncio
async def test_list_session_interactions_eager_loads_products():
    """
    Verify that GET /api/interactions/{session_id} returns populated products for all interactions.
    """
    session_id = str(uuid.uuid4())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create interactions on products 1, 2, and 3
        await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 1, "is_liked": True},
        )
        await client.post(
            "/api/products/rate",
            json={"session_id": session_id, "product_id": 2, "score": 4},
        )
        await client.post(
            "/api/products/like",
            json={"session_id": session_id, "product_id": 3, "is_liked": True},
        )

        resp = await client.get(f"/api/interactions/{session_id}")
        assert resp.status_code == 200
        interactions = resp.json()
        assert len(interactions) == 3

        for inter in interactions:
            assert inter["product"] is not None
            assert inter["product"]["id"] == inter["product_id"]
            assert len(inter["product"]["title"]) > 0
            assert inter["product"]["price"] > 0
            assert len(inter["product"]["category"]) > 0






