from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.database import init_db, SessionLocal
from app.models import Plan
from app.config import PLAN_QUOTAS, STRIPE_PRO_PRICE_ID
from app.routers import generate, usage, billing, webhooks

app = FastAPI(title="Usage Metering & Billing Engine", version="1.0.0")

app.include_router(generate.router, tags=["metering"])
app.include_router(usage.router, tags=["usage"])
app.include_router(billing.router, tags=["billing"])
app.include_router(webhooks.router, tags=["webhooks"])


def _seed_plans(db: Session) -> None:
    if db.get(Plan, "free"):
        return
    db.add(Plan(
        id="free", name="Free",
        api_call_quota=PLAN_QUOTAS["free"]["api_calls"],
        ai_token_quota=PLAN_QUOTAS["free"]["ai_tokens"],
        stripe_price_id=None,
    ))
    db.add(Plan(
        id="pro", name="Pro",
        api_call_quota=PLAN_QUOTAS["pro"]["api_calls"],
        ai_token_quota=PLAN_QUOTAS["pro"]["ai_tokens"],
        stripe_price_id=STRIPE_PRO_PRICE_ID or None,
    ))
    db.commit()


@app.on_event("startup")
def on_startup():
    init_db()
    db = SessionLocal()
    try:
        _seed_plans(db)
    finally:
        db.close()


@app.get("/")
def root():
    return {"service": "usage-metering-billing-engine", "status": "ok"}


@app.get("/success")
def checkout_success():
    return {"message": "Checkout complete (test mode). Check GET /usage for the tenant."}


@app.get("/cancel")
def checkout_cancel():
    return {"message": "Checkout canceled."}
