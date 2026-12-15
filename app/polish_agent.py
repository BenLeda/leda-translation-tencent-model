from __future__ import annotations

import hashlib
import re
import time
from collections import OrderedDict
from dataclasses import dataclass

from app.errors import ProviderError
from app.llm_client import ChatClient
from app.text_protector import contains_placeholder, entity_present, protect_text


TONES = ("direct", "neutral-business", "apologetic")
DEFAULT_TONE = "neutral-business"

# Only Chinese source text gets polished. Customer-facing Chinese replies are
# what carry tone; an incoming foreign message translated to Chinese is read by
# a human agent, so polishing it only adds latency.
POLISHABLE_SOURCES = {"zh-CN"}
POLISHABLE_TARGETS = {"en", "es"}

_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_PROMISE_RE = re.compile(
    # 100% is a product spec (100% human hair), not a promise, so it is absent
    # here on purpose.
    r"\b(guarantee[sd]?|warranty|refund[esd]?|lifetime)\b|free of charge",
    re.IGNORECASE,
)

_TONE_PROFILES = {
    "direct": (
        "Quote, spec, stock or lead-time replies. Lead with the answer and the "
        "number, then at most one supporting sentence. No filler, no small talk."
    ),
    "neutral-business": (
        "Default business reply. Plain statement plus one clear next action. "
        "Courteous but not chatty; no stacked pleasantries."
    ),
    "apologetic": (
        "Complaints, delays, wrong items, refunds. Open with a short apology, "
        "confirm the facts, then state the next step. Never promise a "
        "compensation amount, a refund or a delivery date."
    ),
}

_SYSTEM_PROMPT = """You adjust the tone of an already translated customer-service message for a wig and hair-product export company.

You are NOT translating. The input already contains the final translation. Rewrite it only as much as needed to match the tone baseline, keeping the meaning identical.

Hard rules:
- Keep every number, price, date, size, SKU, link and email exactly as written.
- Keep every product term exactly as written; never swap it for a synonym.
- Never add facts, promises, discounts, lead times or guarantees that are not in the input.
- Never remove information.
- Keep the input language. Do not translate.
- Return only the rewritten message: no quotes, no labels, no explanations, no markdown.

What you may change: modal verbs and politeness level, greeting and salutation, connectives, sentence splitting, an omitted subject or tense, word order that does not reorder the facts."""


@dataclass(frozen=True)
class PolishResult:
    text: str
    applied: bool
    tone: str
    reason: str | None = None
    latency_ms: int = 0

    @property
    def skipped(self) -> bool:
        return not self.applied


