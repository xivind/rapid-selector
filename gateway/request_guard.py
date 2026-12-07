"""Remove request fields that would let a client change routing at OpenRouter, or turn on its paid extras.

LiteLLM forwards these fields from the request body: "extra_body" replaces the entry's
pinned provider object (host, fallbacks, zero data retention), and "models", "route" and
"transforms" are passed on to OpenRouter, where "models" is a fallback list that can reach
models outside the allowlist. "provider" and "fallbacks" are removed for the same reason.
The pin in config/gateway.yaml is the only routing.

OpenRouter's plugins ("plugins", with web search's "web_search_options" and "x_search_filter")
and its server tools (a "tools" entry whose type starts with "openrouter:") run at OpenRouter and
are charged per use, on top of the tokens, so LiteLLM does not record them (principle 1); some
call other models. Function tools pass: the client runs them. Loaded by LiteLLM as a callback.
"""

from litellm.integrations.custom_logger import CustomLogger

ROUTING_FIELDS = ("extra_body", "provider", "models", "route", "transforms", "fallbacks")
PAID_FIELDS = ("plugins", "web_search_options", "x_search_filter")


class RequestGuard(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        for field in ROUTING_FIELDS + PAID_FIELDS:
            data.pop(field, None)
        if isinstance(data.get("tools"), list):
            data["tools"] = [t for t in data["tools"]
                             if not (isinstance(t, dict) and str(t.get("type", "")).startswith("openrouter:"))]
            if not data["tools"]:
                data.pop("tools")
                data.pop("tool_choice", None)
        return data


request_guard = RequestGuard()
