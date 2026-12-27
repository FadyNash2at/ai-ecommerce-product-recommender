import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import settings
from app.database import AsyncSessionLocal
from app.seed import seed_products, seed_synthetic_users
from app.api.products import router as products_router
from app.api.interactions import router as interactions_router
from app.api.session import router as session_router
from app.api.recommendations import router as recommendations_router

logger = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifecycle events:
    - Seed product catalog if empty
    - Seed synthetic personas if enabled
    """
    print("[Startup] Verifying product catalog seeding...")
    await seed_products(force=False)
    if settings.SEED_SYNTHETIC_USERS:
        await seed_synthetic_users()
    yield
    print("[Shutdown] Application stopping...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Full-stack AI E-commerce Product Recommender backend powered by FastAPI & Google Gemini Studio.",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """
    Catch-all exception handler for unexpected errors.
    Logs full server-side traceback and returns a sanitized 500 response.
    Never leaks stack traces, SQL, or secrets to the client.
    """
    logger.exception(
        "Unhandled server error processing %s %s: %s",
        request.method,
        request.url.path,
        exc,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )

# Configure Cross-Origin Resource Sharing (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS if isinstance(settings.CORS_ORIGINS, list) else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers under /api prefix
app.include_router(products_router, prefix=settings.API_PREFIX)
app.include_router(interactions_router, prefix=settings.API_PREFIX)
app.include_router(session_router, prefix=settings.API_PREFIX)
app.include_router(recommendations_router, prefix=settings.API_PREFIX)

# Serve product image assets
STATIC_PRODUCTS_DIR = Path(__file__).parent / "static" / "products"
if STATIC_PRODUCTS_DIR.exists():
    app.mount("/products", StaticFiles(directory=STATIC_PRODUCTS_DIR), name="products")


@app.get("/", tags=["System"])
async def root():
    return {
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "docs": "/docs",
        "status": "operational",
    }


async def _perform_health_check():
    db_ok = False
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT 1"))
            if result.scalar() == 1:
                db_ok = True
    except Exception:
        db_ok = False

    if not db_ok:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "database": "error",
            },
        )

    return {
        "status": "healthy",
        "database": "ok",
        "gemini_configured": bool(settings.GEMINI_API_KEY.strip()) if settings.GEMINI_API_KEY else False,
        "model": settings.GEMINI_MODEL,
    }


@app.get("/health", tags=["System"])
async def health_check():
    return await _perform_health_check()


@app.get("/api/health", tags=["System"])
async def api_health_check():
    return await _perform_health_check()
