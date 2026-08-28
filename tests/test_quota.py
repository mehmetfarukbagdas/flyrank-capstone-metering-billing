from app.services.metering import record_usage
from app.config import PLAN_QUOTAS


def test_call_landing_exactly_on_quota_is_allowed(db_session, free_tenant):
    limit = PLAN_QUOTAS["free"]["api_calls"]
    # consume limit - 1 calls first
    for i in range(limit - 1):
        outcome = record_usage(db_session, free_tenant, "api_call", f"warmup-{i}", quantity=1)
        assert outcome.http_status in (200, 201)

    # the 1000th call lands EXACTLY on the limit -> must be allowed
    boundary_outcome = record_usage(db_session, free_tenant, "api_call", "boundary-call", quantity=1)
    assert boundary_outcome.http_status == 201
    assert boundary_outcome.body["status"] == "recorded"


def test_call_exceeding_quota_is_rejected_with_429(db_session, free_tenant):
    limit = PLAN_QUOTAS["free"]["api_calls"]
    for i in range(limit):
        record_usage(db_session, free_tenant, "api_call", f"fill-{i}", quantity=1)

    over_outcome = record_usage(db_session, free_tenant, "api_call", "one-too-many", quantity=1)
    assert over_outcome.http_status == 429
    assert over_outcome.body["error"] == "usage_quota_exceeded"
    assert over_outcome.body["used"] == limit
    assert over_outcome.body["limit"] == limit


def test_bad_standing_subscription_returns_402_even_with_quota_left(db_session, free_tenant):
    free_tenant.subscription_status = "past_due"
    db_session.commit()

    outcome = record_usage(db_session, free_tenant, "api_call", "some-key", quantity=1)
    assert outcome.http_status == 402
    assert outcome.body["error"] == "payment_required"
