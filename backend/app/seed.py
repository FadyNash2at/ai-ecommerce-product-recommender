import json
import asyncio
from pathlib import Path
from sqlalchemy import select, func, delete, text

from app.config import settings
from app.database import AsyncSessionLocal
from app.db_utils import get_insert
from app.models import Product

MOCK_PRODUCTS_PATH = Path(__file__).parent / "mock_products.json"


async def sync_products_id_sequence(session) -> None:
    """
    Synchronize PostgreSQL products id sequence with the current MAX(id).
    Skips on SQLite or other non-PostgreSQL dialects.
    """
    if session.bind.dialect.name == "postgresql":
        await session.execute(
            text(
                "SELECT setval(pg_get_serial_sequence('products', 'id'), "
                "COALESCE((SELECT MAX(id) FROM products), 1), true)"
            )
        )
        print("[Seed] products id sequence synced to MAX(id)")


async def seed_products(force: bool = False) -> int:
    """
    Seed the database with mock products from mock_products.json.
    """
    if not MOCK_PRODUCTS_PATH.exists():
        print(f"[Seed Error] Cannot find {MOCK_PRODUCTS_PATH}")
        return 0

    with open(MOCK_PRODUCTS_PATH, "r", encoding="utf-8") as f:
        products_data = json.load(f)

    rows = [
        {
            "id": item["id"],
            "title": item["title"],
            "description": item["description"],
            "price": item["price"],
            "category": item["category"],
            "brand": item.get("brand"),
            "image_url": item["image_url"],
            "rating": item.get("rating", 4.5),
            "rating_count": item.get("rating_count", 0),
            "tags": item.get("tags", []),
            "specs": item.get("specs", {}),
        }
        for item in products_data
    ]

    async with AsyncSessionLocal() as session:
        dialect_name = session.bind.dialect.name
        insert_fn = get_insert(dialect_name)

        stmt = select(func.count(Product.id))
        result = await session.execute(stmt)
        count = result.scalar_one()

        if force:
            print(
                "[WARNING] Force seeding requested. Deleting all products! "
                "This will also delete all interactions through ON DELETE CASCADE."
            )
            await session.execute(delete(Product))
            count = 0

        if count > 0 and not settings.SEED_SYNC_PRODUCTS:
            print(f"[Seed] {count} products present - skipping (SEED_SYNC_PRODUCTS=false)")
        elif count > 0 and settings.SEED_SYNC_PRODUCTS:
            ins_stmt = insert_fn(Product).values(rows)
            upsert_stmt = ins_stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "title": ins_stmt.excluded.title,
                    "description": ins_stmt.excluded.description,
                    "price": ins_stmt.excluded.price,
                    "category": ins_stmt.excluded.category,
                    "brand": ins_stmt.excluded.brand,
                    "image_url": ins_stmt.excluded.image_url,
                    "rating": ins_stmt.excluded.rating,
                    "rating_count": ins_stmt.excluded.rating_count,
                    "tags": ins_stmt.excluded.tags,
                    "specs": ins_stmt.excluded.specs,
                },
            )
            await session.execute(upsert_stmt)
            print(f"[Seed] Database contains {count} products. Upserted from mock_products.json (SEED_SYNC_PRODUCTS=true).")
        else:
            ins_stmt = insert_fn(Product).values(rows).on_conflict_do_nothing(index_elements=["id"])
            await session.execute(ins_stmt)
            print(f"[Seed] Successfully seeded {len(rows)} products into the database.")

        await sync_products_id_sequence(session)
        await session.commit()

        final_count_res = await session.execute(select(func.count(Product.id)))
        return final_count_res.scalar_one()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Seed database with mock products.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-seed by deleting all products (wipes all user interactions via CASCADE).",
    )
    args = parser.parse_args()
    asyncio.run(seed_products(force=args.force))
