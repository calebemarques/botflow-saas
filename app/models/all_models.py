"""
Database models — all in one file for clarity.
Split into separate files as the project grows.
"""

import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    String, Text, Boolean, Integer, Float,
    DateTime, ForeignKey, JSON, Enum
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.db.database import Base


def gen_uuid():
    return str(uuid.uuid4())


# ── Enums ─────────────────────────────────────────────────────────────────────

class PlanTier(str, PyEnum):
    STARTER  = "starter"    # R$97/mês — 1 bot, 2k msgs
    PRO      = "pro"        # R$297/mês — 5 bots, 10k msgs
    BUSINESS = "business"   # R$697/mês — unlimited bots, 50k msgs


class BotChannel(str, PyEnum):
    WHATSAPP = "whatsapp"
    TELEGRAM = "telegram"
    INSTAGRAM = "instagram"


class BotStatus(str, PyEnum):
    ACTIVE   = "active"
    PAUSED   = "paused"
    DRAFT    = "draft"


class ConversationStatus(str, PyEnum):
    BOT      = "bot"
    HUMAN    = "human"
    CLOSED   = "closed"


class MessageRole(str, PyEnum):
    USER      = "user"
    ASSISTANT = "assistant"
    SYSTEM    = "system"


# ── Tenant (your customer = one company) ─────────────────────────────────────

class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str]         = mapped_column(String(36), primary_key=True, default=gen_uuid)
    name: Mapped[str]       = mapped_column(String(120))
    email: Mapped[str]      = mapped_column(String(200), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(200))
    company: Mapped[str]    = mapped_column(String(200), nullable=True)
    logo_url: Mapped[str]   = mapped_column(String(500), nullable=True)

    # Whitelabel customization
    brand_name: Mapped[str]    = mapped_column(String(100), default="BotFlow")
    brand_color: Mapped[str]   = mapped_column(String(20),  default="#1D9E75")
    custom_domain: Mapped[str] = mapped_column(String(200), nullable=True)

    # Billing
    plan: Mapped[PlanTier]         = mapped_column(Enum(PlanTier), default=PlanTier.STARTER)
    stripe_customer_id: Mapped[str] = mapped_column(String(100), nullable=True)
    stripe_subscription_id: Mapped[str] = mapped_column(String(100), nullable=True)
    subscription_active: Mapped[bool] = mapped_column(Boolean, default=False)
    trial_ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    # Usage
    msgs_this_month: Mapped[int] = mapped_column(Integer, default=0)
    msgs_limit: Mapped[int]      = mapped_column(Integer, default=2000)

    is_active: Mapped[bool]  = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    bots: Mapped[list["Bot"]] = relationship("Bot", back_populates="tenant", cascade="all, delete")


# ── Bot ───────────────────────────────────────────────────────────────────────

class Bot(Base):
    __tablename__ = "bots"

    id: Mapped[str]      = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str]    = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[str]  = mapped_column(String(500), nullable=True)

    channel: Mapped[BotChannel] = mapped_column(Enum(BotChannel))
    status: Mapped[BotStatus]   = mapped_column(Enum(BotStatus), default=BotStatus.DRAFT)

    # WhatsApp-specific
    wa_phone_number_id: Mapped[str]  = mapped_column(String(50), nullable=True)
    wa_access_token: Mapped[str]     = mapped_column(Text, nullable=True)  # encrypted in prod

    # Telegram-specific
    tg_bot_token: Mapped[str]  = mapped_column(String(200), nullable=True)
    tg_webhook_url: Mapped[str] = mapped_column(String(500), nullable=True)

    # AI configuration
    ai_provider: Mapped[str]       = mapped_column(String(30), default="groq")
    ai_model: Mapped[str]          = mapped_column(String(80), default="llama-3.3-70b-versatile")
    system_prompt: Mapped[str]     = mapped_column(Text, nullable=True)
    ai_enabled: Mapped[bool]       = mapped_column(Boolean, default=True)
    fallback_to_human: Mapped[bool] = mapped_column(Boolean, default=True)
    human_handoff_keyword: Mapped[str] = mapped_column(String(50), default="humano")

    # Flow config
    active_flow_id: Mapped[str] = mapped_column(String(36), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    tenant: Mapped["Tenant"]            = relationship("Tenant", back_populates="bots")
    conversations: Mapped[list["Conversation"]] = relationship("Conversation", back_populates="bot", cascade="all, delete")


# ── Flow ──────────────────────────────────────────────────────────────────────

class Flow(Base):
    """
    A flow is a decision tree stored as JSON.
    nodes: list of {id, type, content, options:[{label, next_id}]}
    """
    __tablename__ = "flows"

    id: Mapped[str]       = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str]     = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, nullable=True)
    nodes: Mapped[dict]   = mapped_column(JSON, default=dict)  # {start_node_id, nodes: [...]}
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ── Conversation ──────────────────────────────────────────────────────────────

class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str]       = mapped_column(String(36), primary_key=True, default=gen_uuid)
    bot_id: Mapped[str]   = mapped_column(ForeignKey("bots.id"), index=True)
    external_id: Mapped[str] = mapped_column(String(100), index=True)  # WA/TG user id
    contact_name: Mapped[str] = mapped_column(String(200), nullable=True)
    contact_phone: Mapped[str] = mapped_column(String(30),  nullable=True)

    status: Mapped[ConversationStatus] = mapped_column(Enum(ConversationStatus), default=ConversationStatus.BOT)
    current_node_id: Mapped[str]       = mapped_column(String(36), nullable=True)
    context: Mapped[dict]              = mapped_column(JSON, default=dict)  # variables collected

    started_at: Mapped[datetime]  = mapped_column(DateTime, default=datetime.utcnow)
    last_msg_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    closed_at: Mapped[datetime]   = mapped_column(DateTime, nullable=True)

    bot: Mapped["Bot"]             = relationship("Bot", back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship("Message", back_populates="conversation", cascade="all, delete")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str]              = mapped_column(String(36), primary_key=True, default=gen_uuid)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[MessageRole]    = mapped_column(Enum(MessageRole))
    content: Mapped[str]         = mapped_column(Text)
    media_url: Mapped[str]       = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="messages")


# ── Billing (Stripe events log) ───────────────────────────────────────────────

class BillingEvent(Base):
    __tablename__ = "billing_events"

    id: Mapped[str]        = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    stripe_event_id: Mapped[str] = mapped_column(String(100), unique=True)
    event_type: Mapped[str]      = mapped_column(String(80))
    amount: Mapped[float]        = mapped_column(Float, nullable=True)
    currency: Mapped[str]        = mapped_column(String(10), nullable=True)
    payload: Mapped[dict]        = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
