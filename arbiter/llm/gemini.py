"""Gemini provider over the REST API.

Deliberately not using the google-genai SDK. Reasons:
  - exact control over the request body, which the cache key depends on
  - usageMetadata gives us real token counts, which the budget governor needs
  - one less dependency to break; the REST shape is stable
  - Groq / OpenRouter are OpenAI-compatible, so a second provider is a small
    sibling file rather than a second SDK
"""

from __future__ import annotations

import json
import time
from typing import Any, Optional

import httpx

from arbiter.llm.base import (
    LLMResponse,
    QuotaExhaustedError,
    RateLimitError,
    TransientError,
    Usage,
)

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"


def _classify_429(body: str) -> tuple[str, Optional[float], str]:
    """Tell a per-minute rate limit apart from a spent daily quota.

    This distinction decides whether a key is retried in a few seconds or
    retired for the rest of the day, and getting it wrong is expensive in both
    directions. It was wrong here, in a way worth recording: the original
    check searched the response text for the word "quota" and treated a hit as
    daily exhaustion. Google's per-*minute* message also contains that word
    ("Quota exceeded for quota metric ..."), so the first burst of requests
    that outran the free tier's requests-per-minute allowance retired the only
    key available, and every task-run after it was recorded as a failure. 905
    of 996 rows in the first sweep were that one misreading.

    The reliable signal is the quota id, not the prose: Google names the
    offending limit in `error.details[].violations[].quotaId`, where a daily
    limit contains "PerDay" and a per-minute limit contains "PerMinute".
    Anything unrecognised is treated as a rate limit, because the cost of
    waiting on a live key is a few seconds and the cost of retiring one is the
    rest of the sweep.

    Returns (kind, retry_after_seconds, short description).
    """
    try:
        error = json.loads(body).get("error", {})
    except (json.JSONDecodeError, AttributeError):
        return "rate", None, "unparseable 429 body"

    ids: list[str] = []
    retry_after: Optional[float] = None
    for detail in error.get("details", []) or []:
        for violation in detail.get("violations", []) or []:
            ids.append(
                str(violation.get("quotaId") or violation.get("quotaMetric") or "")
            )
        delay = detail.get("retryDelay")
        if isinstance(delay, str) and delay.endswith("s"):
            try:
                retry_after = float(delay[:-1])
            except ValueError:
                pass

    joined = " ".join(ids)
    lowered = joined.lower()
    if "perday" in lowered or "per day" in error.get("message", "").lower():
        return "daily", retry_after, joined or "per-day limit"
    if "perminute" in lowered:
        return "rate", retry_after, joined or "per-minute limit"
    return "rate", retry_after, joined or "unattributed 429"


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-flash-lite-latest",
        timeout: float = 60.0,
        label: str = "",
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        # label identifies WHICH key this is (gautam/chirag/aniket) in logs,
        # without ever putting the key itself in a log line
        self.label = label or f"{self.name}:{model}"
        self._client = httpx.Client(timeout=timeout)

    def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        schema: Optional[dict[str, Any]] = None,
        temperature: float = 0.0,
        max_output_tokens: int = 2048,
        seed: Optional[int] = None,
    ) -> LLMResponse:
        gen_config: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
        }
        if schema is not None:
            # Structured output enforced by schema, not by asking nicely in the
            # prompt. Malformed JSON stops being a failure mode we handle.
            gen_config["responseMimeType"] = "application/json"
            gen_config["responseSchema"] = schema
        if seed is not None:
            gen_config["seed"] = seed

        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}

        url = f"{API_ROOT}/{self.model}:generateContent"
        started = time.perf_counter()
        try:
            resp = self._client.post(
                url, json=body, headers={"x-goog-api-key": self.api_key}
            )
        except httpx.TimeoutException as exc:
            raise TransientError(f"{self.label}: timeout") from exc
        except httpx.HTTPError as exc:
            raise TransientError(f"{self.label}: {exc}") from exc
        latency_ms = (time.perf_counter() - started) * 1000

        if resp.status_code == 429:
            kind, retry_after, note = _classify_429(resp.text)
            if kind == "daily":
                raise QuotaExhaustedError(f"{self.label}: daily quota exhausted ({note})")
            raise RateLimitError(
                f"{self.label}: rate limited ({note})", retry_after=retry_after
            )
        if resp.status_code >= 500:
            raise TransientError(f"{self.label}: http {resp.status_code}")
        if resp.status_code != 200:
            raise TransientError(f"{self.label}: http {resp.status_code} {resp.text[:200]}")

        data = resp.json()
        candidates = data.get("candidates") or []
        text = ""
        finish = ""
        if candidates:
            finish = candidates[0].get("finishReason", "")
            for part in candidates[0].get("content", {}).get("parts", []):
                text += part.get("text", "")

        um = data.get("usageMetadata", {})
        usage = Usage(
            prompt_tokens=um.get("promptTokenCount", 0),
            completion_tokens=um.get("candidatesTokenCount", 0),
        )

        return LLMResponse(
            text=text,
            usage=usage,
            model=self.model,
            provider=self.label,
            cached=False,
            latency_ms=latency_ms,
            finish_reason=finish,
        )

    def close(self) -> None:
        self._client.close()
