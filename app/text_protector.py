from __future__ import annotations

import re
from dataclasses import dataclass


# Structures must survive byte-for-byte: URLs, emails, dimensions and SKUs.
_STRUCTURE_PATTERN = re.compile(
    r"https?://[^\s]+"
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    r"|(?<![A-Za-z0-9_])\d+(?:\.\d+)?\s*[xX×]\s*\d+(?:\.\d+)?(?![A-Za-z0-9_])"
    r"|(?<![A-Za-z0-9_-])(?=[A-Za-z0-9._/-]*[A-Za-z])(?=[A-Za-z0-9._/-]*\d)"
    r"[A-Za-z0-9]+(?:[._/-][A-Za-z0-9]+)+(?![A-Za-z0-9_-])",
    re.IGNORECASE,
)

# Bare numbers come last: glossary terms may contain one ("100% human hair",
# "20 Inches") and would otherwise be split before they could match.
_NUMBER_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])(?:[$€£¥]\s*)?\d+(?:[.,]\d+)*(?:\s*%)?(?![A-Za-z0-9_])",
    re.IGNORECASE,
)

_DIGITS_RE = re.compile(r"\d+(?:[.,]\d+)*")


def entity_present(entity: str, text: str) -> bool:
    """Checks that an entity survived translation.

    Exact match is required when it holds. Otherwise every digit group must
    still be there, which tolerates the harmless rewrites engines make
    (199 USD versus $199) while still catching a dropped number or SKU.
    """
    if not entity:
        return True
    if entity in text:
        return True
    digits = _DIGITS_RE.findall(entity)
    if not digits:
        return False
    return all(group in text for group in digits)


@dataclass(frozen=True)
class ProtectedText:
    text: str
    tokens: dict[str, str]
    # Glossary-locked tokens may legitimately disappear from a machine
    # translation. They degrade to a warning and a review hit instead of
    # failing the whole request.
    optional_tokens: frozenset[str] = frozenset()

    @property
    def placeholders(self) -> list[str]:
        return list(self.tokens)

    def restore(self, translated_text: str) -> tuple[str, list[str]]:
        # 相邻两个标记会被机翻粘成「[G0][G1]」，还原后就是「客户反馈」连写。
        restored = translated_text.replace("][", "] [")
        missing: list[str] = []
        for placeholder, original in self.tokens.items():
            if placeholder not in restored:
                if placeholder not in self.optional_tokens:
                    missing.append(placeholder)
                continue
            restored = _replace_placeholder(restored, placeholder, original)
        # 引擎会自作主张给标记续号：发出去 [T8]，拿回来 [T11]，按表替换永远
        # 对不上，标记就原样发到客户面前。任何残留标记都算锁定失败。
        # 没有发出过标记时不检查，避免把客户原文里的 "[T1]" 误判成泄漏。
        if self.tokens:
            for marker in _BRACKET_RE.findall(restored):
                if _looks_like_placeholder(marker) and marker not in missing:
                    missing.append(marker)
        return restored, missing

    def apply_to_glossary_value(self, value: str) -> str:
        protected_value = value
        for placeholder, original in self.tokens.items():
            protected_value = protected_value.replace(original, placeholder)
        return protected_value


def _latin_word_char(char: str) -> bool:
    """西文字母/数字才算「不能相邻」，中文原文里的字不需要补空格。"""
    return bool(char) and char.isascii() and char.isalnum()


def _replace_placeholder(text: str, placeholder: str, original: str) -> str:
    """还原标记，并在引擎吞掉空格时补回一个。

    机翻常把标记和相邻单词粘在一起（`Línea de implantaciónHemos`、
    `ClienteComentarios`），直接 replace 会把两个词拼成一个。只在左右
    确实是西文字母时补空格，中文方向不动。
    """

    def repl(match: re.Match[str]) -> str:
        left = text[match.start() - 1] if match.start() > 0 else ""
        right = text[match.end()] if match.end() < len(text) else ""
        lead = " " if _latin_word_char(original[:1]) and _latin_word_char(left) else ""
        tail = " " if _latin_word_char(original[-1:]) and _latin_word_char(right) else ""
        return lead + original + tail

    return re.sub(re.escape(placeholder), repl, text)


