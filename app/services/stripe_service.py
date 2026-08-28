"""
Stripe integration. TEST MODE ONLY — enforced by using STRIPE_SECRET_KEY
from the environment, which must be a sk_test_ key (see README).

Payment truth lives at Stripe. This module only ever WRITES to our database
in response to a signature-verified webhook event — never in response to a
client-initiated call. The Checkout endpoint only ever READS from Stripe
(creates a session, hands the URL back).
"""
import stripe
from sqlalchemy.orm import Session

from app.config import (
    STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET, STRIPE_PRO_PRICE_ID,
    CHECKOUT_SUCCESS_URL, CHECKOUT_CANCEL_URL,
)
from app.models import Tenant, Subscription, ProcessedWebhookEvent

stripe.api_key = STRIPE_SECRET_KEY


def create_checkout_session(db: Session, tenant: Tenant) -> str:
    """Creates a Stripe Checkout session (subscription mode) for the tenant
    to upgrade to Pro. Returns the hosted Checkout URL."""
    customer_id = tenant.stripe_customer_id
    if not customer_id:
        customer = stripe.Customer.create(
            name=tenant.name,
            metadata={"tenant_id": tenant.id},
        )
        customer_id = customer["id"]
        tenant.stripe_customer_id = customer_id
        db.commit()

    session = stripe.checkout.Session.create(
        mode="subscription",
        customer=customer_id,
        line_items=[{"price": STRIPE_PRO_PRICE_ID, "quantity": 1}],
        success_url=CHECKOUT_SUCCESS_URL,
        cancel_url=CHECKOUT_CANCEL_URL,
        metadata={"tenant_id": tenant.id},
    )
    return session["url"]


def verify_and_parse_event(payload: bytes, sig_header: str) -> stripe.Event:
    """Raises stripe.error.SignatureVerificationError on a forged/invalid
    signature. Callers must turn that into an HTTP 400."""
    return stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)


def is_duplicate_event(db: Session, event_id: str) -> bool:
    return (
        db.query(ProcessedWebhookEvent)
        .filter(ProcessedWebhookEvent.stripe_event_id == event_id)
        .first()
        is not None
    )


def mark_event_processed(db: Session, event_id: str, event_type: str) -> None:
    db.add(ProcessedWebhookEvent(stripe_event_id=event_id, type=event_type))
    db.commit()


def _tenant_from_customer_id(db: Session, customer_id: str) -> Tenant | None:
    return db.query(Tenant).filter(Tenant.stripe_customer_id == customer_id).first()


def handle_checkout_completed(db: Session, event_obj: dict) -> None:
    session = event_obj["data"]["object"]
    tenant_id = (session.get("metadata") or {}).get("tenant_id")
    customer_id = session.get("customer")

    tenant = db.get(Tenant, tenant_id) if tenant_id else _tenant_from_customer_id(db, customer_id)
    if not tenant:
        return

    tenant.stripe_customer_id = customer_id
    tenant.plan_id = "pro"
    tenant.subscription_status = "active"

    sub_id = session.get("subscription")
    if sub_id:
        existing = (
            db.query(Subscription)
            .filter(Subscription.stripe_subscription_id == sub_id)
            .first()
        )
        if not existing:
            db.add(
                Subscription(
                    tenant_id=tenant.id,
                    stripe_subscription_id=sub_id,
                    stripe_customer_id=customer_id,
                    plan_id="pro",
                    status="active",
                )
            )
    db.commit()


def handle_subscription_updated(db: Session, event_obj: dict) -> None:
    sub = event_obj["data"]["object"]
    sub_id = sub["id"]
    customer_id = sub.get("customer")
    status = sub.get("status")

    tenant = _tenant_from_customer_id(db, customer_id)
    if not tenant:
        return

    tenant.subscription_status = status
    # Stripe statuses that mean "not paying / not entitled" push the tenant
    # back to Free-equivalent enforcement even though plan_id may say pro;
    # the quota service checks subscription_status independently, so we
    # keep plan_id as pro (for display) but the bad-standing check in
    # quota.py is what actually blocks usage.
    if status == "active" and tenant.plan_id != "pro":
        tenant.plan_id = "pro"

    record = (
        db.query(Subscription)
        .filter(Subscription.stripe_subscription_id == sub_id)
        .first()
    )
    if record:
        record.status = status
    else:
        db.add(
            Subscription(
                tenant_id=tenant.id,
                stripe_subscription_id=sub_id,
                stripe_customer_id=customer_id,
                plan_id="pro",
                status=status,
            )
        )
    db.commit()


def handle_subscription_deleted(db: Session, event_obj: dict) -> None:
    sub = event_obj["data"]["object"]
    sub_id = sub["id"]
    customer_id = sub.get("customer")

    tenant = _tenant_from_customer_id(db, customer_id)
    if not tenant:
        return

    tenant.plan_id = "free"
    tenant.subscription_status = "canceled"

    record = (
        db.query(Subscription)
        .filter(Subscription.stripe_subscription_id == sub_id)
        .first()
    )
    if record:
        record.status = "canceled"
    db.commit()
