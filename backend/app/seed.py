import json
import os
import asyncio
from pathlib import Path
from sqlalchemy import select, func
from app.database import AsyncSessionLocal, init_db
from app.models import Product

MOCK_PRODUCTS_PATH = Path(__file__).parent / "mock_products.json"


async def seed_products(force: bool = False) -> int:
    """
    Seed the database with mock products from mock_products.json.
    If products already exist and force=False, skipping seed.
    """
    await init_db()

    async with AsyncSessionLocal() as session:
        # Check current count
        stmt = select(func.count(Product.id))
        result = await session.execute(stmt)
        count = result.scalar_one()

        if not MOCK_PRODUCTS_PATH.exists():
            print(f"[Seed Error] Cannot find {MOCK_PRODUCTS_PATH}")
            return 0

        with open(MOCK_PRODUCTS_PATH, "r", encoding="utf-8") as f:
            products_data = json.load(f)

        if count > 0 and not force:
            from sqlalchemy import update
            for item in products_data:
                await session.execute(
                    update(Product)
                    .where(Product.id == item["id"])
                    .values(
                        title=item["title"],
                        description=item["description"],
                        price=float(item["price"]),
                        category=item["category"],
                        brand=item.get("brand"),
                        image_url=item["image_url"],
                        rating=float(item.get("rating", 4.5)),
                        rating_count=int(item.get("rating_count", 0)),
                        tags=item.get("tags", []),
                        specs=item.get("specs", {}),
                    )
                )
            await session.commit()
            print(f"[Seed] Database contains {count} products. Titles, brands, images, and specs synchronized.")
            return count

        if force and count > 0:
            from sqlalchemy import delete
            await session.execute(delete(Product))
            await session.commit()

        inserted_count = 0
        for item in products_data:
            product = Product(
                id=item.get("id"),
                title=item["title"],
                description=item["description"],
                price=float(item["price"]),
                category=item["category"],
                brand=item.get("brand"),
                image_url=item["image_url"],
                rating=float(item.get("rating", 4.5)),
                rating_count=int(item.get("rating_count", 0)),
                tags=item.get("tags", []),
                specs=item.get("specs", {}),
            )
            session.add(product)
            inserted_count += 1

        await session.commit()
        print(f"[Seed] Successfully seeded {inserted_count} products into the database.")
        return inserted_count


if __name__ == "__main__":
    asyncio.run(seed_products())
