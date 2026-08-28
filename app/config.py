"""
All tunable constants live here, and only here.
Money is NEVER stored or computed as float — everything is integer
"micros" (1 unit = 1 / 1,000,000 of a US dollar) until the very last
step, where it's formatted for display.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./billing.db")

# ---------------------------------------------------------------------------
# Stripe (TEST MODE ONLY)
# ---------------------------------------------------------------------------
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PRO_PRICE_ID = os.getenv("STRIPE_PRO_PRICE_ID", "")
CHECKOUT_SUCCESS_URL = os.getenv("CHECKOUT_SUCCESS_URL", "http://localhost:8000/success")
CHECKOUT_CANCEL_URL = os.getenv("CHECKOUT_CANCEL_URL", "http://localhost:8000/cancel")

# ---------------------------------------------------------------------------
# Plan quotas (per calendar month)
# ---------------------------------------------------------------------------
PLAN_QUOTAS = {
    "free": {
        "api_calls": 1_000,
        "ai_tokens": 100_000,
    },
    "pro": {
        "api_calls": 50_000,
        "ai_tokens": 5_000_000,
    },
}

# ---------------------------------------------------------------------------
# Pricing — integer micros per 1,000 units. 1,000,000 micros = $1.00
#
# These numbers are illustrative "demo" pricing, deliberately modeled after
# real-world AI-provider pricing shapes (see Section 13 of the capstone
# brief): cached input is cheaper than fresh input, and reasoning tokens are
# billed at the OUTPUT rate, not as their own category.
# ---------------------------------------------------------------------------
PRICE_MICROS_PER_1K = {
    "input_tokens": 150,          # $0.00015 / token  -> $0.15 / 1k
    "cached_input_tokens": 75,    # half price of fresh input
    "output_tokens": 600,         # $0.0006 / token -> $0.60 / 1k
    # reasoning_tokens intentionally has NO entry: it is billed at the
    # output_tokens rate. Encoding this as "no separate constant" is
    # deliberate — it prevents anyone from accidentally adding a distinct
    # reasoning rate later and double-defining the rule.
}

# Flat illustrative per-call price, used only for the /usage cost rollup
# display (API-call usage itself is gated by quota, not metered billing,
# since Pro/Free are flat-fee subscription plans in this capstone's scope).
PRICE_MICROS_PER_API_CALL = 1_000  # $0.001 / call

# ---------------------------------------------------------------------------
# Idempotency / misc
# ---------------------------------------------------------------------------
USAGE_TYPES = ("api_call", "ai_tokens")
