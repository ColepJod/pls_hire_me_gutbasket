"""What the measured traffic would cost on Groq's paid plan. The one cost formula everything uses.

On the free plan we actually pay ₹0. Prices are for openai/gpt-oss-120b, the model of every
measured run, per 1M tokens, from Groq's model page (checked 12 Dec 2026; check again on the
day you report). USD_INR comes from .env.

cost (₹) = ((input - cached) × input price + cached × cached price + output × output price)
           ÷ 1,000,000 × USD_INR
input is usage.prompt_tokens, which already includes the cached tokens: they are charged once,
at the cached price, never at both prices.
"""
from brew_buddy import config

PRICED_MODEL = "openai/gpt-oss-120b"
PRICES_CHECKED = "2026-12-12"
INPUT_USD_PER_M = 0.33
CACHED_INPUT_USD_PER_M = 0.17
OUTPUT_USD_PER_M = 0.71


def cost_usd(input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    if not 0 <= cached_tokens <= input_tokens:
        raise ValueError(f"cached_tokens {cached_tokens} must be between 0 and input_tokens {input_tokens}")
    uncached = input_tokens - cached_tokens
    return (uncached * INPUT_USD_PER_M
            + cached_tokens * CACHED_INPUT_USD_PER_M
            + output_tokens * OUTPUT_USD_PER_M) / 1_000_000


def cost_inr(input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    return cost_usd(input_tokens, cached_tokens, output_tokens) * config.USD_INR
