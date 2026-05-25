"""
Billing routes — Stripe Checkout + Customer Portal.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.all_models import Tenant, PlanTier
from app.services.auth_service import get_current_tenant
from app.services.billing.billing_service import billing_service, PLAN_LIMITS

router = APIRouter()


class CheckoutRequest(BaseModel):
    plan: PlanTier
    success_url: str
    cancel_url: str


class PortalRequest(BaseModel):
    return_url: str


@router.get("/plans")
async def get_plans():
    """Public endpoint — returns plan info for pricing page."""
    return {
        "starter": {
            "name": "Starter",
            "price_brl": 97,
            "bots": 1,
            "msgs_per_month": 2000,
            "features": [
                "1 bot (WhatsApp ou Telegram)",
                "2.000 mensagens/mês",
                "Fluxos visuais",
                "Suporte por email",
            ],
        },
        "pro": {
            "name": "Pro",
            "price_brl": 297,
            "bots": 5,
            "msgs_per_month": 10000,
            "features": [
                "5 bots (qualquer canal)",
                "10.000 mensagens/mês",
                "IA integrada (Llama 3.3)",
                "Analytics avançado",
                "Suporte prioritário",
            ],
        },
        "business": {
            "name": "Business",
            "price_brl": 697,
            "bots": 99,
            "msgs_per_month": 50000,
            "features": [
                "Bots ilimitados",
                "50.000 mensagens/mês",
                "IA avançada (Claude)",
                "Whitelabel completo",
                "API REST completa",
                "Suporte dedicado",
            ],
        },
    }


@router.post("/checkout")
async def create_checkout(
    body: CheckoutRequest,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    url = await billing_service.create_checkout_session(
        tenant=tenant,
        plan=body.plan,
        success_url=body.success_url,
        cancel_url=body.cancel_url,
    )
    await db.commit()
    return {"checkout_url": url}


@router.post("/portal")
async def create_portal(
    body: PortalRequest,
    tenant: Tenant = Depends(get_current_tenant),
):
    if not tenant.stripe_customer_id:
        raise HTTPException(status_code=400, detail="Nenhuma assinatura encontrada.")
    url = await billing_service.create_portal_session(tenant, body.return_url)
    return {"portal_url": url}


@router.get("/status")
async def billing_status(tenant: Tenant = Depends(get_current_tenant)):
    return {
        "plan": tenant.plan.value,
        "subscription_active": tenant.subscription_active,
        "trial_ends_at": tenant.trial_ends_at,
        "msgs_this_month": tenant.msgs_this_month,
        "msgs_limit": tenant.msgs_limit,
        "usage_pct": round((tenant.msgs_this_month / tenant.msgs_limit) * 100, 1) if tenant.msgs_limit else 0,
    }
