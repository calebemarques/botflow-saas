"""Conversations routes"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.all_models import Conversation, Message, Bot, Tenant, ConversationStatus
from app.services.auth_service import get_current_tenant

router = APIRouter()

@router.get("/")
async def list_conversations(
    bot_id: str | None = None,
    status: str | None = None,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    # Get all bot IDs for this tenant
    bots_result = await db.execute(select(Bot.id).where(Bot.tenant_id == tenant.id))
    bot_ids = [r for r in bots_result.scalars().all()]

    query = select(Conversation).where(Conversation.bot_id.in_(bot_ids))
    if bot_id:
        query = query.where(Conversation.bot_id == bot_id)
    if status:
        query = query.where(Conversation.status == ConversationStatus(status))

    result = await db.execute(query.order_by(Conversation.last_msg_at.desc()).limit(100))
    convs = result.scalars().all()
    return [{
        "id": c.id, "bot_id": c.bot_id, "contact_name": c.contact_name,
        "contact_phone": c.contact_phone, "status": c.status.value,
        "last_msg_at": c.last_msg_at.isoformat(), "started_at": c.started_at.isoformat(),
    } for c in convs]

@router.get("/{conv_id}/messages")
async def get_messages(conv_id: str, tenant: Tenant = Depends(get_current_tenant), db: AsyncSession = Depends(get_db)):
    # Verify ownership
    result = await db.execute(select(Conversation).where(Conversation.id == conv_id))
    conv = result.scalar_one_or_none()
    if not conv: raise HTTPException(404, "Conversa não encontrada.")

    msgs = await db.execute(select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at))
    return [{"id": m.id, "role": m.role.value, "content": m.content, "created_at": m.created_at.isoformat()} for m in msgs.scalars().all()]

@router.post("/{conv_id}/transfer-to-human")
async def transfer_to_human(conv_id: str, tenant: Tenant = Depends(get_current_tenant), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Conversation).where(Conversation.id == conv_id))
    conv = result.scalar_one_or_none()
    if not conv: raise HTTPException(404)
    conv.status = ConversationStatus.HUMAN
    await db.commit()
    return {"status": "transferred"}
