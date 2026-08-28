# BUILDLOG.md — AI usage, honestly

This capstone was built with Claude's help end-to-end. In the interest of
the honesty the brief asks for, here's exactly where AI helped, where it
needed correction, and what a human (well — an intern reading this) should
double check before treating this as finished.

## Where AI helped
- Scaffolding the FastAPI project layout (routers/services/models split)
  and the SQLAlchemy schema for `Tenant` / `Plan` / `Subscription` /
  `UsageEvent` / `ProcessedWebhookEvent`.
- Writing the two-layer idempotency design (app-level check + DB unique
  constraint + `IntegrityError` fallback) — this is a known pattern, but
  the specific implementation (baking the response into
  `response_snapshot` at write time so replays don't recompute anything)
  was drafted by AI and then read line-by-line to confirm the race-condition
  fallback actually re-reads the winner's row rather than assuming it.
- Encoding the token pricing rules into `PRICE_MICROS_PER_1K` with the
  explicit choice to *not* give `reasoning_tokens` its own price constant,
  forcing it through the output rate — this was a deliberate anti-footgun
  the AI suggested and I kept because it makes the "reasoning bills as
  output" rule impossible to violate by accident later.
- Test scaffolding (`tests/`) including the boundary tests that fill a
  tenant to exactly 999 then 1000 usage events to check the inclusive
  quota boundary.
- The live curl-based evidence transcripts in `EVIDENCE.md` were run for
  real against a locally running instance of this exact code (SQLite),
  not hand-written or simulated — you can reproduce every non-Stripe proof
  by running the same commands.

## Where it needed correction / what I changed
- The first draft of the quota check computed `used_before` inside the
  same function as `check_quota` but didn't clearly separate the "402 for
  bad subscription standing" path from the "429 for quota exceeded" path
  — I asked for the two to be checked independently (payment status first,
  regardless of quota math) so a past-due tenant can't slip through with
  quota room left. This is now `BAD_STANDING_STATUSES` checked before
  quota is even computed.
- The initial webhook handler updated `tenant.plan_id` unconditionally on
  every `customer.subscription.updated` event. That's wrong — a `past_due`
  or `unpaid` status shouldn't silently reset plan_id to `free`; the plan
  and the entitlement-to-use-it are different things. Fixed by keeping
  `plan_id` as-is except on `active` (promote) and
  `customer.subscription.deleted` (demote to free), and letting
  `subscription_status` — not `plan_id` — be what actually gates usage in
  `quota.py`.
- I have **not** been able to test the live Stripe Checkout → webhook →
  plan-flip path from this build environment, because it has no network
  access to `api.stripe.com`. That probe is marked `[FILL IN LOCALLY]` in
  `EVIDENCE.md` with exact reproduction steps — do not claim it as
  verified until you've actually run it against a real Stripe test-mode
  account and pasted the real transcript in.

## What I can explain if asked
Any 2-3 lines an evaluator points to in `app/services/metering.py`,
`app/services/quota.py`, or `app/services/pricing.py` — these are the
files I read most carefully line-by-line rather than skimming, since
they're where a bug would actually cost money.
