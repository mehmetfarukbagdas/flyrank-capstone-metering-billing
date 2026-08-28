"""
Quota enforcement.

Documented boundary rule (see EVIDENCE.md / README for the probe that
verifies this exactly):

    A request is ALLOWED if (current_usage_this_month + requested_quantity)
    is LESS THAN OR EQUAL TO the plan quota.
    A request is REJECTED if it would push usage STRICTLY OVER the quota.

    Concretely, on a 1,000/month plan: the call that brings the tenant's
    running total from 999 -> 1,000 is ALLOWED (it lands exactly on the
    limit). The very next call, which would take the tenant to 1,001, is
    REJECTED. The limit is inclusive, not exclusive.

Two distinct rejection reasons, two distinct status codes:
  * 402 Payment Required — the tenant's Stripe subscription itself is not
    in good standing (past_due / unpaid / canceled). This is checked FIRST
    and independently of quota math: a broken subscription blocks usage
    even if, numerically, there's quota left.
  * 429 Too Many Requests — the subscription is fine, but this request
    would exceed the plan's quota for the usage type.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Tenant, UsageEvent

BAD_STANDING_STATUSES = {"past_due", "unpaid", "canceled", "incomplete_expired"}


@dataclass
class QuotaDecision:
    allowed: bool
    status_code: Optional[int]  # None if allowed
    reason: Optional[str]       # "payment_required" | "usage_quota_exceeded"
    message: Optional[str]
    used_before: int
    limit: int


def _current_month_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def get_current_month_usage(db: Session, tenant_id: str, usage_type: str) -> int:
    period_start = _current_month_start()
    total = (
        db.query(func.coalesce(func.sum(UsageEvent.quantity), 0))
        .filter(
            UsageEvent.tenant_id == tenant_id,
            UsageEvent.type == usage_type,
            UsageEvent.created_at >= period_start,
        )
        .scalar()
    )
    return int(total or 0)


def check_quota(
    db: Session, tenant: Tenant, usage_type: str, requested_quantity: int, quota_limit: int
) -> QuotaDecision:
    if tenant.subscription_status in BAD_STANDING_STATUSES:
        return QuotaDecision(
            allowed=False,
            status_code=402,
            reason="payment_required",
            message=(
                f"Tenant subscription status is '{tenant.subscription_status}'. "
                "Resolve payment to resume usage."
            ),
            used_before=0,
            limit=quota_limit,
        )

    used_before = get_current_month_usage(db, tenant.id, usage_type)
    projected_total = used_before + requested_quantity

    if projected_total > quota_limit:
        return QuotaDecision(
            allowed=False,
            status_code=429,
            reason="usage_quota_exceeded",
            message=(
                f"This request would bring {usage_type} usage to {projected_total}, "
                f"exceeding the '{tenant.plan_id}' plan quota of {quota_limit}. "
                "Upgrade your plan or wait for the next billing period."
            ),
            used_before=used_before,
            limit=quota_limit,
        )

    return QuotaDecision(
        allowed=True,
        status_code=None,
        reason=None,
        message=None,
        used_before=used_before,
        limit=quota_limit,
    )