class PolishAgent:
    """Constrained post-translation tone polish.

    Polishing is a rewrite, not a translation, and it is always optional: any
    guard failure, timeout or provider error returns the untouched machine
    translation so the caller never waits for it.
    """

    def __init__(
        self,
        client: ChatClient | None,
        *,
        enabled: bool = False,
        timeout_seconds: float = 0.8,
        max_chars: int = 200,
        max_growth: float = 1.30,
        temperature: float = 0.2,
        min_chars: int = 0,
        cache_size: int = 512,
        cache_ttl_seconds: float = 3600.0,
    ):
        self.client = client
        self.enabled = enabled
        self.timeout_seconds = timeout_seconds
        self.max_chars = max_chars
        self.max_growth = max_growth
        self.temperature = temperature
        # 客服话术重复率很高：同样的中文配同样的机翻，第二次不该再等 1.5 秒。
        self.min_chars = max(0, min_chars)
        self.cache_size = max(0, cache_size)
        self.cache_ttl_seconds = max(0.0, cache_ttl_seconds)
        self._cache: "OrderedDict[str, tuple[float, PolishResult]]" = OrderedDict()

    def _cache_key(self, source_text: str, translated_text: str, tone: str, target: str) -> str:
        raw = "\x1f".join(
            [target, tone, source_text.strip(), translated_text.strip(), self.model_name]
        )
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    @property
    def model_name(self) -> str:
        return str(getattr(self.client, "model", "") or "")

    def _cache_get(self, key: str) -> PolishResult | None:
        if not self.cache_size:
            return None
        entry = self._cache.get(key)
        if entry is None:
            return None
        stored_at, result = entry
        if time.time() - stored_at > self.cache_ttl_seconds:
            self._cache.pop(key, None)
            return None
        self._cache.move_to_end(key)
        return result

    def _cache_put(self, key: str, result: PolishResult) -> None:
        if not self.cache_size:
            return
        self._cache[key] = (time.time(), result)
        self._cache.move_to_end(key)
        while len(self._cache) > self.cache_size:
            self._cache.popitem(last=False)

    @property
    def ready(self) -> bool:
        if not self.enabled or self.client is None:
            return False
        return bool(getattr(self.client, "is_configured", False))

    async def polish(
        self,
        *,
        source_text: str,
        translated_text: str,
        source_language: str,
        target_language: str,
        tone: str = DEFAULT_TONE,
        glossary_terms: list[dict] | tuple[dict, ...] = (),
    ) -> PolishResult:
        started = time.perf_counter()
        tone = tone if tone in TONES else DEFAULT_TONE

        def skip(reason: str) -> PolishResult:
            return PolishResult(
                text=translated_text,
                applied=False,
                tone=tone,
                reason=reason,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )

        if not self.enabled:
            return skip("polish_disabled")
        if (
            source_language not in POLISHABLE_SOURCES
            or target_language not in POLISHABLE_TARGETS
        ):
            return skip("direction_not_supported")
        if not self.ready:
            return skip("polish_not_configured")
        if not translated_text.strip():
            return skip("empty_input")
        if contains_placeholder(translated_text):
            # 上游占位符没还原干净。再润色一次只会把 [T3] 一起改写成别的样子，
            # 交给人工比冒险替换安全。
            return skip("placeholder_leak")
        if self.min_chars and len(source_text.strip()) < self.min_chars:
            # 一句 "好的，马上安排" 润色出来的东西和机翻几乎一样，不值得等。
            return skip("text_too_short")
        if len(source_text) > self.max_chars:
            return skip("text_too_long")

        cache_key = self._cache_key(source_text, translated_text, tone, target_language)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return PolishResult(
                text=cached.text,
                applied=cached.applied,
                tone=cached.tone,
                reason="cache",
                latency_ms=0,
            )

        system_prompt = _SYSTEM_PROMPT + "\n\nTone baseline: " + _TONE_PROFILES[tone]
        user_text = "\n".join(
            [
                "Original message (Chinese, reference only, do not output):",
                source_text,
                "",
                "Machine translation to rewrite:",
                translated_text,
            ]
        )

        try:
            output = await self.client.complete(
                system_prompt,
                user_text,
                timeout_seconds=self.timeout_seconds,
                temperature=self.temperature,
            )
        except ProviderError as exc:
            return skip(exc.code)
        except Exception:  # noqa: BLE001 - polish must never break translation
            return skip("polish_failed")

        output = output.strip()
        if contains_placeholder(output):
            return skip("placeholder_leak")
        problem = self._guard(
            source_text=source_text,
            translated_text=translated_text,
            output=output,
            target_language=target_language,
            glossary_terms=glossary_terms,
        )
        if problem:
            return skip(problem)
        if output == translated_text.strip():
            unchanged = skip("unchanged")
            self._cache_put(cache_key, unchanged)
            return unchanged
        result = PolishResult(
            text=output,
            applied=True,
            tone=tone,
            reason=None,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        self._cache_put(cache_key, result)
        return result

    def _guard(
        self,
        *,
        source_text: str,
        translated_text: str,
        output: str,
        target_language: str,
        glossary_terms,
    ) -> str | None:
        """Returns a skip reason when the rewrite is not safe to ship."""
        for entity in protect_text(source_text).tokens.values():
            if not entity_present(entity, output):
                return "entity_changed"

        for term in glossary_terms:
            translation = str(term.get("translation") or "").strip()
            if not translation:
                continue
            if translation in translated_text and translation not in output:
                return "term_changed"

        if _PROMISE_RE.search(output) and not _PROMISE_RE.search(translated_text):
            return "promise_added"

        if target_language in {"en", "es"} and _CJK_RE.search(output):
            return "wrong_language"

        # Length is the last check: it is the bluntest signal, so specific
        # violations above are reported first and stay diagnosable.
        if len(output) > len(translated_text.strip()) * self.max_growth:
            return "too_verbose"

        return None
