"""Stub routes — tenants"""
from fastapi import APIRouter, Depends
from app.models.all_models import Tenant
from app.services.auth_service import get_current_tenant

router = APIRouter()

@router.get("/me")
async def get_tenant(tenant: Tenant = Depends(get_current_tenant)):
    return {
        "id": tenant.id, "name": tenant.name, "email": tenant.email,
        "company": tenant.company, "plan": tenant.plan.value,
        "brand_name": tenant.brand_name, "brand_color": tenant.brand_color,
        "custom_domain": tenant.custom_domain,
    }

@router.patch("/me")
async def update_tenant(body: dict, tenant: Tenant = Depends(get_current_tenant)):
    # TODO: implement field updates
    return {"status": "updated"}
