"""
Auth routes — tenant registration + login.
"""

from datetime import timedelta, datetime
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_db
from app.models.all_models import Tenant
from app.services.auth_service import (
    hash_password, verify_password, create_access_token, get_current_tenant
)
from app.core.config import settings

router = APIRouter()


class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str
    company: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    tenant_id: str
    plan: str


@router.post("/register", status_code=201)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(Tenant).where(Tenant.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email já cadastrado.")

    tenant = Tenant(
        name=body.name,
        email=body.email,
        hashed_password=hash_password(body.password),
        company=body.company,
        trial_ends_at=datetime.utcnow() + timedelta(days=14),  # 14-day free trial
        subscription_active=False,
    )
    db.add(tenant)
    await db.commit()
    await db.refresh(tenant)

    token = create_access_token({"sub": tenant.id})
    return TokenResponse(access_token=token, tenant_id=tenant.id, plan=tenant.plan.value)


@router.post("/login")
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Tenant).where(Tenant.email == form.username))
    tenant = result.scalar_one_or_none()
    if not tenant or not verify_password(form.password, tenant.hashed_password):
        raise HTTPException(status_code=401, detail="Credenciais inválidas.")

    token = create_access_token({"sub": tenant.id})
    return TokenResponse(access_token=token, tenant_id=tenant.id, plan=tenant.plan.value)


@router.get("/me")
async def me(tenant: Tenant = Depends(get_current_tenant)):
    return {
        "id": tenant.id,
        "name": tenant.name,
        "email": tenant.email,
        "company": tenant.company,
        "plan": tenant.plan.value,
        "subscription_active": tenant.subscription_active,
        "trial_ends_at": tenant.trial_ends_at,
        "msgs_this_month": tenant.msgs_this_month,
        "msgs_limit": tenant.msgs_limit,
        "brand_name": tenant.brand_name,
        "brand_color": tenant.brand_color,
    }
