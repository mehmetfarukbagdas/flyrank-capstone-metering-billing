"""
Exactly-once metering.

The idempotency guarantee has two layers, deliberately redundant:

  1. APPLICATION CHECK: before doing any work, look up
     (tenant_id, idempotency_key) in usage_events. If found, short-circuit
     and return the stored response_snapshot untouched — no quota check,
     no new row, no cost recomputation. This is what makes a retry cheap
     and instant.

  2. DATABASE CONSTRAINT: usage_events has a UNIQUE(tenant_id,
     idempotency_key) constraint. If two requests with the same key race
     each other past check #1 (e.g. concurrent retries), the database
     itself rejects the second INSERT. We catch that IntegrityError, re-read
     the row the other request just committed, and return ITS snapshot.

  This means the guarantee holds even under concurrent retries, not just
  sequential ones — the database is the final authority, not the
  application's read-then-write logic.
"""
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import PLAN_QUOTAS
from app.models import Tenant, UsageEvent
from app.services import pricing
from app.services.quota import check_quota


@dataclass
class MeteringOutcome:
    http_status: int
    body: dict
    was_replay: bool


def record_usage(
    db: Session,
    tenant: Tenant,
    usage_type: str,
    idempotency_key: str,
    quantity: Optional[int] = None,
    token_breakdown: Optional[dict] = None,
) -> MeteringOutcome:
    # --- Layer 1: application-level idempotency check -------------------
    existing = (
        db.query(UsageEvent)
        .filter(
            UsageEvent.tenant_id == tenant.id,
            UsageEvent.idempotency_key == idempotency_key,
        )
        .first()
    )
    if existing:
        return MeteringOutcome(http_status=200, body=existing.response_snapshot, was_replay=True)

    # --- Compute quantity + cost for this usage type ---------------------
    if usage_type == "ai_tokens":
        tb = token_breakdown or {}
        total_quantity = (
            tb.get("input_tokens", 0)
            + tb.get("cached_input_tokens", 0)
            + tb.get("output_tokens", 0)
            + tb.get("reasoning_tokens", 0)
        )
        cost_micros = pricing.calculate_ai_token_cost_micros(
            input_tokens=tb.get("input_tokens", 0),
            cached_input_tokens=tb.get("cached_input_tokens", 0),
            output_tokens=tb.get("output_tokens", 0),
            reasoning_tokens=tb.get("reasoning_tokens", 0),
        )
    elif usage_type == "api_call":
        total_quantity = quantity if quantity is not None else 1
        cost_micros = pricing.calculate_api_call_cost_micros(total_quantity)
    else:
        return MeteringOutcome(
            http_status=400,
            body={"error": "invalid_type", "message": f"Unknown usage type '{usage_type}'"},
            was_replay=False,
        )

    quota_limit = PLAN_QUOTAS[tenant.plan_id][
        "api_calls" if usage_type == "api_call" else "ai_tokens"
    ]

    # --- Quota gate (before recording) -----------------------------------
    decision = check_quota(db, tenant, usage_type, total_quantity, quota_limit)
    if not decision.allowed:
        body = {
            "error": decision.reason,
            "message": decision.message,
            "used": decision.used_before,
            "limit": decision.limit,
            "plan": tenant.plan_id,
        }
        return MeteringOutcome(http_status=decision.status_code, body=body, was_replay=False)

    # --- Record the usage event, with the response we're about to return
    #     baked in as the replay snapshot ---------------------------------
    response_body = {
        "status": "recorded",
        "tenant_id": tenant.id,
        "type": usage_type,
        "quantity": total_quantity,
        "cost_micros": cost_micros,
        "cost_display": pricing.micros_to_dollars_str(cost_micros),
        "idempotency_key": idempotency_key,
    }

    event = UsageEvent(
        tenant_id=tenant.id,
        type=usage_type,
        quantity=total_quantity,
        idempotency_key=idempotency_key,
        token_breakdown=token_breakdown,
        cost_micros=cost_micros,
        response_snapshot=response_body,
    )
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        # --- Layer 2: DB unique constraint caught a race. Someone else's
        #     request for the same key won; return THEIR result. ----------
        db.rollback()
        winner = (
            db.query(UsageEvent)
            .filter(
                UsageEvent.tenant_id == tenant.id,
                UsageEvent.idempotency_key == idempotency_key,
            )
            .first()
        )
        response_body["usage_event_id"] = winner.id
        return MeteringOutcome(http_status=200, body=winner.response_snapshot, was_replay=True)

    db.refresh(event)
    response_body["usage_event_id"] = event.id
    event.response_snapshot = response_body
    db.commit()

    return MeteringOutcome(http_status=201, body=response_body, was_replay=False)
