from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import APP_TITLE, APP_VERSION, CORS_ORIGINS
from app.database import init_db
from app.routers import (
    audit_logs,
    businesses,
    cart,
    customers,
    email,
    inventory,
    orders,
    products,
    promo_codes,
    returns,
    settings,
    wishlist,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
    description="FastAPI + SQLite backend API for Limetree (Riyaa Trends, Glow Home, Earkart).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["Root"])
def root() -> dict[str, object]:
    return {
        "service": APP_TITLE,
        "version": APP_VERSION,
        "status": "ok",
        "docs": "/docs",
        "redoc": "/redoc",
        "health": "/health",
        "endpoints": [
            "/api/businesses",
            "/api/products",
            "/api/customers",
            "/api/promo-codes",
            "/api/cart",
            "/api/wishlist",
            "/api/orders",
            "/api/returns",
            "/api/inventory/batches",
            "/api/inventory/valuation",
            "/api/settings",
            "/api/audit-logs",
            "/api/email/send",
            "/api/email/otp/send",
            "/api/email/otp/verify",
            "/api/email/logs",
            "/api/email/templates",
        ],
    }


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": APP_TITLE, "version": APP_VERSION}


API_PREFIX = "/api"
app.include_router(businesses.router, prefix=API_PREFIX)
app.include_router(products.router, prefix=API_PREFIX)
app.include_router(customers.router, prefix=API_PREFIX)
app.include_router(promo_codes.router, prefix=API_PREFIX)
app.include_router(cart.router, prefix=API_PREFIX)
app.include_router(wishlist.router, prefix=API_PREFIX)
app.include_router(orders.router, prefix=API_PREFIX)
app.include_router(returns.router, prefix=API_PREFIX)
app.include_router(inventory.router, prefix=API_PREFIX)
app.include_router(settings.router, prefix=API_PREFIX)
app.include_router(audit_logs.router, prefix=API_PREFIX)
app.include_router(email.router, prefix=API_PREFIX)
