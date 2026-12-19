"""
app/services/ai_service.py
--------------------------
Multi-provider AI Gateway for BIMBA AI 2.0.
Strict provider fallback chain:
    1. Google Gemini (gemini-2.5-flash)
    2. Groq LPU (openai/gpt-oss-120b)
    3. OpenRouter Gateway (openrouter/free)

Handles missing/placeholder keys, timeouts, rate limits, and malformed JSON gracefully.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)

_PLACEHOLDER_PATTERNS = {
    "",
    "your-gemini-api-key",
    "your-groq-api-key",
    "your-openrouter-api-key",
    "changeme",
    "none",
    "null",
}


class AIGatewayUnavailableError(Exception):
    """Raised when all configured AI providers fail or no valid keys exist."""

    def __init__(self, message: str, attempts: Optional[List[Dict[str, str]]] = None):
        super().__init__(message)
        self.attempts = attempts or []


@dataclass
class AIGatewayResult:
    text: str
    provider: str
    model: str
    latency_ms: int
    attempts: List[Dict[str, str]] = field(default_factory=list)


def _is_valid_key(key: Optional[str]) -> bool:
    if not key:
        return False
    cleaned = key.strip()
    if cleaned.lower() in _PLACEHOLDER_PATTERNS:
        return False
    if cleaned.lower().startswith("your-"):
        return False
    return len(cleaned) >= 10


def extract_json_object(raw_text: str) -> Dict[str, Any]:
    """
    Robustly extract a JSON object from an LLM response that may include markdown code fences.
    """
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty AI response.")

    # Strip ```json ... ``` fences if present
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Try locating outermost { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start : end + 1]
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("AI output did not contain a valid JSON object.")


def sanitize_ai_error(message: str) -> str:
    """Strip any accidental API keys, bearer tokens, or query secrets from error strings."""
    cleaned = str(message or "").strip()
    cleaned = re.sub(r"([?&](?:key|api_key|token|secret)=)[^&\s]+", r"\1[REDACTED]", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", r"\1[REDACTED]", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:AIza|gsk_|sk-or-v1-|sk-)[A-Za-z0-9\-_]{10,}\b", "[REDACTED]", cleaned)
    return cleaned[:240]


class AIGateway:
    """Orchestrates LLM calls across Gemini -> Groq -> OpenRouter."""

    def __init__(self, timeout_seconds: float = 30.0):
        self.timeout = timeout_seconds
        self._runtime_config: Dict[str, Any] = {
            "provider_order": ["gemini", "groq", "openrouter"],
            "enabled_providers": {"gemini": True, "groq": True, "openrouter": True},
            "timeout_seconds": float(timeout_seconds),
            "rate_limit_per_min": 60,
        }
        self._event_sink: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None
        self._stats: Dict[str, Any] = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "fallback_count": 0,
            "last_provider": None,
            "last_status": None,
            "last_request_at": None,
            "providers": {
                "gemini": {"requests": 0, "successes": 0, "failures": 0, "total_latency_ms": 0},
                "groq": {"requests": 0, "successes": 0, "failures": 0, "total_latency_ms": 0},
                "openrouter": {"requests": 0, "successes": 0, "failures": 0, "total_latency_ms": 0},
            },
        }

    def set_runtime_config(self, config: Dict[str, Any]) -> None:
        """Apply validated admin runtime settings to the live fallback chain."""
        valid_ids = ["gemini", "groq", "openrouter"]
        raw_order = config.get("provider_order")
        if isinstance(raw_order, list):
            cleaned = [str(p).lower() for p in raw_order if str(p).lower() in valid_ids]
            for vid in valid_ids:
                if vid not in cleaned:
                    cleaned.append(vid)
            self._runtime_config["provider_order"] = cleaned
        raw_enabled = config.get("enabled_providers")
        if isinstance(raw_enabled, dict):
            self._runtime_config["enabled_providers"] = {
                vid: bool(raw_enabled.get(vid, True)) for vid in valid_ids
            }
        raw_timeout = config.get("timeout_seconds")
        if isinstance(raw_timeout, (int, float)) and 5 <= float(raw_timeout) <= 120:
            self.timeout = float(raw_timeout)
            self._runtime_config["timeout_seconds"] = float(raw_timeout)
        raw_rate = config.get("rate_limit_per_min")
        if isinstance(raw_rate, (int, float)) and 5 <= int(raw_rate) <= 300:
            self._runtime_config["rate_limit_per_min"] = int(raw_rate)

    def get_runtime_config(self) -> Dict[str, Any]:
        return {
            "provider_order": list(self._runtime_config["provider_order"]),
            "enabled_providers": dict(self._runtime_config["enabled_providers"]),
            "timeout_seconds": float(self._runtime_config["timeout_seconds"]),
            "rate_limit_per_min": int(self._runtime_config["rate_limit_per_min"]),
        }

    async def probe_provider(self, provider_id: str) -> Dict[str, Any]:
        """Run a lightweight connectivity test against a single configured provider."""
        pid = str(provider_id or "").strip().lower()
        dispatch = {
            "gemini": self._call_gemini,
            "groq": self._call_groq,
            "openrouter": self._call_openrouter,
        }
        fn = dispatch.get(pid)
        if not fn:
            raise ValueError(f"Unsupported provider: {provider_id}")
        try:
            res = await fn(
                system_prompt="Respond with a single word: OK",
                user_prompt="ping",
                expect_json=False,
            )
            await self._emit_telemetry({
                "provider": pid,
                "model": res.model,
                "status": "success",
                "latency_ms": int(res.latency_ms),
                "fallback_used": False,
                "attempt_count": 1,
                "attempts": [{"provider": pid, "status": "success"}],
                "error_reason": None,
                "expect_json": False,
                "is_health_probe": True,
                "created_at": datetime.now(timezone.utc),
            })
            return {
                "provider": pid,
                "model": res.model,
                "ok": True,
                "latency_ms": int(res.latency_ms),
                "message": f"{pid.title()} responded cleanly in {res.latency_ms}ms.",
            }
        except Exception as exc:
            reason = sanitize_ai_error(str(exc))
            await self._emit_telemetry({
                "provider": pid,
                "model": None,
                "status": "failed",
                "latency_ms": 0,
                "fallback_used": False,
                "attempt_count": 1,
                "attempts": [{"provider": pid, "status": "failed", "reason": reason}],
                "error_reason": reason,
                "expect_json": False,
                "is_health_probe": True,
                "created_at": datetime.now(timezone.utc),
            })
            return {
                "provider": pid,
                "model": None,
                "ok": False,
                "latency_ms": None,
                "message": reason,
            }

    def set_event_sink(self, sink: Optional[Callable[[Dict[str, Any]], Awaitable[None]]]) -> None:
        """Attach an optional async callback to persist sanitized AI request telemetry."""
        self._event_sink = sink

    def get_configured_providers(self) -> List[Dict[str, Any]]:
        """Return safe configuration flags (booleans & model IDs only — never keys)."""
        return [
            {
                "id": "gemini",
                "name": "Google Gemini",
                "model": "gemini-2.5-flash",
                "priority": 1,
                "configured": _is_valid_key(settings.GEMINI_API_KEY),
            },
            {
                "id": "groq",
                "name": "Groq LPU",
                "model": "openai/gpt-oss-120b",
                "priority": 2,
                "configured": _is_valid_key(settings.GROQ_API_KEY),
            },
            {
                "id": "openrouter",
                "name": "OpenRouter",
                "model": "openrouter/free",
                "priority": 3,
                "configured": _is_valid_key(settings.OPENROUTER_API_KEY),
            },
        ]

    def get_runtime_stats(self) -> Dict[str, Any]:
        """Return a snapshot of in-memory runtime AI gateway telemetry."""
        return {
            **self._stats,
            "providers": {k: dict(v) for k, v in self._stats["providers"].items()},
        }

    async def _emit_telemetry(self, event: Dict[str, Any]) -> None:
        self._stats["total_requests"] += 1
        self._stats["last_request_at"] = event.get("created_at")
        self._stats["last_status"] = event.get("status")
        if event.get("status") == "success":
            self._stats["successful_requests"] += 1
            self._stats["last_provider"] = event.get("provider")
            if event.get("fallback_used"):
                self._stats["fallback_count"] += 1
        else:
            self._stats["failed_requests"] += 1

        for att in event.get("attempts") or []:
            pname = str(att.get("provider") or "")
            pstat = self._stats["providers"].get(pname)
            if pstat is None:
                continue
            pstat["requests"] += 1
            if att.get("status") == "success":
                pstat["successes"] += 1
                pstat["total_latency_ms"] += int(event.get("latency_ms") or 0)
            else:
                pstat["failures"] += 1

        if self._event_sink is not None:
            try:
                await self._event_sink(event)
            except Exception as sink_exc:
                logger.debug("AI telemetry sink error (non-fatal): %s", sink_exc)

    async def _call_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        expect_json: bool = False,
    ) -> AIGatewayResult:
        api_key = settings.GEMINI_API_KEY
        if not _is_valid_key(api_key):
            raise RuntimeError("GEMINI_API_KEY is missing or placeholder.")

        t0 = time.perf_counter()
        model = "gemini-2.5-flash"
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            f"?key={api_key.strip()}"
        )

        generation_config: Dict[str, Any] = {"temperature": 0.2}
        if expect_json:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:300]}")
            data = resp.json()

        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini returned no candidates.")

        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        if not text:
            raise RuntimeError("Gemini returned empty text.")

        latency = int((time.perf_counter() - t0) * 1000)
        return AIGatewayResult(text=text, provider="gemini", model=model, latency_ms=latency)

    async def _call_groq(
        self,
        system_prompt: str,
        user_prompt: str,
        expect_json: bool = False,
    ) -> AIGatewayResult:
        api_key = settings.GROQ_API_KEY
        if not _is_valid_key(api_key):
            raise RuntimeError("GROQ_API_KEY is missing or placeholder.")

        t0 = time.perf_counter()
        model = "openai/gpt-oss-120b"
        url = "https://api.groq.com/openai/v1/chat/completions"

        payload: Dict[str, Any] = {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if expect_json:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code >= 400:
                raise RuntimeError(f"Groq HTTP {resp.status_code}: {resp.text[:300]}")
            data = resp.json()

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("Groq returned no choices.")
        text = (choices[0].get("message", {}).get("content") or "").strip()
        if not text:
            raise RuntimeError("Groq returned empty text.")

        latency = int((time.perf_counter() - t0) * 1000)
        return AIGatewayResult(text=text, provider="groq", model=model, latency_ms=latency)

    async def _call_openrouter(
        self,
        system_prompt: str,
        user_prompt: str,
        expect_json: bool = False,
    ) -> AIGatewayResult:
        api_key = settings.OPENROUTER_API_KEY
        if not _is_valid_key(api_key):
            raise RuntimeError("OPENROUTER_API_KEY is missing or placeholder.")

        t0 = time.perf_counter()
        model = "openrouter/free"
        url = "https://openrouter.ai/api/v1/chat/completions"

        payload: Dict[str, Any] = {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if expect_json:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://bimba-ai.local",
            "X-Title": "BIMBA AI 2.0",
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code >= 400:
                raise RuntimeError(f"OpenRouter HTTP {resp.status_code}: {resp.text[:300]}")
            data = resp.json()

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("OpenRouter returned no choices.")
        text = (choices[0].get("message", {}).get("content") or "").strip()
        if not text:
            raise RuntimeError("OpenRouter returned empty text.")

        latency = int((time.perf_counter() - t0) * 1000)
        return AIGatewayResult(text=text, provider="openrouter", model=model, latency_ms=latency)

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        expect_json: bool = False,
    ) -> AIGatewayResult:
        """
        Execute completion through Gemini -> Groq -> OpenRouter fallback chain.
        Raises AIGatewayUnavailableError if every provider fails.
        """
        attempts: List[Dict[str, str]] = []
        provider_map = {
            "gemini": self._call_gemini,
            "groq": self._call_groq,
            "openrouter": self._call_openrouter,
        }
        order = self._runtime_config.get("provider_order") or ["gemini", "groq", "openrouter"]
        enabled = self._runtime_config.get("enabled_providers") or {}
        providers = [(name, provider_map[name]) for name in order if name in provider_map and enabled.get(name, True)]
        if not providers:
            raise AIGatewayUnavailableError(
                "No AI Gateway providers are currently enabled.",
                attempts=[],
            )

        for name, fn in providers:
            try:
                result = await fn(system_prompt, user_prompt, expect_json=expect_json)
                if expect_json:
                    # Ensure JSON parses cleanly before accepting provider output
                    extract_json_object(result.text)
                final_attempts = attempts + [{"provider": name, "status": "success"}]
                result.attempts = final_attempts
                fallback_used = len(attempts) > 0
                logger.info("AI Gateway succeeded via %s (%s ms)", name, result.latency_ms)
                await self._emit_telemetry({
                    "provider": name,
                    "model": result.model,
                    "status": "success",
                    "latency_ms": int(result.latency_ms),
                    "fallback_used": fallback_used,
                    "attempt_count": len(final_attempts),
                    "attempts": final_attempts,
                    "error_reason": None,
                    "expect_json": bool(expect_json),
                    "created_at": datetime.now(timezone.utc),
                })
                return result
            except Exception as exc:
                reason = sanitize_ai_error(str(exc))
                attempts.append({"provider": name, "status": "failed", "reason": reason})
                logger.warning("AI Gateway provider '%s' failed: %s", name, reason)
                continue

        await self._emit_telemetry({
            "provider": None,
            "model": None,
            "status": "failed",
            "latency_ms": 0,
            "fallback_used": len(attempts) > 1,
            "attempt_count": len(attempts),
            "attempts": attempts,
            "error_reason": "All configured AI providers failed.",
            "expect_json": bool(expect_json),
            "created_at": datetime.now(timezone.utc),
        })
        raise AIGatewayUnavailableError(
            "All AI Gateway providers (Gemini, Groq, OpenRouter) are unavailable or failed.",
            attempts=attempts,
        )

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[Dict[str, Any], AIGatewayResult]:
        res = await self.generate(system_prompt, user_prompt, expect_json=True)
        parsed = extract_json_object(res.text)
        return parsed, res


# Shared singleton gateway instance
ai_gateway = AIGateway()
