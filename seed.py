"""
Seed demo data: two tenants, one Free, one Pro (locally flagged Pro without
a real Stripe subscription, just for browsing GET /usage quickly).

Run:  python seed.py
"""
from app.database import init_db, SessionLocal
from app.models import Tenant, Plan
from app.config import PLAN_QUOTAS


def main():
    init_db()
    db = SessionLocal()
    try:
        if not db.get(Plan, "free"):
            db.add(Plan(id="free", name="Free",
                        api_call_quota=PLAN_QUOTAS["free"]["api_calls"],
                        ai_token_quota=PLAN_QUOTAS["free"]["ai_tokens"]))
            db.add(Plan(id="pro", name="Pro",
                        api_call_quota=PLAN_QUOTAS["pro"]["api_calls"],
                        ai_token_quota=PLAN_QUOTAS["pro"]["ai_tokens"]))
            db.commit()

        if not db.query(Tenant).filter(Tenant.name == "Acme Inc (Free)").first():
            db.add(Tenant(name="Acme Inc (Free)", plan_id="free", subscription_status="active"))
        if not db.query(Tenant).filter(Tenant.name == "Globex Corp (Pro demo)").first():
            db.add(Tenant(name="Globex Corp (Pro demo)", plan_id="pro", subscription_status="active"))
        db.commit()

        for t in db.query(Tenant).all():
            print(f"tenant_id={t.id}  name={t.name!r}  plan={t.plan_id}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
