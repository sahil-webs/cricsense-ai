"""The only file that talks to an LLM. LiteLLM gives every provider the same interface,
so changing model means changing LLM_MODEL, not the code."""

import os


class NotConfigured(RuntimeError):
    pass


def chat(messages: list[dict], tools: list[dict] | None = None):
    """Return (message, usage). Retries short failures, then tries LLM_FALLBACK if it is set."""
    model = os.environ.get("LLM_MODEL")
    if not model:
        raise NotConfigured("Set LLM_MODEL and your provider's API key. See README.")
    import litellm  # slow import, so only when needed

    litellm.drop_params = True  # skip settings a provider does not support
    fallback = os.environ.get("LLM_FALLBACK")
    reply = litellm.completion(
        model=model, messages=messages, tools=tools, temperature=0,
        max_tokens=4000,  # some models spend part of this on thinking before they answer
       
        timeout=45, num_retries=2, fallbacks=[fallback] if fallback else None)
    try:
        cost = litellm.completion_cost(reply)
    except Exception:  # price unknown for this model
        cost = None
    usage = {"tokens_in": reply.usage.prompt_tokens, "tokens_out": reply.usage.completion_tokens, "cost_usd": cost}
    return reply.choices[0].message.model_dump(exclude_none=True), usage
