"""
Bots routes — CRUD + channel activation.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.db.database import get_db
from app.models.all_models import Bot, BotChannel, BotStatus, Tenant, Conversation
from app.services.auth_service import get_current_tenant, require_active_subscription
from app.services.channels.telegram_service import TelegramService
from app.services.billing.billing_service import PLAN_LIMITS
from app.core.config import settings

router = APIRouter()


class BotCreate(BaseModel):
    name: str
    channel: BotChannel
    description: Optional[str] = None
    system_prompt: Optional[str] = None
    wa_phone_number_id: Optional[str] = None
    wa_access_token: Optional[str] = None
    tg_bot_token: Optional[str] = None
    ai_enabled: bool = True
    fallback_to_human: bool = True


class BotUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    system_prompt: Optional[str] = None
    status: Optional[BotStatus] = None
    ai_enabled: Optional[bool] = None
    fallback_to_human: Optional[bool] = None
    active_flow_id: Optional[str] = None
    wa_phone_number_id: Optional[str] = None
    wa_access_token: Optional[str] = None
    tg_bot_token: Optional[str] = None


@router.get("/")
async def list_bots(
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Bot).where(Bot.tenant_id == tenant.id))
    bots = result.scalars().all()
    return [_bot_dict(b) for b in bots]


@router.post("/", status_code=201)
async def create_bot(
    body: BotCreate,
    tenant: Tenant = Depends(require_active_subscription),
    db: AsyncSession = Depends(get_db),
):
    # Enforce plan bot limit
    count_result = await db.execute(
        select(func.count()).select_from(Bot).where(Bot.tenant_id == tenant.id)
    )
    bot_count = count_result.scalar()
    max_bots = PLAN_LIMITS[tenant.plan]["bots"]
    if bot_count >= max_bots:
        raise HTTPException(
            status_code=402,
            detail=f"Seu plano permite no máximo {max_bots} bot(s). Faça upgrade para continuar."
        )

    bot = Bot(
        tenant_id=tenant.id,
        name=body.name,
        channel=body.channel,
        description=body.description,
        system_prompt=body.system_prompt,
        wa_phone_number_id=body.wa_phone_number_id,
        wa_access_token=body.wa_access_token,
        tg_bot_token=body.tg_bot_token,
        ai_enabled=body.ai_enabled,
        fallback_to_human=body.fallback_to_human,
        status=BotStatus.DRAFT,
    )
    db.add(bot)
    await db.commit()
    await db.refresh(bot)
    return _bot_dict(bot)


@router.get("/{bot_id}")
async def get_bot(
    bot_id: str,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    bot = await _get_bot(bot_id, tenant.id, db)
    return _bot_dict(bot)


@router.patch("/{bot_id}")
async def update_bot(
    bot_id: str,
    body: BotUpdate,
    tenant: Tenant = Depends(require_active_subscription),
    db: AsyncSession = Depends(get_db),
):
    bot = await _get_bot(bot_id, tenant.id, db)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(bot, field, value)
    await db.commit()
    await db.refresh(bot)
    return _bot_dict(bot)


@router.delete("/{bot_id}", status_code=204)
async def delete_bot(
    bot_id: str,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    bot = await _get_bot(bot_id, tenant.id, db)
    await db.delete(bot)
    await db.commit()


@router.post("/{bot_id}/activate")
async def activate_bot(
    bot_id: str,
    tenant: Tenant = Depends(require_active_subscription),
    db: AsyncSession = Depends(get_db),
):
    """Activates a bot and registers the Telegram webhook if needed."""
    bot = await _get_bot(bot_id, tenant.id, db)

    if bot.channel == BotChannel.TELEGRAM and bot.tg_bot_token:
        webhook_url = f"https://yourdomain.com/webhooks/telegram/{bot.id}"
        tg = TelegramService(bot.tg_bot_token)
        result = await tg.set_webhook(webhook_url)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail="Erro ao registrar webhook do Telegram.")
        bot.tg_webhook_url = webhook_url

    bot.status = BotStatus.ACTIVE
    await db.commit()
    return {"status": "active", "bot_id": bot.id}


@router.get("/{bot_id}/stats")
async def bot_stats(
    bot_id: str,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    bot = await _get_bot(bot_id, tenant.id, db)
    total_convs = await db.execute(
        select(func.count()).select_from(Conversation).where(Conversation.bot_id == bot.id)
    )
    return {
        "bot_id": bot.id,
        "total_conversations": total_convs.scalar(),
        "status": bot.status.value,
        "channel": bot.channel.value,
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _get_bot(bot_id: str, tenant_id: str, db: AsyncSession) -> Bot:
    result = await db.execute(
        select(Bot).where(Bot.id == bot_id, Bot.tenant_id == tenant_id)
    )
    bot = result.scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot não encontrado.")
    return bot


def _bot_dict(b: Bot) -> dict:
    return {
        "id": b.id,
        "name": b.name,
        "channel": b.channel.value,
        "status": b.status.value,
        "description": b.description,
        "ai_enabled": b.ai_enabled,
        "fallback_to_human": b.fallback_to_human,
        "active_flow_id": b.active_flow_id,
        "created_at": b.created_at.isoformat(),
    }
