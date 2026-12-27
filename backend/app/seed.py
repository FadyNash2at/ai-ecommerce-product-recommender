import json
import asyncio
import random
import uuid
from pathlib import Path
from typing import Optional
from sqlalchemy import select, func, delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.db_utils import get_insert
from app.models import Product, Session, Interaction

MOCK_PRODUCTS_PATH = Path(__file__).parent / "mock_products.json"
SYNTHETIC_PERSONAS_PATH = Path(__file__).parent / "synthetic_personas.json"
SYNTHETIC_NAMESPACE = uuid.UUID("e8f3b2a1-4c5d-4e6f-8a9b-0c1d2e3f4a5b")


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


async def _seed_synthetic_users_impl(session: AsyncSession, personas_data: list) -> int:
    dialect_name = session.bind.dialect.name
    insert_fn = get_insert(dialect_name)

    # Fetch all existing products from the database
    prod_stmt = select(Product)
    prod_res = await session.execute(prod_stmt)
    products = prod_res.scalars().all()
    if not products:
        print("[Seed] No products found in database; skipping synthetic user seeding.")
        return 0

    # Count existing synthetic sessions and interactions before seeding
    count_sess_stmt = select(func.count(Session.id)).where(Session.is_synthetic == True)
    sessions_before = (await session.execute(count_sess_stmt)).scalar_one()

    count_inter_stmt = (
        select(func.count(Interaction.id))
        .join(Session, Interaction.session_id == Session.id)
        .where(Session.is_synthetic == True)
    )
    interactions_before = (await session.execute(count_inter_stmt)).scalar_one()

    session_rows = []
    interaction_rows = []

    for p_idx, persona in enumerate(personas_data):
        rng = random.Random(42 + p_idx)
        p_cats = set(persona["primary_categories"])
        s_cats = set(persona["secondary_categories"])
        p_tags = set(persona.get("primary_tags", []))

        # Score products: primary category (+3), secondary category (+1), each primary tag (+1)
        scored_products = []
        for p in products:
            score = 0
            if p.category in p_cats:
                score += 3
            if p.category in s_cats:
                score += 1
            p_prod_tags = set(p.tags or [])
            score += len(p_prod_tags & p_tags)
            scored_products.append((p.id, p.category, score))

        primary_candidates = [item for item in scored_products if item[1] in p_cats]
        secondary_candidates = [item for item in scored_products if item[1] in s_cats]
        other_candidates = [item for item in scored_products if item[1] not in p_cats and item[1] not in s_cats]

        for u_idx in range(persona.get("users", 3)):
            session_id = str(uuid.uuid5(SYNTHETIC_NAMESPACE, f"{persona['key']}-{u_idx}"))
            session_rows.append({"id": session_id, "is_synthetic": True})

            target_likes = rng.randint(4, 6)
            num_sec = (
                rng.choice([1, 2])
                if len(secondary_candidates) >= 2
                else (1 if secondary_candidates else 0)
            )
            num_pri = max(target_likes - num_sec, 1)

            # Weighted sampling for primary category products without replacement
            avail_pri = list(primary_candidates)
            avail_pri_weights = [max(item[2], 1) for item in avail_pri]
            chosen_pri = []
            while len(chosen_pri) < num_pri and avail_pri:
                pick = rng.choices(avail_pri, weights=avail_pri_weights, k=1)[0]
                pick_idx = avail_pri.index(pick)
                chosen_pri.append(pick[0])
                avail_pri.pop(pick_idx)
                avail_pri_weights.pop(pick_idx)

            # Weighted sampling for secondary category products without replacement
            avail_sec = list(secondary_candidates)
            avail_sec_weights = [max(item[2], 1) for item in avail_sec]
            chosen_sec = []
            while len(chosen_sec) < num_sec and avail_sec:
                pick = rng.choices(avail_sec, weights=avail_sec_weights, k=1)[0]
                pick_idx = avail_sec.index(pick)
                chosen_sec.append(pick[0])
                avail_sec.pop(pick_idx)
                avail_sec_weights.pop(pick_idx)

            liked_ids = chosen_pri + chosen_sec
            for pid in liked_ids:
                rating = rng.choice([4, 5]) if rng.random() < 0.5 else None
                interaction_rows.append(
                    {
                        "session_id": session_id,
                        "product_id": pid,
                        "is_liked": True,
                        "rating": rating,
                    }
                )

            # With probability 0.4, add one dislike from outside categories
            if rng.random() < 0.4 and other_candidates:
                dislike_pick = rng.choice(other_candidates)[0]
                if dislike_pick not in liked_ids:
                    interaction_rows.append(
                        {
                            "session_id": session_id,
                            "product_id": dislike_pick,
                            "is_liked": False,
                            "rating": rng.choice([1, 2]),
                        }
                    )

    if session_rows:
        sess_stmt = insert_fn(Session).values(session_rows).on_conflict_do_nothing(index_elements=["id"])
        await session.execute(sess_stmt)

    if interaction_rows:
        inter_stmt = (
            insert_fn(Interaction)
            .values(interaction_rows)
            .on_conflict_do_nothing(index_elements=["session_id", "product_id"])
        )
        await session.execute(inter_stmt)

    await session.commit()

    sessions_after = (await session.execute(count_sess_stmt)).scalar_one()
    interactions_after = (await session.execute(count_inter_stmt)).scalar_one()

    x_inserted = sessions_after - sessions_before
    y_inserted = interactions_after - interactions_before

    print(
        f"[Seed] Synthetic users: {x_inserted} sessions, {y_inserted} interactions inserted ({sessions_before} already present)"
    )
    return sessions_after


async def seed_synthetic_users(session: Optional[AsyncSession] = None) -> int:
    """
    Seed deterministic synthetic user personas and interactions for collaborative filtering.
    """
    if not SYNTHETIC_PERSONAS_PATH.exists():
        print(f"[Seed Error] Cannot find {SYNTHETIC_PERSONAS_PATH}")
        return 0

    with open(SYNTHETIC_PERSONAS_PATH, "r", encoding="utf-8") as f:
        personas_data = json.load(f)

    if session is not None:
        res = await _seed_synthetic_users_impl(session, personas_data)
        await sync_products_id_sequence(session)
        return res
    else:
        async with AsyncSessionLocal() as db_session:
            res = await _seed_synthetic_users_impl(db_session, personas_data)
            await sync_products_id_sequence(db_session)
            return res


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Seed database with mock products and synthetic personas.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-seed by deleting all products (wipes all user interactions via CASCADE).",
    )
    parser.add_argument(
        "--synthetic-only",
        action="store_true",
        help="Seed only synthetic user personas and interactions.",
    )
    args = parser.parse_args()

    async def main():
        if args.synthetic_only:
            await seed_synthetic_users()
        else:
            await seed_products(force=args.force)
            if settings.SEED_SYNTHETIC_USERS:
                await seed_synthetic_users()

    asyncio.run(main())
