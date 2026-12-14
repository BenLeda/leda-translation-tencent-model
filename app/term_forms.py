"""术语的可变形性：能不能跟着目标语言的语法变。

词库里两类东西混在一起，翻译时必须区别对待：

- 固定：13x4、$189、100%、HD、品牌名。插进句子就得一字不改，模型给它加冠词、
  变复数都是错。
- 可变形：蕾丝、中密、发际线这类名词短语。西语要接 de/con/la、德语要变格、
  英语要带冠词，硬贴进去就是错句——「Encaje malla frontal densidad media-alta」
  这种句子词全对，语法是烂的。

变形本身交给模型，这里只回答两件事：这个词归哪类、译文里的词头还在不在。
"""
from __future__ import annotations

import re
import unicodedata


_CJK = re.compile(r"[\u3400-\u9fff]")
# 数字、金额、百分比、尺寸分隔符：出现了就归入固定类。
_CODE_HINT = re.compile(r"[0-9$€¥%]")
_TOKEN_SPLIT = re.compile(r"[^0-9A-Za-z\u00c0-\u024f\u0400-\u04ff]+")
_PAREN = re.compile(r"[（(][^（）()]*[）)]")

# 词头少于 3 个字母时按整词比对，否则 "cap" 会匹配到 "capacity"。
_MIN_PREFIX = 5

# 德语形容词、西语名词都会跟着格和性变尾巴：Freier Scheitel 在句子里写成
# der freie Scheitel 是对的。比词时先把这些尾巴去掉，否则 review 会把
# 语法正确的译文判成丢术语。
_INFLECTIONS = ("ern", "em", "en", "er", "es", "e", "s", "n", "r", "m")

# 这些词出现与否不影响术语对不对：术语「Línea de implantación」里的 de，
# 换个说法写成「línea frontal de implantación」也得算命中。
_STOPWORDS = {
    "de", "del", "la", "el", "los", "las", "con", "y", "e", "en",
    "para", "por", "the", "of", "and", "a", "an", "with", "for", "to",
    "der", "die", "das", "des", "dem", "den", "mit", "und", "aus",
    "fur", "von", "im", "in",
}


