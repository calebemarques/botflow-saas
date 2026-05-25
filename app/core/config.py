"""
Core configuration — reads from environment variables / .env
"""

from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # ── App ───────────────────────────────────────────────────────────────────
    APP_NAME: str = "BotFlow"
    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    ALGORITHM: str = "HS256"
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "https://yourdomain.com"]

    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://botflow:botflow@localhost:5432/botflow"
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── WhatsApp (Meta Cloud API) ─────────────────────────────────────────────
    # Each tenant stores their own token in the DB.
    # These are the platform defaults / fallback for verification.
    WA_VERIFY_TOKEN: str = "botflow_verify_token"
    WA_API_VERSION: str = "v19.0"
    WA_BASE_URL: str = "https://graph.facebook.com"

    # ── Telegram ──────────────────────────────────────────────────────────────
    # Webhooks registered per-bot. No global token needed.

    # ── AI ────────────────────────────────────────────────────────────────────
    GROQ_API_KEY: str = ""           # Groq (Llama 3.3-70b) — fast & cheap
    ANTHROPIC_API_KEY: str = ""      # Claude — fallback / premium plans
    AI_DEFAULT_PROVIDER: str = "groq"

    # ── Billing (Stripe) ──────────────────────────────────────────────────────
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRICE_STARTER: str = ""   # price_xxx
    STRIPE_PRICE_PRO: str = ""
    STRIPE_PRICE_BUSINESS: str = ""

    # ── Email (Resend) ─────────────────────────────────────────────────────────
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "noreply@yourdomain.com"

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
