# Design Doc — Usage Metering & Billing Engine

## Problem
Every SaaS backend needs to answer three questions for a given tenant, at any
moment: how much have they used, what does it cost, and have they hit their
plan's limit? This service answers all three, correctly under retries and
concurrent requests, with Stripe test-mode subscriptions as the source of
truth for plan state.

## Data model
- **Plan** (`free`, `pro`) — pinned quotas for API calls and AI tokens per
  calendar month.
- **Tenant** — one customer org. Holds current `plan_id`,
  `subscription_status`, and `stripe_customer_id`. All usage and
  subscription rows are scoped to a tenant; tenants never see each other's
  data (enforced by always filtering on `tenant_id`).
- **Subscription** — a mirror of Stripe's subscription object. Written
  *only* by verified webhook handlers, never by a client-facing endpoint.
- **UsageEvent** — one row per billable action. `UNIQUE(tenant_id,
  idempotency_key)` is the entire exactly-once guarantee. Stores the
  computed `cost_micros` and a frozen `response_snapshot` so a retry can be
  answered without recomputation.
- **ProcessedWebhookEvent** — dedup ledger keyed on Stripe's own `event.id`.

## API surface
- `POST /tenants` — create a demo tenant (not part of the core billing
  contract, but needed to exercise the system without a UI).
- `POST /generate` — the one dummy billable endpoint. Header
  `Idempotency-Key` required. Body: `{tenant_id, type, quantity | tokens}`.
  Runs: idempotency check → quota check → cost calc → record.
- `GET /usage?tenant_id=` — rollup: used/limit per usage type, total cost.
- `POST /billing/checkout` — creates a Stripe Checkout session (test mode)
  for a Free → Pro upgrade.
- `POST /webhooks/stripe` — signature-verified, deduplicated Stripe event
  handler for `checkout.session.completed`,
  `customer.subscription.updated`, `customer.subscription.deleted`.

## Idempotency strategy
Two layers (see `app/services/metering.py` docstring for the full
reasoning):
1. Application-level read-before-write check against
   `(tenant_id, idempotency_key)`.
2. A database `UNIQUE` constraint as the final authority, so concurrent
   retries racing past layer 1 still can't create two rows — the loser's
   `IntegrityError` is caught and it's handed the winner's stored response.

## Quota boundary rule (explicit, see `app/services/quota.py`)
A request is **allowed** if `current_usage + requested <= quota` (the
limit is inclusive). It is **rejected** the moment it would exceed the
quota. `402` is reserved for a broken Stripe subscription (checked first,
independent of quota math); `429` is reserved for quota exhaustion.

## Non-goal (explicit)
Overage billing, invoicing, proration, and a nightly Stripe reconciliation
job are **not** in scope for the core build — they're listed as stretch
goals in Section 9 of the brief and are not implemented here. Plans are
flat-fee subscriptions; usage beyond quota is blocked, not billed as
overage.