def _substitute(
    pattern: re.Pattern[str], text: str, tokens: dict[str, str]
) -> str:
    """Swap matches for short placeholders that survive machine translation.

    Long names get translated away: Aliyun turned [WIG_TOKEN_000] into
    [维格_标记_000] on a URL-only message. A single letter inside plain brackets
    survived every probe, including number-dense Spanish.
    """

    def replace(match: re.Match[str]) -> str:
        placeholder = f"[T{len(tokens)}]"
        tokens[placeholder] = match.group(0)
        return placeholder

    return pattern.sub(replace, text)


def protect_text(text: str) -> ProtectedText:
    tokens: dict[str, str] = {}
    working = _substitute(_STRUCTURE_PATTERN, text, tokens)
    working = _substitute(_NUMBER_PATTERN, working, tokens)
    return ProtectedText(working, tokens)


_TERM_PLACEHOLDER = "[G{index}]"
_ASCII_TERM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\s\-/'&.]*")


def _term_pattern(source: str) -> re.Pattern[str]:
    """Word-boundary match for Latin terms, plain substring for CJK."""
    if _ASCII_TERM_RE.fullmatch(source):
        # ASCII-only boundaries: \w also matches CJK in Python, which blocked
        # matches like "这款cap很紧" and left Chinese-adjacent digits exposed.
        return re.compile(
            rf"(?<![A-Za-z0-9_]){re.escape(source)}(?![A-Za-z0-9_])", re.IGNORECASE
        )
    return re.compile(re.escape(source))


def text_contains_term(text: str, source: str) -> bool:
    return bool(_term_pattern(source).search(text))


def primary_variant(translation: str) -> str:
    """Glossary entries carry alternates like '库存 / 现货'.

    Only the first option belongs in a sentence; splicing the whole value in
    would print the slash into the customer's message.
    """
    first = translation.split(" / ")[0].strip()
    return first or translation.strip()


_ENTITY_PLACEHOLDER = "[E{index}]"

_BRACKET_RE = re.compile(r"\[[^\[\]]{0,6}\]")
_SHAPE_RE = re.compile(r"^[TtGgEe]\d{1,3}$")
_CJK_IN_BRACKET_RE = re.compile(r"[\u3400-\u9fff]")


def _looks_like_placeholder(marker: str) -> bool:
    """[T0]/[G3] 是原样，[戈3]/[T11] 是引擎改写过的残骸，都算泄漏。

    客户原文里本来就有的方括号内容（["LH05"]、[备注]、[1]）不能算。
    """
    body = marker[1:-1]
    if not body or " " in body:
        return False
    if _SHAPE_RE.match(body):
        return True
    # 引擎会把标记译成汉字加数字，例如 [G3] -> [戈3]。
    return bool(_CJK_IN_BRACKET_RE.search(body)) and any(
        ch.isdigit() for ch in body
    )


def contains_placeholder(text: str) -> bool:
    """True when a placeholder-shaped marker is still sitting in the text."""
    return any(_looks_like_placeholder(m) for m in _BRACKET_RE.findall(text or ""))


def lock_entities(protected: ProtectedText, names: list[str]) -> ProtectedText:
    """Freeze brand, domain and platform names so nothing translates them."""
    text = protected.text
    tokens = dict(protected.tokens)
    locked = 0
    for name in sorted({n.strip() for n in names if n and n.strip()}, key=len, reverse=True):
        pattern = _term_pattern(name)
        if not pattern.search(text):
            continue
        placeholder = _ENTITY_PLACEHOLDER.format(index=locked)
        text = pattern.sub(placeholder, text)
        tokens[placeholder] = name
        locked += 1
    if not locked:
        return protected
    return ProtectedText(text, tokens, protected.optional_tokens)


