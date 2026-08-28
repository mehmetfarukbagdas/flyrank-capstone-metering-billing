from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import PLAN_QUOTAS
from app.database import get_db
from app.models import Tenant
from app.services.quota import get_current_month_usage
from app.services import pricing

router = APIRouter()


@router.get("/usage")
def get_usage(tenant_id: str = Query(...), db: Session = Depends(get_db)):
    tenant = db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="tenant not found")

    quotas = PLAN_QUOTAS[tenant.plan_id]

    api_calls_used = get_current_month_usage(db, tenant.id, "api_call")
    ai_tokens_used = get_current_month_usage(db, tenant.id, "ai_tokens")

    from app.models import UsageEvent
    from sqlalchemy import func

    total_cost_micros = (
        db.query(func.coalesce(func.sum(UsageEvent.cost_micros), 0))
        .filter(UsageEvent.tenant_id == tenant.id)
        .scalar()
    ) or 0

    return {
        "tenant_id": tenant.id,
        "plan": tenant.plan_id,
        "subscription_status": tenant.subscription_status,
        "usage": {
            "api_calls": {"used": api_calls_used, "limit": quotas["api_calls"]},
            "ai_tokens": {"used": ai_tokens_used, "limit": quotas["ai_tokens"]},
        },
        "cost": {
            "total_micros": int(total_cost_micros),
            "total_display": pricing.micros_to_dollars_str(int(total_cost_micros)),
        },
    }
