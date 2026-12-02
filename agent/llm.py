"""Optional LLM. Everything works without a key; the LLM only writes short texts
(why a story matters, a learning path) and powers the "Ask" chat tab.
It never does arithmetic, dates or scheduling - those are tools."""

import os

from agent import store

try:
    from dotenv import load_dotenv
    load_dotenv(store.ROOT / ".env")
except ImportError:  # python-dotenv is in pyproject; this only matters outside uv
    pass
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODEL = os.environ.get("OPENAI_MODEL") or (
    "gemini-3.1-flash-lite" if os.environ.get("GEMINI_API_KEY") and not os.environ.get("OPENAI_API_KEY")
    else "gpt-5.4-mini"
)


def _api_key() -> str:
    return (os.environ.get("OPENAI_API_KEY") or os.environ.get("GEMINI_API_KEY") or "").strip()


def _base_url() -> str | None:
    url = os.environ.get("OPENAI_BASE_URL", "").strip()
    if url:
        return url
    if os.environ.get("GEMINI_API_KEY") and not os.environ.get("OPENAI_API_KEY"):
        return GEMINI_BASE_URL
    return None


def available() -> bool:
    return bool(_api_key())


def _is_gemini(base_url: str | None) -> bool:
    return bool(base_url and "generativelanguage.googleapis.com" in base_url)


def chat_model():
    from langchain_openai import ChatOpenAI
    base_url = _base_url()
    kwargs = {"model": MODEL, "api_key": _api_key(), "timeout": 60, "max_retries": 3}
    if base_url:
        kwargs["base_url"] = base_url
    if not _is_gemini(base_url):
        return ChatOpenAI(**kwargs)

    class _GeminiCompatChatOpenAI(ChatOpenAI):
        """Preserves Gemini 3.x extra_content (thought_signature) across tool-call turns."""

        def _create_chat_result(self, response, generation_info=None):
            res = super()._create_chat_result(response, generation_info)
            try:
                raw_choices = response.choices if hasattr(response, "choices") else response.get("choices", [])
                for gen, ch in zip(res.generations, raw_choices):
                    msg = ch.message if hasattr(ch, "message") else ch.get("message", {})
                    raw_tcs = (getattr(msg, "tool_calls", None)
                               or (msg.get("tool_calls") if isinstance(msg, dict) else None)
                               or [])
                    sigs = {}
                    for tc in raw_tcs:
                        tc_id = getattr(tc, "id", None) or (tc.get("id") if isinstance(tc, dict) else None)
                        extra = (getattr(tc, "extra_content", None)
                                 or (getattr(tc, "model_extra", None) or {}).get("extra_content")
                                 or (tc.get("extra_content") if isinstance(tc, dict) else None))
                        if tc_id and extra:
                            sigs[tc_id] = extra
                    if sigs:
                        gen.message.additional_kwargs["_gemini_tc_extra"] = sigs
            except Exception:
                pass
            return res

        def _get_request_payload(self, input_, *, stop=None, **kwargs):
            payload = super()._get_request_payload(input_, stop=stop, **kwargs)
            msgs = self._convert_input(input_).to_messages()
            sig_by_id = {}
            for m in msgs:
                sig_by_id.update((getattr(m, "additional_kwargs", None) or {}).get("_gemini_tc_extra") or {})
            for pm in payload.get("messages", []):
                for tc in pm.get("tool_calls") or []:
                    tc["extra_content"] = sig_by_id.get(
                        tc.get("id"),
                        {"google": {"thought_signature": "skip_thought_signature_validator"}},
                    )
            return payload

    return _GeminiCompatChatOpenAI(**kwargs)


def complete(prompt: str) -> str | None:
    """Returns the model's text, or None when no key / the call fails (callers fall back)."""
    if not available():
        return None
    try:
        return chat_model().invoke(prompt).content.strip()
    except Exception:
        return None
