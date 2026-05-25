"""Analytics routes"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.db.database import get_db
from app.models.all_models import Bot, Conversation, Message, Tenant, ConversationStatus
from app.services.auth_service import get_current_tenant

router = APIRouter()

@router.get("/overview")
async def overview(tenant: Tenant = Depends(get_current_tenant), db: AsyncSession = Depends(get_db)):
    bot_ids_result = await db.execute(select(Bot.id).where(Bot.tenant_id == tenant.id))
    bot_ids = list(bot_ids_result.scalars().all())

    total_convs = (await db.execute(
        select(func.count()).select_from(Conversation).where(Conversation.bot_id.in_(bot_ids))
    )).scalar()

    bot_convs = (await db.execute(
        select(func.count()).select_from(Conversation).where(
            Conversation.bot_id.in_(bot_ids),
            Conversation.status == ConversationStatus.BOT,
        )
    )).scalar()

    total_msgs = (await db.execute(
        select(func.count()).select_from(Message).join(Conversation).where(
            Conversation.bot_id.in_(bot_ids)
        )
    )).scalar()

    resolution_rate = round((bot_convs / total_convs * 100), 1) if total_convs else 0

    return {
        "total_conversations": total_convs,
        "bot_resolution_rate": resolution_rate,
        "total_messages": total_msgs,
        "active_bots": len(bot_ids),
        "msgs_this_month": tenant.msgs_this_month,
        "msgs_limit": tenant.msgs_limit,
    }
