"""
Billing service — Stripe integration.

Handles:
- Creating Stripe Checkout sessions
- Customer portal (manage subscription)
- Webhook event processing
- Enforcing plan limits
"""

import stripe
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.models.all_models import Tenant, PlanTier, BillingEvent

stripe.api_key = settings.STRIPE_SECRET_KEY

PLAN_LIMITS = {
    PlanTier.STARTER:  {"bots": 1,  "msgs": 2_000,   "price_id": settings.STRIPE_PRICE_STARTER},
    PlanTier.PRO:      {"bots": 5,  "msgs": 10_000,  "price_id": settings.STRIPE_PRICE_PRO},
    PlanTier.BUSINESS: {"bots": 99, "msgs": 50_000,  "price_id": settings.STRIPE_PRICE_BUSINESS},
}


class BillingService:

    async def create_checkout_session(
        self,
        tenant: Tenant,
        plan: PlanTier,
        success_url: str,
        cancel_url: str,
    ) -> str:
        """Returns Stripe Checkout URL."""
        limits = PLAN_LIMITS[plan]

        if not tenant.stripe_customer_id:
            customer = stripe.Customer.create(
                email=tenant.email,
                name=tenant.company or tenant.name,
                metadata={"tenant_id": tenant.id},
            )
            tenant.stripe_customer_id = customer.id

        session = stripe.checkout.Session.create(
            customer=tenant.stripe_customer_id,
            payment_method_types=["card"],
            line_items=[{"price": limits["price_id"], "quantity": 1}],
            mode="subscription",
            success_url=success_url + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=cancel_url,
            metadata={"tenant_id": tenant.id, "plan": plan.value},
            subscription_data={"metadata": {"tenant_id": tenant.id, "plan": plan.value}},
        )
        return session.url

    async def create_portal_session(self, tenant: Tenant, return_url: str) -> str:
        """Returns Stripe Customer Portal URL."""
        session = stripe.billing_portal.Session.create(
            customer=tenant.stripe_customer_id,
            return_url=return_url,
        )
        return session.url

    async def handle_webhook(self, payload: bytes, sig_header: str, db: AsyncSession) -> dict:
        """Process Stripe webhook — updates tenant subscription status."""
        try:
            event = stripe.Webhook.construct_event(
                payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
            )
        except (ValueError, stripe.error.SignatureVerificationError) as e:
            return {"error": str(e)}

        # Idempotency — skip duplicate events
        existing = await db.execute(
            select(BillingEvent).where(BillingEvent.stripe_event_id == event["id"])
        )
        if existing.scalar_one_or_none():
            return {"status": "already_processed"}

        tenant_id = (
            event.get("data", {}).get("object", {})
            .get("metadata", {}).get("tenant_id")
        )

        if tenant_id:
            result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
            tenant: Optional[Tenant] = result.scalar_one_or_none()

            if tenant:
                etype = event["type"]

                if etype == "customer.subscription.created":
                    sub = event["data"]["object"]
                    plan_str = sub.get("metadata", {}).get("plan", "starter")
                    tenant.plan = PlanTier(plan_str)
                    tenant.subscription_active = True
                    tenant.stripe_subscription_id = sub["id"]
                    tenant.msgs_limit = PLAN_LIMITS[tenant.plan]["msgs"]

                elif etype == "customer.subscription.deleted":
                    tenant.subscription_active = False

                elif etype == "invoice.payment_failed":
                    tenant.subscription_active = False

                elif etype == "invoice.payment_succeeded":
                    tenant.subscription_active = True
                    tenant.msgs_this_month = 0  # Reset monthly counter

        # Log the event
        billing_event = BillingEvent(
            tenant_id=tenant_id or "unknown",
            stripe_event_id=event["id"],
            event_type=event["type"],
            amount=event.get("data", {}).get("object", {}).get("amount_total"),
            currency=event.get("data", {}).get("object", {}).get("currency"),
            payload=dict(event),
        )
        db.add(billing_event)
        await db.commit()

        return {"status": "processed", "event": event["type"]}

    async def check_message_limit(self, tenant: Tenant, db: AsyncSession) -> bool:
        """Returns True if tenant can still send messages this month."""
        if tenant.msgs_this_month >= tenant.msgs_limit:
            return False
        tenant.msgs_this_month += 1
        await db.commit()
        return True


billing_service = BillingService()
