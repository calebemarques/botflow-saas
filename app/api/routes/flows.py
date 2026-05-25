"""Flows routes"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.all_models import Flow, Tenant
from app.services.auth_service import get_current_tenant

router = APIRouter()

class FlowCreate(BaseModel):
    name: str
    description: Optional[str] = None
    nodes: dict = {}

@router.get("/")
async def list_flows(tenant: Tenant = Depends(get_current_tenant), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Flow).where(Flow.tenant_id == tenant.id))
    return [{"id": f.id, "name": f.name, "description": f.description, "is_active": f.is_active} for f in result.scalars().all()]

@router.post("/", status_code=201)
async def create_flow(body: FlowCreate, tenant: Tenant = Depends(get_current_tenant), db: AsyncSession = Depends(get_db)):
    flow = Flow(tenant_id=tenant.id, name=body.name, description=body.description, nodes=body.nodes)
    db.add(flow)
    await db.commit()
    await db.refresh(flow)
    return {"id": flow.id, "name": flow.name}

@router.get("/{flow_id}")
async def get_flow(flow_id: str, tenant: Tenant = Depends(get_current_tenant), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Flow).where(Flow.id == flow_id, Flow.tenant_id == tenant.id))
    flow = result.scalar_one_or_none()
    if not flow: raise HTTPException(404, "Flow não encontrado.")
    return {"id": flow.id, "name": flow.name, "nodes": flow.nodes, "is_active": flow.is_active}

@router.put("/{flow_id}")
async def update_flow(flow_id: str, body: FlowCreate, tenant: Tenant = Depends(get_current_tenant), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Flow).where(Flow.id == flow_id, Flow.tenant_id == tenant.id))
    flow = result.scalar_one_or_none()
    if not flow: raise HTTPException(404, "Flow não encontrado.")
    flow.name = body.name
    flow.nodes = body.nodes
    await db.commit()
    return {"status": "updated"}
