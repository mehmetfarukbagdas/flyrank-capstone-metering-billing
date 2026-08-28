from app.services.pricing import calculate_ai_token_cost_micros, calculate_api_call_cost_micros
from app.config import PRICE_MICROS_PER_1K, PRICE_MICROS_PER_API_CALL


def test_fresh_input_cost():
    cost = calculate_ai_token_cost_micros(input_tokens=1000)
    assert cost == PRICE_MICROS_PER_1K["input_tokens"]


def test_cached_input_is_cheaper_than_fresh_input():
    fresh = calculate_ai_token_cost_micros(input_tokens=1000)
    cached = calculate_ai_token_cost_micros(cached_input_tokens=1000)
    assert cached < fresh


def test_reasoning_tokens_priced_as_output():
    reasoning_cost = calculate_ai_token_cost_micros(reasoning_tokens=1000)
    output_cost = calculate_ai_token_cost_micros(output_tokens=1000)
    assert reasoning_cost == output_cost == PRICE_MICROS_PER_1K["output_tokens"]


def test_categories_are_not_flatly_summed():
    # 1000 input + 1000 cached + 1000 output must NOT equal 3000 * any single rate
    mixed = calculate_ai_token_cost_micros(
        input_tokens=1000, cached_input_tokens=1000, output_tokens=1000
    )
    expected = (
        PRICE_MICROS_PER_1K["input_tokens"]
        + PRICE_MICROS_PER_1K["cached_input_tokens"]
        + PRICE_MICROS_PER_1K["output_tokens"]
    )
    assert mixed == expected
    assert mixed != 3 * PRICE_MICROS_PER_1K["input_tokens"]


def test_full_breakdown_matches_pinned_constants():
    cost = calculate_ai_token_cost_micros(
        input_tokens=2000,
        cached_input_tokens=4000,
        output_tokens=500,
        reasoning_tokens=300,
    )
    expected = (
        (2000 * PRICE_MICROS_PER_1K["input_tokens"]) // 1000
        + (4000 * PRICE_MICROS_PER_1K["cached_input_tokens"]) // 1000
        + ((500 + 300) * PRICE_MICROS_PER_1K["output_tokens"]) // 1000
    )
    assert cost == expected


def test_api_call_cost_is_linear():
    assert calculate_api_call_cost_micros(10) == 10 * PRICE_MICROS_PER_API_CALL


def test_no_floats_involved():
    cost = calculate_ai_token_cost_micros(input_tokens=1, output_tokens=1)
    assert isinstance(cost, int)
