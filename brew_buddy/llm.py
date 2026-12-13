"""One Groq chat call. Token counts come only from response.usage, never from a tokenizer."""
import logging

from groq import Groq

from brew_buddy import config

log = logging.getLogger("brew_buddy")
_client: Groq | None = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        config.require_api_key()
        # max_retries=0: the SDK retries 429s by itself by default, sleeping inside the
        # caller's timer. runner.retry_on_rate_limit re-runs the whole question instead.
        _client = Groq(max_retries=0)
    return _client


def call_llm(system: str, user: str, model: str) -> tuple[str, int, int, int]:
    """Return (text, input_tokens, cached_tokens, output_tokens).

    input_tokens is usage.prompt_tokens: ALL input, the cached part included.
    output_tokens is usage.completion_tokens, which includes GPT-OSS's (billed) reasoning.
    """
    response = _get_client().chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
        reasoning_effort=config.REASONING_EFFORT,
        include_reasoning=False,
        temperature=config.TEMPERATURE,
        seed=config.SEED,
        max_completion_tokens=config.MAX_COMPLETION_TOKENS,
    )
    choice = response.choices[0]
    text = choice.message.content or ""
    if not text.strip() or choice.finish_reason == "length":
        log.warning("answer is %s (finish_reason=%s): if this repeats, raise MAX_COMPLETION_TOKENS",
                    "empty" if not text.strip() else "cut off", choice.finish_reason)
    usage = response.usage
    return text, usage.prompt_tokens, _cached_tokens(usage), usage.completion_tokens


def _cached_tokens(usage) -> int:
    """The cached part of the prompt, as Groq reports it in usage.prompt_tokens_details.

    It is a part of usage.prompt_tokens, not an extra on top of it. Groq sends
    prompt_tokens_details = null when nothing is cached (seen on short prompts): that is 0.
    """
    details = usage.prompt_tokens_details
    cached = (details.cached_tokens or 0) if details is not None else 0
    if cached > usage.prompt_tokens:
        # Then the field doesn't mean "part of the input" and every cost would be wrong:
        # stopping the run is better than filing numbers we can't trust.
        raise ValueError(f"cached_tokens {cached} > prompt_tokens {usage.prompt_tokens}")
    return cached
