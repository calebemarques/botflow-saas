"""
BotFlow SaaS — Multi-tenant WhatsApp + Telegram chatbot platform
Entry point
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.core.config import settings
from app.db.database import init_db
from app.api.routes import (
    auth, tenants, bots, webhooks,
    billing, flows, conversations, analytics
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="BotFlow SaaS API",
    description="Multi-tenant WhatsApp + Telegram chatbot platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routes ────────────────────────────────────────────────────────────────────
app.include_router(auth.router,          prefix="/api/auth",          tags=["Auth"])
app.include_router(tenants.router,       prefix="/api/tenants",       tags=["Tenants"])
app.include_router(bots.router,          prefix="/api/bots",          tags=["Bots"])
app.include_router(flows.router,         prefix="/api/flows",         tags=["Flows"])
app.include_router(conversations.router, prefix="/api/conversations",  tags=["Conversations"])
app.include_router(analytics.router,     prefix="/api/analytics",     tags=["Analytics"])
app.include_router(billing.router,       prefix="/api/billing",       tags=["Billing"])
app.include_router(webhooks.router,      prefix="/webhooks",          tags=["Webhooks"])


@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}
