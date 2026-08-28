import stripe as stripe_lib
from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import stripe_service

router = APIRouter()

HANDLERS = {
    "checkout.session.completed": stripe_service.handle_checkout_completed,
    "customer.subscription.updated": stripe_service.handle_subscription_updated,
    "customer.subscription.deleted": stripe_service.handle_subscription_deleted,
}


@router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    db: Session = Depends(get_db),
    stripe_signature: str = Header(None, alias="Stripe-Signature"),
):
    payload = await request.body()

    # --- Signature verification: forged/invalid signature -> 400, nothing
    #     is processed or changed. ------------------------------------------
    try:
        event = stripe_service.verify_and_parse_event(payload, stripe_signature)
    except (stripe_lib.error.SignatureVerificationError, ValueError):
        return JSONResponse(status_code=400, content={"error": "invalid_signature"})

    event_id = event["id"]
    event_type = event["type"]

    # --- Dedup: replays of an already-processed event are ignored, but
    #     still acknowledged with 200 so Stripe doesn't keep retrying. ------
    if stripe_service.is_duplicate_event(db, event_id):
        return {"status": "ignored_duplicate", "event_id": event_id}

    handler = HANDLERS.get(event_type)
    if handler:
        handler(db, event)

    stripe_service.mark_event_processed(db, event_id, event_type)
    return {"status": "processed", "event_id": event_id, "type": event_type}
