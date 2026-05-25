"""
Webhook endpoints.

/webhooks/whatsapp/{bot_id}  — Meta Cloud API (GET verify + POST messages)
/webhooks/telegram/{bot_id}  — Telegram Bot API (POST)
/webhooks/stripe             — Stripe events
"""

from fastapi import APIRouter, Request, Response, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_db
from app.models.all_models import Bot, BotChannel, BotStatus, Tenant
from app.services.channels.whatsapp_service import WhatsAppService
from app.services.channels.telegram_service import TelegramService
from app.services.bot_engine import BotEngine
from app.services.billing.billing_service import billing_service
from app.core.config import settings

router = APIRouter()


# ── WhatsApp ──────────────────────────────────────────────────────────────────

@router.get("/whatsapp/{bot_id}")
async def wa_verify(bot_id: str, request: Request):
    """Meta webhook verification challenge."""
    params      = request.query_params
    mode        = params.get("hub.mode")
    token       = params.get("hub.verify_token")
    challenge   = params.get("hub.challenge")

    if mode == "subscribe" and token == settings.WA_VERIFY_TOKEN:
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/whatsapp/{bot_id}")
async def wa_inbound(bot_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Receive inbound WhatsApp messages."""
    body = await request.json()

    # Load bot
    result = await db.execute(
        select(Bot).where(Bot.id == bot_id, Bot.status == BotStatus.ACTIVE)
    )
    bot = result.scalar_one_or_none()
    if not bot:
        return {"status": "bot_not_found"}

    # Check tenant message limit
    tenant_result = await db.execute(select(Tenant).where(Tenant.id == bot.tenant_id))
    tenant = tenant_result.scalar_one_or_none()
    if tenant and not await billing_service.check_message_limit(tenant, db):
        wa = WhatsAppService(bot.wa_phone_number_id, bot.wa_access_token)
        inbound = WhatsAppService.parse_inbound(body)
        if inbound:
            await wa.send_text(inbound["from"],
                "⚠️ Limite de mensagens do plano atingido. Por favor, tente novamente amanhã.")
        return {"status": "limit_reached"}

    inbound = WhatsAppService.parse_inbound(body)
    if not inbound:
        return {"status": "no_message"}

    # Mark as read
    wa = WhatsAppService(bot.wa_phone_number_id, bot.wa_access_token)
    await wa.mark_as_read(inbound["message_id"])

    engine = BotEngine(db)
    await engine.handle_whatsapp(bot, inbound)
    return {"status": "ok"}


# ── Telegram ──────────────────────────────────────────────────────────────────

@router.post("/telegram/{bot_id}")
async def tg_inbound(bot_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Receive inbound Telegram updates."""
    update = await request.json()

    result = await db.execute(
        select(Bot).where(Bot.id == bot_id, Bot.status == BotStatus.ACTIVE)
    )
    bot = result.scalar_one_or_none()
    if not bot:
        return {"status": "bot_not_found"}

    # Check tenant message limit
    tenant_result = await db.execute(select(Tenant).where(Tenant.id == bot.tenant_id))
    tenant = tenant_result.scalar_one_or_none()
    if tenant and not await billing_service.check_message_limit(tenant, db):
        inbound = TelegramService.parse_inbound(update)
        if inbound:
            tg = TelegramService(bot.tg_bot_token)
            await tg.send_text(inbound["chat_id"],
                "⚠️ Limite de mensagens do plano atingido. Por favor, tente novamente amanhã.")
        return {"status": "limit_reached"}

    inbound = TelegramService.parse_inbound(update)
    if not inbound:
        return {"status": "no_message"}

    # Answer callback queries immediately
    if inbound.get("callback_query_id"):
        tg = TelegramService(bot.tg_bot_token)
        await tg.answer_callback_query(inbound["callback_query_id"])

    engine = BotEngine(db)
    await engine.handle_telegram(bot, inbound)
    return {"status": "ok"}


# ── Stripe ────────────────────────────────────────────────────────────────────

@router.post("/stripe")
async def stripe_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    """Stripe webhook for subscription lifecycle events."""
    payload    = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    result     = await billing_service.handle_webhook(payload, sig_header, db)
    return result