def lock_terms(
    protected: ProtectedText, terms: list[dict]
) -> tuple[ProtectedText, list[dict], list[dict]]:
    """Replace glossary hits with placeholders bound to their approved wording.

    This is what makes term locking engine-agnostic: the engine never sees the
    term, so it cannot mistranslate it, and the restore step inserts the
    glossary wording verbatim. Returns the rewritten text, the terms that were
    locked, and the terms left for the model to apply on its own.
    """
    text = protected.text
    tokens = dict(protected.tokens)
    locked: list[dict] = []
    remaining: list[dict] = []

    for term in sorted(terms, key=lambda item: len(item.get("source") or ""), reverse=True):
        source = (term.get("source") or "").strip()
        translation = (term.get("translation") or "").strip()
        if not source or not translation:
            remaining.append(term)
            continue
        translation = primary_variant(translation)
        pattern = _term_pattern(source)
        if not pattern.search(text):
            remaining.append(term)
            continue
        placeholder = _TERM_PLACEHOLDER.format(index=len(locked))
        text = pattern.sub(placeholder, text)
        tokens[placeholder] = translation
        # placeholder 记下来：模型得知道 [G0] 里装的是个名词还是型号，
        # 否则它只能把占位符当哑变量硬塞进句子。
        # 这份对照是给模型看的，也只能是主译法；带上「/ 备选」它会照抄。
        locked.append(
            {
                **term,
                "translation": translation,
                "locked": True,
                "placeholder": placeholder,
            }
        )

    if not locked:
        return protected, locked, remaining

    optional = frozenset(
        _TERM_PLACEHOLDER.format(index=index) for index in range(len(locked))
    )
    return ProtectedText(text, tokens, optional), locked, remaining


_CJK_GAP_RE = re.compile(
    r"(?<=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])\s+(?=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])"
)


def collapse_repeated_values(text: str, values: list[str]) -> str:
    """把「Encaje Encaje」收成一个。

    模型偶尔先自己把术语译出来，又照着占位符写一遍，还原后就成了重复词。
    只处理锁定术语的原值，不动别的重复。
    """
    result = text
    for value in values:
        candidate = (value or "").strip()
        if len(candidate) < 3:
            continue
        pattern = re.compile(
            r"(?<!\w)(" + re.escape(candidate) + r")([,;]?\s+)\1(?!\w)",
            re.IGNORECASE,
        )
        previous = None
        while previous != result:
            previous = result
            result = pattern.sub(r"\1", result)
    return result


def match_sentence_case(text: str, values: list[str], target_language: str) -> str:
    """术语表里的值都是首字母大写，插到句子中间就成了「de Encaje」。

    西语、英语的普通名词在句中要小写；德语名词必须大写，中文不适用。
    """
    language = (target_language or "").lower()
    if language.startswith("de") or language.startswith("zh"):
        return text
    result = text
    for value in values:
        candidate = (value or "").strip()
        lowered = _sentence_form(candidate)
        if lowered == candidate:
            continue
        # 前面还有字（不是句首、不是句末标点之后）才需要降成小写。
        pattern = re.compile(r"(?<=[^\n.!?]\s)" + re.escape(candidate))
        result = pattern.sub(lambda _match: lowered, result)
    return result


def _sentence_form(value: str) -> str:
    """Human Hair -> human hair；U Part、HD 这类缩写不动。"""
    words = []
    for word in value.split(" "):
        core = word.strip(".,;:()")
        if core.isalpha() and len(core) > 1 and not core.isupper():
            word = word.replace(core, core[0].lower() + core[1:])
        words.append(word)
    return " ".join(words)


def tighten_cjk_spacing(text: str) -> str:
    """Drop spaces that machine translation leaves around restored tokens.

    Only whitespace sitting between two CJK characters is removed, so Latin
    words, numbers and placeholders keep their spacing.
    """
    return _CJK_GAP_RE.sub("", text)


def protect_pipeline(
    text: str, names: list[str] | None, terms: list[dict]
) -> tuple[ProtectedText, list[dict], list[dict]]:
    """Apply the protection layers in the order that keeps each one working.

    URLs, emails, dimensions and SKUs first: they must stay byte-identical, and
    locking a brand name inside a URL (newtimeshair.com) would break the URL
    match. Brand names next, then glossary terms, then bare numbers. Locking a
    term before numbers is what lets "100% human hair" match as a whole.

    Returns the protected text, the terms that were locked, and the terms left
    for the engine to honour on its own.
    """
    tokens: dict[str, str] = {}
    working = _substitute(_STRUCTURE_PATTERN, text, tokens)
    base = ProtectedText(working, tokens)
    if names:
        base = lock_entities(base, names)
    base, locked_terms, remaining_terms = lock_terms(base, terms)
    merged = dict(base.tokens)
    final_text = _substitute(_NUMBER_PATTERN, base.text, merged)
    return ProtectedText(final_text, merged, base.optional_tokens), locked_terms, remaining_terms
