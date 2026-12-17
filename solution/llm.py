"""Optional bounded HTTP LLM adapter with timeout, single retry, and deterministic fallback."""

import json
import sys
from typing import Any
import urllib.error
import urllib.request

from .config import Settings


def _post_json(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    """Perform bounded HTTP POST returning parsed JSON dict."""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    settings: Settings,
) -> tuple[dict[str, Any] | None, int, int, str]:
    """Call configured LLM expecting JSON response; fall back cleanly on any failure."""
    provider = settings.llm_provider.lower()
    if not provider or (provider != "ollama" and not settings.llm_api_key):
        return None, 0, 0, "deterministic-no-llm"

    model = settings.llm_model
    timeout = min(max(settings.llm_timeout_seconds, 1.0), 8.0)

    for attempt in range(2):
        try:
            if provider == "openai" or provider == "openai_compatible":
                base = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
                data = _post_json(
                    f"{base}/chat/completions",
                    {"Authorization": f"Bearer {settings.llm_api_key}"},
                    {
                        "model": model,
                        "temperature": 0,
                        "max_tokens": 350,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                    timeout,
                )
                content = data["choices"][0]["message"]["content"]
                usage = data.get("usage") or {}
                in_tok = int(usage.get("prompt_tokens") or 0)
                out_tok = int(usage.get("completion_tokens") or 0)
                return json.loads(content), in_tok, out_tok, model

            if provider == "ollama":
                base = (settings.llm_base_url or "http://localhost:11434").rstrip("/")
                data = _post_json(
                    f"{base}/api/chat",
                    {},
                    {
                        "model": model,
                        "stream": False,
                        "format": "json",
                        "options": {"temperature": 0, "num_predict": 350},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                    timeout,
                )
                content = data["message"]["content"]
                in_tok = int(data.get("prompt_eval_count") or 0)
                out_tok = int(data.get("eval_count") or 0)
                return json.loads(content), in_tok, out_tok, model

            if provider == "gemini":
                base = (
                    settings.llm_base_url
                    or "https://generativelanguage.googleapis.com/v1beta"
                ).rstrip("/")
                url = f"{base}/models/{model}:generateContent?key={settings.llm_api_key}"
                data = _post_json(
                    url,
                    {},
                    {
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                        "generationConfig": {
                            "temperature": 0,
                            "maxOutputTokens": 350,
                            "responseMimeType": "application/json",
                        },
                    },
                    timeout,
                )
                content = data["candidates"][0]["content"]["parts"][0]["text"]
                meta = data.get("usageMetadata") or {}
                in_tok = int(meta.get("promptTokenCount") or 0)
                out_tok = int(meta.get("candidatesTokenCount") or 0)
                return json.loads(content), in_tok, out_tok, model

            print(f"[llm] Unsupported LLM_PROVIDER={provider!r}; using deterministic fallback", file=sys.stderr)
            return None, 0, 0, "deterministic-no-llm"

        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
            if attempt == 0:
                continue
            print(f"[llm] Fallback to deterministic after error: {exc}", file=sys.stderr)
            return None, 0, 0, "deterministic-no-llm"

    return None, 0, 0, "deterministic-no-llm"
