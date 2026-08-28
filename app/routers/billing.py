from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Tenant
from app.schemas import TenantCreate, TenantOut, CheckoutRequest
from app.services.stripe_service import create_checkout_session

router = APIRouter()


@router.post("/tenants", response_model=TenantOut, status_code=201)
def create_tenant(body: TenantCreate, db: Session = Depends(get_db)):
    tenant = Tenant(name=body.name, plan_id=body.plan_id, subscription_status="active")
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


@router.get("/tenants/{tenant_id}", response_model=TenantOut)
def get_tenant(tenant_id: str, db: Session = Depends(get_db)):
    tenant = db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="tenant not found")
    return tenant


@router.post("/billing/checkout")
def checkout(body: CheckoutRequest, db: Session = Depends(get_db)):
    tenant = db.get(Tenant, body.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="tenant not found")
    url = create_checkout_session(db, tenant)
    return {"checkout_url": url}
