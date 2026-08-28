from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Tenant
from app.schemas import GenerateRequest
from app.services.metering import record_usage

router = APIRouter()


@router.post("/generate")
def generate(
    body: GenerateRequest,
    db: Session = Depends(get_db),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    """
    The capstone's one dummy billable endpoint. Exercises every rule:
    metering, idempotency, quota enforcement, and cost calculation.

    Required header: Idempotency-Key
    """
    tenant = db.get(Tenant, body.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="tenant not found")

    token_breakdown = body.tokens.model_dump() if body.tokens else None

    outcome = record_usage(
        db=db,
        tenant=tenant,
        usage_type=body.type,
        idempotency_key=idempotency_key,
        quantity=body.quantity,
        token_breakdown=token_breakdown,
    )
    return JSONResponse(status_code=outcome.http_status, content=outcome.body)
