# Usage Metering & Billing Engine

The backend service every SaaS needs: how much has this customer used, what
does it cost, and have they hit their limit? Exactly-once metering, honest
quota boundaries, correct AI-token money math, and a Stripe test-mode
subscription flow with signature-verified, deduplicated webhooks.

Built for the FlyRank Backend Internship capstone. Stack: **Python /
FastAPI / SQLAlchemy**, SQLite by default (zero setup) or Postgres via
Docker, **Stripe test mode** — no real payments, ever.

## Architecture

```
Client ──POST /generate (Idempotency-Key header)──▶ FastAPI
                                                       │
                                        ┌──────────────┴──────────────┐
                                        │  1. Idempotency check        │
                                        │     (tenant_id, idem_key)    │
                                        │     found? → return snapshot │
                                        └──────────────┬──────────────┘
                                                        │ not found
                                        ┌──────────────┴──────────────┐
                                        │  2. Quota check               │
                                        │     bad subscription? → 402   │
                                        │     over quota?      → 429    │
                                        └──────────────┬──────────────┘
                                                        │ allowed
                                        ┌──────────────┴──────────────┐
                                        │  3. Cost calc (pricing.py)   │
                                        │  4. INSERT usage_event        │
                                        │     UNIQUE(tenant, idem_key)  │
                                        │     races → IntegrityError    │
                                        │     → return winner's row     │
                                        └──────────────┬──────────────┘
                                                        │
Client ──GET /usage?tenant_id=───────────────▶  rollup(usage_events)
                                                 { used, limit, cost }

Client ──POST /billing/checkout──────▶ Stripe Checkout Session (test mode)
                                              │ customer pays w/ 4242...
Stripe ──signed webhook──▶ POST /webhooks/stripe
                             │ verify signature (forged → 400)
                             │ dedupe on event.id (replay → ignored)
                             └─ update tenant plan / subscription_status
```

Full design rationale, data model, and the one explicit non-goal:
[`DESIGN.md`](./DESIGN.md).

## Plans & quotas (per calendar month)

| Plan | API calls | AI tokens |
|------|-----------|-----------|
| Free | 1,000     | 100,000   |
| Pro  | 50,000    | 5,000,000 |

Pinned in `app/config.py`. Boundary rule: a request landing **exactly on**
the quota is allowed; the next one is rejected. See `app/services/quota.py`
for the full reasoning and `EVIDENCE.md` for a live transcript proving it.

## AI token pricing rules

Pinned in `app/config.py` (`PRICE_MICROS_PER_1K`), in integer **micros**
(1,000,000 micros = $1.00 — money is never a float anywhere in this repo):

- Fresh input tokens: $0.15 / 1k
- Cached input tokens: $0.075 / 1k (cheaper than fresh, on purpose)
- Output tokens: $0.60 / 1k
- **Reasoning tokens are billed at the output rate** — there is no separate
  `reasoning_tokens` price constant, deliberately, so the rule can't be
  broken by adding one later.

## Run it (SQLite, zero setup)

```bash
cp .env.example .env
python -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt
python seed.py            # creates the plans + two demo tenants, prints their IDs
uvicorn app.main:app --reload
```

The API is now at `http://localhost:8000` (interactive docs at `/docs`).

### Try it

```bash
TENANT=<paste a tenant_id printed by seed.py>

curl -X POST localhost:8000/generate \
  -H "Content-Type: application/json" -H "Idempotency-Key: demo-1" \
  -d "{\"tenant_id\":\"$TENANT\",\"type\":\"api_call\",\"quantity\":1}"

# retry the exact same request — same Idempotency-Key — and you'll get the
# identical usage_event_id back, with no new usage recorded
curl "localhost:8000/usage?tenant_id=$TENANT"
```

### Run tests

```bash
pytest -q
```

## Run it with Postgres instead

```bash
docker compose up -d
# then in .env: DATABASE_URL=postgresql+psycopg2://billing:billing@localhost:5432/billing
pip install psycopg2-binary
python seed.py
uvicorn app.main:app --reload
```

## Wiring up real Stripe test mode

1. Create a free Stripe account, stay in **test mode** (toggle top-right of
   the dashboard) — no card required.
2. Dashboard → Developers → API keys → copy the `sk_test_...` key into
   `.env` as `STRIPE_SECRET_KEY`.
3. Dashboard → Product catalog → create a recurring "Pro" price → copy its
   `price_...` ID into `.env` as `STRIPE_PRO_PRICE_ID`.
4. Install the [Stripe CLI](https://stripe.com/docs/stripe-cli), then:
   ```bash
   stripe login
   stripe listen --forward-to localhost:8000/webhooks/stripe
   ```
   Copy the `whsec_...` it prints into `.env` as `STRIPE_WEBHOOK_SECRET`.
5. Restart the app, then:
   ```bash
   curl -X POST localhost:8000/tenants -d '{"name":"Acme","plan_id":"free"}'
   curl -X POST localhost:8000/billing/checkout -d '{"tenant_id":"<id>"}'
   # open the returned checkout_url, pay with 4242 4242 4242 4242 / any future expiry
   curl "localhost:8000/usage?tenant_id=<id>"   # plan should now read "pro"
   ```
   You can also replay events without clicking through Checkout:
   `stripe trigger checkout.session.completed`.

**Never** use a live (`sk_live_`) key. If you ever land on a page asking
for a credit card while doing this, you took a wrong turn — the entire
flow above is free.

## Required files (Section 10 of the brief)

| File | What's in it |
|---|---|
| `README.md` | this file |
| `DESIGN.md` | Phase-1 design doc: schema, API surface, idempotency strategy, non-goal |
| `capstone.yaml` | machine-readable manifest (run/seed/test/endpoints) |
| `EVIDENCE.md` | one pasted proof per Section 6 requirement, from a real local run |
| `BUILDLOG.md` | honest AI-usage log |
| `.env.example` | every env var, with safe placeholders |

## Limitations (honest note)

- Overage billing, invoicing, usage alerts, proration, and a nightly
  Stripe-reconciliation job are **not implemented** — explicit non-goals
  per Section 7 of the brief, listed as stretch goals in Section 9.
- The `/tenants` endpoint exists only to make the system testable without
  a UI; a real product would create tenants via signup, not a raw API.
- API-call usage is quota-gated but not separately metered-billed beyond
  the flat illustrative per-call cost shown in `/usage` — Free/Pro are
  flat-fee subscription plans in this capstone's scope, per Section 7
  ("no overage billing in core").
- The Stripe Checkout → webhook → plan-flip path could not be exercised
  from the sandbox this repo was originally drafted in (no network access
  to `api.stripe.com`); the code path is implemented and unit-testable
  logic-wise, but the end-to-end proof in `EVIDENCE.md` is marked
  `[FILL IN LOCALLY]` with exact steps — run it once against a real Stripe
  test account before treating that requirement as verified.
