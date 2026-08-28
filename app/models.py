import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Integer, BigInteger, DateTime, ForeignKey, JSON,
    UniqueConstraint, Index,
)
from sqlalchemy.orm import relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Plan(Base):
    """Static-ish reference data: the plans a tenant can be on."""
    __tablename__ = "plans"

    id = Column(String, primary_key=True)  # "free" | "pro"
    name = Column(String, nullable=False)
    api_call_quota = Column(Integer, nullable=False)
    ai_token_quota = Column(BigInteger, nullable=False)
    stripe_price_id = Column(String, nullable=True)

    tenants = relationship("Tenant", back_populates="plan")


class Tenant(Base):
    """One customer organization. All usage/subscription data is scoped here."""
    __tablename__ = "tenants"

    id = Column(String, primary_key=True, default=_uuid)
    name = Column(String, nullable=False)
    plan_id = Column(String, ForeignKey("plans.id"), nullable=False, default="free")
    subscription_status = Column(String, nullable=False, default="active")
    # active | past_due | unpaid | canceled | incomplete
    stripe_customer_id = Column(String, nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=_now)

    plan = relationship("Plan", back_populates="tenants")
    usage_events = relationship("UsageEvent", back_populates="tenant")
    subscriptions = relationship("Subscription", back_populates="tenant")


class Subscription(Base):
    """Mirror of Stripe subscription state. Stripe is the source of truth;
    this table is updated ONLY by verified webhook events."""
    __tablename__ = "subscriptions"

    id = Column(String, primary_key=True, default=_uuid)
    tenant_id = Column(String, ForeignKey("tenants.id"), nullable=False, index=True)
    stripe_subscription_id = Column(String, unique=True, nullable=True, index=True)
    stripe_customer_id = Column(String, nullable=True, index=True)
    plan_id = Column(String, ForeignKey("plans.id"), nullable=True)
    status = Column(String, nullable=False, default="incomplete")
    current_period_start = Column(DateTime(timezone=True), nullable=True)
    current_period_end = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    tenant = relationship("Tenant", back_populates="subscriptions")


class UsageEvent(Base):
    """One recorded row of billable activity. The (tenant_id, idempotency_key)
    unique constraint is the entire exactly-once guarantee."""
    __tablename__ = "usage_events"

    id = Column(String, primary_key=True, default=_uuid)
    tenant_id = Column(String, ForeignKey("tenants.id"), nullable=False, index=True)
    type = Column(String, nullable=False)  # "api_call" | "ai_tokens"
    quantity = Column(BigInteger, nullable=False)  # calls, or total tokens
    idempotency_key = Column(String, nullable=False)
    token_breakdown = Column(JSON, nullable=True)  # for ai_tokens: {input, cached_input, output, reasoning}
    cost_micros = Column(BigInteger, nullable=False, default=0)
    response_snapshot = Column(JSON, nullable=False)  # exact API response returned, replayed on retry
    created_at = Column(DateTime(timezone=True), default=_now, index=True)

    tenant = relationship("Tenant", back_populates="usage_events")

    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_tenant_idempotency_key"),
        Index("ix_usage_tenant_type_created", "tenant_id", "type", "created_at"),
    )


class ProcessedWebhookEvent(Base):
    """Dedup ledger for Stripe webhook events. Stripe's event `id` is globally
    unique and stable across redeliveries, which is exactly what we key on."""
    __tablename__ = "processed_webhook_events"

    id = Column(String, primary_key=True, default=_uuid)
    stripe_event_id = Column(String, unique=True, nullable=False, index=True)
    type = Column(String, nullable=False)
    processed_at = Column(DateTime(timezone=True), default=_now)
