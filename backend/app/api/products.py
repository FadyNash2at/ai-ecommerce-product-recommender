import math
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Header, status
from sqlalchemy import select, func, distinct, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Product, Interaction
from app.schemas import PaginatedProductsResponse, ProductOut

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("/categories", response_model=List[str])
async def get_categories(db: AsyncSession = Depends(get_db)):
    """Retrieve all unique product categories."""
    stmt = select(Product.category).distinct().order_by(Product.category)
    result = await db.execute(stmt)
    categories = [row[0] for row in result.all() if row[0]]
    return categories


@router.get("", response_model=PaginatedProductsResponse)
async def list_products(
    category: Optional[str] = Query(None, description="Filter by category name"),
    search: Optional[str] = Query(None, description="Search in title or description"),
    sort_by: Optional[str] = Query("popular", description="popular, price_asc, price_desc, rating"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(12, ge=1, le=50, description="Items per page"),
    session_id: Optional[str] = Query(None, description="Active session ID to map liked status"),
    x_session_id: Optional[str] = Header(None, alias="X-Session-ID"),
    db: AsyncSession = Depends(get_db),
):
    """
    List products with pagination, search, category filter, and session like status.
    """
    active_session_id = session_id or x_session_id

    # Base query for products
    query = select(Product)
    count_query = select(func.count(Product.id))

    if category and category.lower() != "all":
        query = query.where(func.lower(Product.category) == category.lower())
        count_query = count_query.where(func.lower(Product.category) == category.lower())

    if search:
        search_term = f"%{search.strip().lower()}%"
        search_filter = or_(
            func.lower(Product.title).like(search_term),
            func.lower(Product.description).like(search_term),
        )
        query = query.where(search_filter)
        count_query = count_query.where(search_filter)

    # Sorting
    if sort_by == "price_asc":
        query = query.order_by(Product.price.asc())
    elif sort_by == "price_desc":
        query = query.order_by(Product.price.desc())
    elif sort_by == "rating":
        query = query.order_by(Product.rating.desc(), Product.rating_count.desc())
    else:  # "popular" default
        query = query.order_by(Product.rating_count.desc(), Product.id.asc())

    # Count total
    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    # Pagination
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size)

    result = await db.execute(query)
    products = result.scalars().all()

    # Fetch interactions for active session if provided
    liked_map = {}
    rating_map = {}
    if active_session_id:
        product_ids = [p.id for p in products]
        if product_ids:
            inter_stmt = select(Interaction).where(
                Interaction.session_id == active_session_id,
                Interaction.product_id.in_(product_ids),
            )
            inter_res = await db.execute(inter_stmt)
            for inter in inter_res.scalars().all():
                liked_map[inter.product_id] = inter.is_liked
                rating_map[inter.product_id] = inter.rating

    items = []
    for p in products:
        p_dict = ProductOut.model_validate(p)
        p_dict.is_liked = liked_map.get(p.id, False)
        p_dict.user_rating = rating_map.get(p.id, None)
        items.append(p_dict)

    # All available categories for UI filter tabs
    cat_stmt = select(Product.category).distinct().order_by(Product.category)
    cat_res = await db.execute(cat_stmt)
    all_categories = [row[0] for row in cat_res.all() if row[0]]

    return PaginatedProductsResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
        categories=all_categories,
    )


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: int,
    session_id: Optional[str] = Query(None),
    x_session_id: Optional[str] = Header(None, alias="X-Session-ID"),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve details for a single product."""
    active_session_id = session_id or x_session_id
    stmt = select(Product).where(Product.id == product_id)
    result = await db.execute(stmt)
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with id {product_id} not found",
        )

    out = ProductOut.model_validate(product)
    if active_session_id:
        inter_stmt = select(Interaction).where(
            Interaction.session_id == active_session_id,
            Interaction.product_id == product_id,
        )
        inter_res = await db.execute(inter_stmt)
        interaction = inter_res.scalar_one_or_none()
        if interaction:
            out.is_liked = interaction.is_liked
            out.user_rating = interaction.rating

    return out