def strip_accents(value: str) -> str:
    """Línea -> linea，方便比词头时不因重音符号漏判。"""
    decomposed = unicodedata.normalize("NFKD", value or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _tokens(value: str) -> list[str]:
    return [
        strip_accents(token).casefold()
        for token in _TOKEN_SPLIT.split(value or "")
        if token
    ]


def is_fixed(value: str, brand_names=()) -> bool:
    """这个术语能不能让模型按语法改形态。"""
    text = (value or "").strip()
    if not text:
        return True
    if _CODE_HINT.search(text):
        return True

    folded = strip_accents(text).casefold()
    tokens = set(_tokens(text))
    for name in brand_names or ():
        candidate = strip_accents(str(name or "")).casefold().strip()
        if candidate and (candidate == folded or candidate in tokens):
            return True

    letters = [ch for ch in text if ch.isalpha()]
    # HD、LACE、MOQ 这类缩写当成代号，不参与变形。
    if letters and len(letters) >= 2 and all(ch.isupper() for ch in letters):
        return True
    # LuvmeHair、iWig：中间冒出大写字母的连写，基本是品牌或型号。
    # 带连字符的复合词（Wear-and-Go-Perücke）不算，德语里它们照样要变格。
    if (
        " " not in text
        and "-" not in text
        and not _CJK.search(text)
        and any(ch.isupper() for ch in text[1:])
    ):
        return True
    return False


def head_word(value: str) -> str:
    """取术语值里真正不能换的那个词：densidad media-alta -> densidad。"""
    cleaned = _PAREN.sub(" ", (value or "").split("/")[0])
    for token in _tokens(cleaned):
        if not token.isdigit():
            return token
    return ""


def _content_tokens(value: str) -> list[str]:
    """术语里真正决定含义的词：densidad media-alta -> [densidad, media, alta]。"""
    cleaned = _PAREN.sub(" ", (value or "").split("/")[0])
    return [
        token
        for token in _tokens(cleaned)
        if len(token) >= 2 and not token.isdigit() and token not in _STOPWORDS
    ]


def _alternates(value: str) -> list[str]:
    return [part.strip() for part in (value or "").split("/") if part.strip()]


def _contains_verbatim(needle: str, haystack: str) -> bool:
    if not needle or not haystack:
        return False
    flat_needle = strip_accents(needle).casefold()
    flat_hay = strip_accents(haystack).casefold()
    if not _CJK.search(flat_needle):
        pattern = r"(?<![\w])" + re.escape(flat_needle) + r"(?![\w])"
        return re.search(pattern, flat_hay) is not None
    return flat_needle in flat_hay


def _token_present(token: str, hay: list[str]) -> bool:
    for other in hay:
        if other == token:
            return True
        if _same_stem(token, other):
            return True
        # 复数：encaje -> encajes、net -> nets、Spitzenfront -> Spitzenfronts
        if other in {token + "s", token + "es"} or token in {other + "s", other + "es"}:
            return True
        # densidades、Spitzenfrontbereich：术语词是译文词的前缀就算过。
        if len(token) >= _MIN_PREFIX and other.startswith(token):
            return True
    return False


def _same_stem(left: str, right: str) -> bool:
    """freier / freie、medianas / mediana：只差词尾时算同一个词。"""
    stem_left = _stem(left)
    return len(stem_left) >= 4 and stem_left == _stem(right)


def _stem(token: str) -> str:
    for suffix in _INFLECTIONS:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token


def term_present(value: str, translated: str, fixed: bool) -> bool:
    """译文里是否用了这个术语的标准译法。

    固定类要求原样出现；可变形类只要求词头在，冠词、介词、性数可以变。
    """
    hay = _tokens(translated)
    for alt in _alternates(value):
        if _contains_verbatim(alt, translated):
            return True
        if fixed:
            continue
        content = _content_tokens(alt)
        # 只认词头会把「densidad baja」判成「densidad media-alta」，密度档位
        # 恰恰是这个词的全部意思，所以每个实词都得在，顺序和词形不限。
        if content and all(_token_present(token, hay) for token in content):
            return True
    return False


_ADJECTIVE_ENDING = re.compile(r"(?:er|es|em|en|e)$")


def needs_free_inflection(value: str, language: str) -> bool:
    """德语形容词开头的术语不能硬锁。

    词库里存的是词典形（Freier Scheitel、Handgeknüpfter Topper），一旦换成
    占位符、译完再原样贴回去，句子里就固定成了错的词尾：der Handgeknüpfter
    Topper。这种词交给模型按冠词和格自己变，只当提示词给规范译法。
    """
    if language != "de":
        return False
    tokens = [token for token in (value or "").split() if token]
    if len(tokens) < 2:
        return False
    head, second = tokens[0], tokens[1]
    if _CODE_HINT.search(value or ""):
        return False
    return (
        head[:1].isupper()
        and second[:1].isupper()
        and _ADJECTIVE_ENDING.search(head) is not None
    )


_GERMAN_DETERMINERS = {
    "der", "die", "das", "den", "dem", "des", "ein", "eine",
    "einer", "einem", "einen", "eines", "beim", "im", "vom",
    "zum", "zur", "am", "mit", "aus", "für", "von", "bei",
    "auf", "in", "an", "um",
    # 指示冠词和物主冠词后面同样是弱变化，形容词一样小写。
    "diese", "dieser", "dieses", "diesen", "diesem",
    "jede", "jeder", "jedes", "jeden", "jedem",
    "keine", "keiner", "keines", "keinen", "keinem",
    "unsere", "unserer", "unseres", "unseren", "unserem",
    "ihre", "ihrer", "ihres", "ihren", "ihrem",
    "meine", "meiner", "meines", "meinen", "meinem",
}


# 名词的性看词尾：Tresse、Kappe、Perücke 这类以 -e 结尾的是阴性。
_FEMININE_ENDINGS = ("e", "ung", "heit", "keit", "schaft", "ion", "tät", "ik", "ie")
# 这些冠词后面一定是 -en。
_FORCED_EN = {"den", "dem", "des", "einen", "einem", "einer"}
# 介词后面要看名词的性，这里只保证小写，不动词尾。
_DATIVE_PREPOSITIONS = {
    "beim", "im", "vom", "zum", "zur", "am", "mit", "aus", "für",
    "von", "bei", "auf", "in", "an", "um",
}


def lowercase_german_adjectives(text: str, values) -> str:
    """der Freie Scheitel -> der freie Scheitel。

    词库给的是词典形，首字母大写是按词条写的。落到德语句子里，冠词后面的
    形容词要小写并按格变词尾：den Handgeknüpfte Topper -> den
    handgeknüpften Topper。
    """
    result = text
    for value in values:
        value = (value or "").strip()
        if not needs_free_inflection(value, "de"):
            continue
        tokens = value.split()
        head, rest = tokens[0], " ".join(tokens[1:])
        stem = _ADJECTIVE_ENDING.sub("", head) or head
        noun = tokens[-1].lower()
        feminine = any(noun.endswith(ending) for ending in _FEMININE_ENDINGS)
        pattern = re.compile(
            r"(?<![\wÄÖÜäöüß])"
            + re.escape(stem)
            + r"(er|en|em|es|e)?(\s+"
            + re.escape(rest)
            + r")(?![\wÄÖÜäöüß])"
        )
        pieces: list[str] = []
        last = 0
        for match in pattern.finditer(result):
            before = result[: match.start()].rstrip()
            words = before.split()
            previous = words[-1].lower() if words else ""
            if not before or before[-1] in ".:!?;" or previous not in _GERMAN_DETERMINERS:
                continue
            if previous in _FORCED_EN or (previous == "der" and feminine):
                ending = "en"
            elif previous in _DATIVE_PREPOSITIONS:
                ending = match.group(1) or ""
            else:
                ending = "e"
            word = stem + ending
            replacement = word[:1].lower() + word[1:] + match.group(2)
            pieces.append(result[last : match.start()])
            pieces.append(replacement)
            last = match.end()
        if pieces:
            pieces.append(result[last:])
            result = "".join(pieces)
    return result
