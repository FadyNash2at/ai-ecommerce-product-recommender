import pytest
import uuid
import httpx
from app.main import app
from app.seed import seed_products


@pytest.fixture(autouse=True)
async def ensure_db():
    await seed_products(force=False)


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
    session_id = f"test-session-{uuid.uuid4()}"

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
