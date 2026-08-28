# EVIDENCE.md

One proof per Section 6 checkbox. All non-Stripe proofs below were captured
from an actual local run of this repo (SQLite, `uvicorn app.main:app`).
The two Stripe-dependent proofs (checkout → webhook → plan flip) are marked
`[FILL IN LOCALLY]` with the exact commands to reproduce them — they need
a real Stripe test-mode account and the Stripe CLI, which this build
environment does not have network access to.

---

## Metering

### A billable action creates exactly one usage event, even under retries
`tests/test_metering.py::test_same_idempotency_key_creates_exactly_one_event` — PASSED.

Live transcript, same request sent twice with `Idempotency-Key: demo-key-1`:

```
--- First request ---
{"status":"recorded","tenant_id":"e0f66ddf-...","type":"api_call","quantity":1,
 "cost_micros":1000,"cost_display":"$0.001000","idempotency_key":"demo-key-1",
 "usage_event_id":"2b2234b8-982d-4315-98d9-5653e9e1141a"}

--- Retry, same key ---
{"status":"recorded","tenant_id":"e0f66ddf-...","type":"api_call","quantity":1,
 "cost_micros":1000,"cost_display":"$0.001000","idempotency_key":"demo-key-1",
 "usage_event_id":"2b2234b8-982d-4315-98d9-5653e9e1141a"}   <-- identical usage_event_id
```

`GET /usage` afterward showed `api_calls.used = 1`, not 2 — one retry, one event.

---

## Quotas

### Boundary honesty: exactly at quota vs. one over
Ran 1,000 sequential `POST /generate` calls (`type=api_call`) against a
fresh Free-plan tenant (quota = 1,000/month), each with a distinct
`Idempotency-Key`.

```
usage after 1000 calls:
{"usage":{"api_calls":{"used":1000,"limit":1000}, ...}}   <-- the 1000th call was ALLOWED

--- 1001st call ---
HTTP_STATUS:429
{"error":"usage_quota_exceeded",
 "message":"This request would bring api_call usage to 1001, exceeding the
             'free' plan quota of 1000. Upgrade your plan or wait for the
             next billing period.",
 "used":1000,"limit":1000,"plan":"free"}
```

Documented rule (see `app/services/quota.py`): a request landing **exactly**
on the quota is allowed; the next one is rejected with `429` and an
explanatory message. Also covered by
`tests/test_quota.py::test_call_landing_exactly_on_quota_is_allowed` and
`::test_call_exceeding_quota_is_rejected_with_429` — both PASSED.

### 402 vs 429 — payment problem checked independently of quota
Created a fresh tenant with quota untouched, set `subscription_status =
"past_due"` directly (simulating what a `customer.subscription.updated`
webhook would do), then called `/generate`:

```
HTTP_STATUS:402
{"error":"payment_required",
 "message":"Tenant subscription status is 'past_due'. Resolve payment to resume usage.",
 "used":0,"limit":1000,"plan":"free"}
```

Covered by `tests/test_quota.py::test_bad_standing_subscription_returns_402_even_with_quota_left` — PASSED.

---

## Cost calculation

### Pinned pricing rules produce exact expected totals
Request: `input_tokens=2000, cached_input_tokens=4000, output_tokens=500, reasoning_tokens=300`.

```
{"status":"recorded","type":"ai_tokens","quantity":6800,"cost_micros":1080,
 "cost_display":"$0.001080", ...}
```

Hand-computed check against `app/config.py` constants
(`input=150, cached_input=75, output=600` micros per 1k tokens):

```
input:    2000 * 150 / 1000 =  300 micros
cached:   4000 *  75 / 1000 =  300 micros
output:  (500+300) * 600 / 1000 = 480 micros   <- reasoning folded into output
total:                             1080 micros  ✅ matches the API response
```

This also proves rule #2 (reasoning billed as output, not a separate
category) and rule #3 (categories are not flatly summed at one rate).
Full unit-test coverage in `tests/test_pricing.py` (7 tests, all PASSED),
including `test_cached_input_is_cheaper_than_fresh_input`,
`test_reasoning_tokens_priced_as_output`, and
`test_categories_are_not_flatly_summed`.

---

## Stripe integration

### Forged webhook signature → 400, nothing changes
```
$ curl -X POST /webhooks/stripe -H "Stripe-Signature: t=1,v1=deadbeef" -d '{...}'
HTTP_STATUS:400
{"error":"invalid_signature"}
```
No `ProcessedWebhookEvent` row or tenant change resulted (verified via DB
query — table stayed empty for this event).

### Checkout → webhook flips Free → Pro; replayed event is ignored
`[FILL IN LOCALLY — requires a real Stripe test-mode account]`

```bash
# 1. Set real sk_test_/whsec_/price_ values in .env
# 2. In one terminal:
stripe listen --forward-to localhost:8000/webhooks/stripe
# 3. In another terminal, create a tenant and start checkout:
curl -X POST localhost:8000/tenants -d '{"name":"Acme","plan_id":"free"}'
curl -X POST localhost:8000/billing/checkout -d '{"tenant_id":"<id>"}'
# 4. Open the returned checkout_url, pay with 4242 4242 4242 4242 / any future expiry
# 5. Confirm:
curl "localhost:8000/usage?tenant_id=<id>"        # plan should now read "pro"
stripe trigger checkout.session.completed         # replay -> {"status":"ignored_duplicate", ...}
```
The webhook handler code path (`app/services/stripe_service.py`,
`app/routers/webhooks.py`) implements: signature verification via
`stripe.Webhook.construct_event`, dedup via `ProcessedWebhookEvent` keyed
on Stripe's `event.id`, and plan/status sync in
`handle_checkout_completed` / `handle_subscription_updated` /
`handle_subscription_deleted`.

---

## Data model, tests & documentation
- Schema: `app/models.py` — `Plan`, `Tenant`, `Subscription`, `UsageEvent`,
  `ProcessedWebhookEvent`. All usage/subscription queries filter by
  `tenant_id`, isolating customer data.
- Full test run:
```
$ pytest -q
13 passed in 8.50s
```
- README.md, DESIGN.md (architecture + non-goal), capstone.yaml,
  BUILDLOG.md, .env.example all present in this repo root.
