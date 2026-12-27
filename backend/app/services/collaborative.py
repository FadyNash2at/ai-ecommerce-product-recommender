from typing import List, Dict, Any, Optional, Set
from sqlalchemy import select, or_, and_, func, distinct, desc
from sqlalchemy.orm import aliased
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Interaction, Product


def is_positive(model=Interaction):
    """Expression identifying positive interactions: liked or rated >= 4."""
    return or_(
        model.is_liked == True,
        and_(model.rating.isnot(None), model.rating >= 4),
    )


async def co_liked_products(
    db: AsyncSession,
    seed_product_ids: List[int],
    exclude_session_id: Optional[str],
    exclude_product_ids: Set[int],
    limit: int = 15,
) -> List[Dict[str, Any]]:
    """
    Find candidate products that were positively interacted with by peer sessions
    who also positively interacted with any of the seed products.

    Returns a list of dicts:
    [
        {
            "product_id": int,
            "also_liked_by": int,
            "because_you_liked": List[int]  # up to 3 seed IDs with highest co-occurrence
        },
        ...
    ]
    """
    if not seed_product_ids:
        return []

    all_exclude_ids = set(seed_product_ids) | set(exclude_product_ids)

    # 1. Peer sessions: sessions with positive interaction on any seed product, excluding exclude_session_id
    peer_subq = (
        select(Interaction.session_id)
        .where(
            Interaction.product_id.in_(seed_product_ids),
            is_positive(Interaction),
        )
    )
    if exclude_session_id:
        peer_subq = peer_subq.where(Interaction.session_id != exclude_session_id)
    peer_subq = peer_subq.distinct().subquery()

    # 2. Candidates: products positively interacted with by peer sessions, not in exclude sets
    cand_stmt = (
        select(
            Interaction.product_id,
            func.count(distinct(Interaction.session_id)).label("also_liked_by"),
            Product.rating,
            Product.id,
        )
        .join(Product, Interaction.product_id == Product.id)
        .where(
            Interaction.session_id.in_(select(peer_subq)),
            is_positive(Interaction),
        )
    )
    if all_exclude_ids:
        cand_stmt = cand_stmt.where(Interaction.product_id.not_in(all_exclude_ids))

    cand_stmt = (
        cand_stmt.group_by(Interaction.product_id, Product.rating, Product.id)
        .order_by(desc("also_liked_by"), desc(Product.rating), Product.id)
        .limit(limit)
    )

    cand_res = await db.execute(cand_stmt)
    cand_rows = cand_res.all()

    if not cand_rows:
        return []

    top_cand_ids = [r[0] for r in cand_rows]

    # 3. Determine because_you_liked (seed product IDs ordered by co-occurrence count desc, max 3)
    because_map: Dict[int, List[int]] = {cid: [] for cid in top_cand_ids}
    if len(seed_product_ids) == 1:
        single_seed = seed_product_ids[0]
        for cid in top_cand_ids:
            because_map[cid] = [single_seed]
    else:
        I_seed = aliased(Interaction)
        I_cand = aliased(Interaction)

        co_stmt = (
            select(
                I_cand.product_id.label("cand_id"),
                I_seed.product_id.label("seed_id"),
                func.count(distinct(I_seed.session_id)).label("co_count"),
            )
            .where(
                I_seed.session_id == I_cand.session_id,
                I_seed.product_id.in_(seed_product_ids),
                is_positive(I_seed),
                I_cand.product_id.in_(top_cand_ids),
                is_positive(I_cand),
            )
        )
        if exclude_session_id:
            co_stmt = co_stmt.where(I_seed.session_id != exclude_session_id)

        co_stmt = (
            co_stmt.group_by(I_cand.product_id, I_seed.product_id)
            .order_by(I_cand.product_id, desc("co_count"))
        )
        co_res = await db.execute(co_stmt)
        for row in co_res.all():
            cand_id = row[0]
            seed_id = row[1]
            if len(because_map[cand_id]) < 3:
                because_map[cand_id].append(seed_id)

    results = []
    for r in cand_rows:
        pid = r[0]
        also_liked_by = int(r[1])
        results.append(
            {
                "product_id": pid,
                "also_liked_by": also_liked_by,
                "because_you_liked": because_map.get(pid, [])[:3],
            }
        )

    return results


async def also_liked_for_product(
    db: AsyncSession,
    product_id: int,
    exclude_session_id: Optional[str] = None,
    limit: int = 4,
) -> List[Dict[str, Any]]:
    """
    Get products frequently co-liked with a given product.
    """
    return await co_liked_products(
        db=db,
        seed_product_ids=[product_id],
        exclude_session_id=exclude_session_id,
        exclude_product_ids=set(),
        limit=limit,
    )
