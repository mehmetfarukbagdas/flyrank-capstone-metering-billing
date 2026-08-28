from app.services.metering import record_usage
from app.models import UsageEvent


def test_same_idempotency_key_creates_exactly_one_event(db_session, free_tenant):
    outcome1 = record_usage(
        db_session, free_tenant, "api_call", "idem-key-abc", quantity=1
    )
    outcome2 = record_usage(
        db_session, free_tenant, "api_call", "idem-key-abc", quantity=1
    )

    count = db_session.query(UsageEvent).filter(
        UsageEvent.tenant_id == free_tenant.id
    ).count()
    assert count == 1
    assert outcome1.was_replay is False
    assert outcome2.was_replay is True
    # the retried response mirrors the original
    assert outcome1.body["usage_event_id"] == outcome2.body["usage_event_id"]
    assert outcome1.body["cost_micros"] == outcome2.body["cost_micros"]


def test_different_idempotency_keys_create_separate_events(db_session, free_tenant):
    record_usage(db_session, free_tenant, "api_call", "key-1", quantity=1)
    record_usage(db_session, free_tenant, "api_call", "key-2", quantity=1)

    count = db_session.query(UsageEvent).filter(
        UsageEvent.tenant_id == free_tenant.id
    ).count()
    assert count == 2


def test_ai_token_usage_records_breakdown(db_session, free_tenant):
    outcome = record_usage(
        db_session,
        free_tenant,
        "ai_tokens",
        "key-tokens-1",
        token_breakdown={
            "input_tokens": 1000,
            "cached_input_tokens": 0,
            "output_tokens": 500,
            "reasoning_tokens": 100,
        },
    )
    assert outcome.http_status == 201
    assert outcome.body["quantity"] == 1600
    assert outcome.body["cost_micros"] > 0
