"""
Money math. Everything here is integer arithmetic in "micros"
(1,000,000 micros == $1.00). No floats touch a money value, ever.

The three encoded rules (Section 6 / Section 13 of the brief):
  1. Cached input tokens are cheaper than fresh input tokens.
  2. Reasoning tokens are billed at the OUTPUT rate — they are not a
     separate, addable category.
  3. Categories cannot simply be summed with one flat rate; each has its
     own price, applied independently, then summed as money (not as tokens).
"""
from app.config import PRICE_MICROS_PER_1K, PRICE_MICROS_PER_API_CALL


def calculate_ai_token_cost_micros(
    input_tokens: int = 0,
    cached_input_tokens: int = 0,
    output_tokens: int = 0,
    reasoning_tokens: int = 0,
) -> int:
    """Returns total cost in integer micros for one AI usage event.

    Reasoning tokens are folded into the output bucket BEFORE pricing,
    per the pricing rule that reasoning is billed as output, not as its
    own category.
    """
    billed_output_tokens = output_tokens + reasoning_tokens

    input_cost = (input_tokens * PRICE_MICROS_PER_1K["input_tokens"]) // 1000
    cached_cost = (cached_input_tokens * PRICE_MICROS_PER_1K["cached_input_tokens"]) // 1000
    output_cost = (billed_output_tokens * PRICE_MICROS_PER_1K["output_tokens"]) // 1000

    return input_cost + cached_cost + output_cost


def calculate_api_call_cost_micros(quantity: int) -> int:
    return quantity * PRICE_MICROS_PER_API_CALL


def micros_to_dollars_str(micros: int) -> str:
    dollars = micros / 1_000_000
    return f"${dollars:,.6f}"
