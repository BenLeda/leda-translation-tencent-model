"""用 b2bcs 重拉的全量会话扩充 inbound-real 入站评测集。

输入是仓库外的 ``.local/pull_<日期>/messages.jsonl``（含客户 PII，不入库），
输出只把脱敏后的正文、派生术语和实体写进 ``eval/eval_inbound_real.json``。

用法::

    ./.venv/Scripts/python.exe scripts/extend_inbound_real.py --dry-run
    ./.venv/Scripts/python.exe scripts/extend_inbound_real.py --write

清洗规则：

* 只取 ``direction=in`` 且有正文的客户消息；同一会话 30 分钟内的连续消息合成一轮
  （客户习惯把一句话拆成多条发）。
* 去掉已入集的正文、与客服出站消息重复的“引用回复”、纯链接、非拉丁文字为主的消息。
* 邮箱、链接、社媒账号、电话、7 位以上数字、街道地址一律脱敏；命中姓名/品牌自述
  模式的消息直接丢弃，不做猜测式替换。
* 语言以检测器为主，但法语/德语/意大利语/葡萄牙语/土耳其语标记词可以纠正或淘汰误判。
* 每个会话最多保留 ``--max-per-conv`` 条（默认 2），避免单个话痨客户占满比例。
* ``expected_terms`` 由词库自动标出，``human_review`` 留空，状态仍是待人工确认。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.glossary_service import GlossaryService  # noqa: E402
from app.language_detector import LanguageDetector  # noqa: E402
from app.text_protector import protect_text  # noqa: E402
from scripts.build_eval_set import (  # noqa: E402
    SCENE_TONE,
    classify_scene,
    meaningful_terms,
    normalise_for_match,
    scene_evidence,
)

GLOSSARY_PATH = ROOT / "resources" / "cleaned" / "glossary.json"
EVAL_PATH = ROOT / "eval" / "eval_inbound_real.json"

SUPPORTED_LANGUAGES = ("en", "es", "de", "fr")
MIN_CHARS = 40
MAX_CHARS = 700
TURN_GAP_MINUTES = 30

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
# 不带协议头的域名也算联系方式，例如 Styledbysabina.com。
DOMAIN = re.compile(
    r"\b(?:[a-z0-9-]+\.)+(?:com|net|org|shop|store|co|io|br|uk|de|es|fr|it|info|biz|hair)\b",
    re.IGNORECASE,
)
SOCIAL = re.compile(
    r"(?i)\b(?:ig|insta|instagram|telegram|tiktok|snap|snapchat|fb|facebook|whatsapp)\b"
    r"\s*[:：]?\s*@?[\w.\-]{2,}"
)
AT_HANDLE = re.compile(r"(?<![\w.])@[\w.\-]{2,}")
PHONE = re.compile(r"(?<![\d./-])\+?\d[\d\s().\-]{7,}\d(?![\d.])")
LONG_ID = re.compile(r"(?<!\d)\d{7,}(?!\d)")
# 订单号经常只有 5-6 位，单靠位数识别不到，需要看上下文。
ORDER_NO = re.compile(
    r"(?i)\b(?:order|pedido|bestellung|commande)\s*"
    r"(?:number|no\.?|num(?:ber|mero|\u00e9ro)?|n[\u00b0\u00ba]|#)?\s*(?:is|es|:)?\s*\d{4,}\b"
)
STREET = re.compile(
    r"(?i)\b(?:\d{1,4}\s+[A-ZÄÖÜ][\w'’\-]+(?:\s+[A-ZÄÖÜ][\w'’\-]+)?\s+"
    r"(?:street|st\.?|avenue|ave\.?|road|rd\.?|boulevard|blvd\.?|lane|calle|straße|str\.?|rue|via|viale|piazza|plaza)\b"
    r"|(?:calle|straße|str\.?|rue|via)\s+[A-ZÄÖÜ][\w'’\-]+(?:\s+[A-ZÄÖÜ][\w'’\-]+)?\s+\d{1,4})\b"
)

# 这些句子通常带客户姓名/品牌，自动脱敏容易漏，直接丢弃最稳。
# 德语所有名词都大写，"Ich bin Gewerbekunde" 不是姓名，所以德语只认
# "ich heiße" / "mein Name ist" 这类明确自述。
IDENTITY_PATTERNS = re.compile(
    r"(?i:my name is|my name's|mi nombre es|me llamo|ich hei\u00dfe|je m'appelle|this is|"
    r"i'm called|i am called|call me|called|named)\s+[A-ZÄÖÜÁÉÍÓÚÑ][\w'’\-]+"
    r"|(?i:I am|I'm|soy|je suis)\s+[A-ZÄÖÜÁÉÍÓÚÑ][\w'’\-]+"
    r"|(?i:spoke with|spoke to|speaking with|talking to)\s+[A-Z][a-z]+"
    r"|(?i:i have a|i own a|i run a|we have a|we run a)\s+"
    r"(?i:company|salon|store|shop|business|studio|boutique)\s+[A-ZÄÖÜ][\w'’\-]+"
    r"|(?i:my|our|mi|nuestro|mein|unsere|notre)\s+"
    r"(?i:brand|salon|store|shop|business|company|studio|boutique|tienda|negocio|sal\u00f3n|friseur|laden|coiffure|marque)\s+"
    r"(?i:is|se llama|hei\u00dft|s'appelle)\s+"
)

# 语言检测器只认 en/es/zh/de，这几种常见客户语言要单独识别，避免把法语当西语。
# 标记按整词匹配（\b 式边界），"which" 里不能把 "ich" 当成德语。
LANGUAGE_MARKERS = {
    "fr": (
        "bonjour", "merci", "vous", "nous", "votre", "suis", "avec", "c'est", "pour",
        "est-ce", "svp", "seriez", "r\u00e9aliser", "proth\u00e8se", "sur mesure", "j'ai", "je suis",
    ),
    "de": (
        "ich", "sie", "wir", "nicht", "auch", "und", "hallo", "gr\u00fc\u00dfe", "danke", "bitte",
        "haben", "kann", "f\u00fcr", "mit", "ist", "mein", "meine", "h\u00e4tte", "k\u00f6nnen",
    ),
    "it": (
        "buongiorno", "buonasera", "ho visto", "calotta", "sono", "anche", "grazie", "per favore",
        "vorrei", "potete", "vostro", "collega", "il sito", "licenza", "creazione", "consulenza",
        "volevo", "parrucca", "ordine",
    ),
    "pt": (
        "obrigado", "obrigada", "voc\u00ea", "voce", "n\u00e3o", "nao", "tamb\u00e9m", "tambem", "ol\u00e1",
        "importa\u00e7\u00e3o", "fornecedor", "s\u00f3", "meu", "est\u00e1", "com\u00e9rcio", "gostaria", "conhecer", "seus",
        "revenda", "sou", "preciso",
    ),
    "tr": ("merhaba", "te\u015fekk\u00fcr", "i\u00e7in", "nas\u0131l", "istiyorum", "fiyat", "bir"),
}

SPAM = re.compile(
    r"(?i)\b(?:guest post(?:s|ing)?|backlinks?|link building|seo services?|crypto|casino|"
    r"visa spon(?:s|cer)\w*|job vacancy|vacanc(?:y|ies)|sponsor(?:ship)?\s+for\s+visa|"
    r"affecting conversions|linktree|work as a|looking for a job|salary)\b"
)

# 供应商/工厂来推销原料或代工，不是我们要服务的客户来信。
SUPPLIER_SOLICITATION = re.compile(
    r"(?i)\b(?:i am|i'm|we are|we're)\s+(?:an?\s+)?(?:[a-z-]+\s+){0,5}"
    r"(?:supplier|manufacturer|exporter|wholesaler)\b"
    r"|\bwe\s+(?:manufacture|produce|export)\b"
    r"|\bwe can offer you\b"
)

# 和假发业务无关的健康/家庭闲聊，不放进产品翻译评测。
OFF_TOPIC_PERSONAL = re.compile(r"(?i)\b(?:hospital|thrush|nappy|poos)\b|\bbaby(?:'s)?\s+been\b")

# 只打招呼或道谢、没有业务信息的短消息，测不出产品翻译能力。
SMALL_TALK = re.compile(
    r"(?is)^(?:hi|hello|hey)\b.{0,80}\b(?:how are you|thank(?:s| you))\b.{0,40}$"
)

# 别的商家的自动回复混进了客户来信，不是客户原话。
AUTO_REPLY = re.compile(
    r"(?i)(?:gracias por (?:comunicarte|contactar)|c[o\u00f3]mo podemos ayudarte|thanks for contacting us)"
)

# 连续两个以上首字母大写的词，可能是品牌/人名，先标记出来人工看。
PROPER_NOUN = re.compile(r"\b[A-ZÄÖÜ][\w'’\-]{2,}(?:\s+[A-ZÄÖÜ][\w'’\-]{2,})+\b")
PLACEHOLDER = re.compile(r"\[[^\]]+\]")

# 句首常见的礼貌词/普通词也会连着大写，不属于品牌或人名。
PROPER_NOUN_ALLOW = {
    "thank", "you", "danke", "bitte", "hello", "hi", "ok", "okk", "yes", "no",
    "paid", "next", "bulk", "aber", "nein", "hola", "gracias", "great", "good",
    "please", "sorry", "just", "very", "much", "also", "and", "the", "this", "that",
    "what", "how", "when", "where", "which", "who", "why", "can", "could", "would",
    "will", "need", "want", "look", "looking", "interested", "order", "sample",
    "would", "like", "know", "send", "does", "do", "is", "are", "have", "has",
    "i", "we", "my", "our", "your", "men", "women", "mens", "womens",
    "raw", "single", "donor", "virgin", "remy", "silk", "lace", "skin", "base",
    "buenos", "buenas", "d\u00edas", "tardes", "noches", "necesito", "quiero", "puede",
    "pueden", "quisiera", "busco", "tengo", "estoy", "soy", "somos", "por", "favor",
    "desde", "para", "con", "una", "uno", "los", "las", "mi", "mis", "su", "sus",
    "del", "que", "como", "cuando", "donde", "en", "al", "saludos", "se\u00f1or", "se\u00f1ora",
    "morning", "afternoon", "evening", "thanks", "hey", "newtimes",
}


def _unexplained_proper_nouns(text: str, language: str, glossary: GlossaryService) -> list[str]:
    phrases = []
    for phrase in PROPER_NOUN.findall(text):
        if glossary.exact_translation(phrase, language, "zh-CN"):
            continue
        words = phrase.split()
        # 短语里如果整段是词库术语（"Human Hair Toupee" 里的 "Human Hair"），
        # 其余词也都是常见词/术语，就当作产品描述。
        covered = [False] * len(words)
        for start in range(len(words)):
            for end in range(len(words), start + 1, -1):
                if any(covered[start:end]):
                    continue
                if glossary.exact_translation(" ".join(words[start:end]), language, "zh-CN"):
                    for index in range(start, end):
                        covered[index] = True
                    break
        if all(
            covered[index]
            or word.lower() in PROPER_NOUN_ALLOW
            or glossary.find_terms(word, language, "zh-CN")
            for index, word in enumerate(words)
        ):
            continue
        phrases.append(phrase)
    return phrases

def load_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def redact(text: str) -> str:
    text = EMAIL.sub("[邮箱]", text)
    text = URL.sub("[链接]", text)
    text = DOMAIN.sub("[链接]", text)
    text = SOCIAL.sub("[账号]", text)
    text = AT_HANDLE.sub("[账号]", text)
    text = STREET.sub("[地址]", text)
    text = PHONE.sub(lambda m: "[电话]" if sum(ch.isdigit() for ch in m.group(0)) >= 9 else m.group(0), text)
    text = ORDER_NO.sub("[单号]", text)
    text = LONG_ID.sub("[单号]", text)
    return text


def marker_language(text: str) -> str | None:
    lowered = text.lower()
    scores = {
        lang: sum(
            1
            for marker in markers
            if re.search(rf"(?<![a-z\u00e4\u00f6\u00fc\u00df\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1])" + re.escape(marker) + r"(?![a-z\u00e4\u00f6\u00fc\u00df\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1])", lowered)
        )
        for lang, markers in LANGUAGE_MARKERS.items()
    }
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else None


def resolve_language(text: str, detector: LanguageDetector) -> str | None:
    detected = detector.detect(text)
    marked = marker_language(text)
    if marked:
        # 标记词比检测器更可靠：法语/德语/土耳其语不会被判成 en/es。
        return marked if marked in SUPPORTED_LANGUAGES else None
    if detected.confidence < 0.6:
        return None
    return detected.language if detected.language in SUPPORTED_LANGUAGES else None


def group_turns(messages: list[dict], language_of) -> list[dict]:
    """同一会话里 30 分钟内、同一语言的连续客户消息合成一轮。

    超过长度上限、语言切换或时间间隔过大都会断开，避免把几句不同话题拼成一条。
    """
    turns: list[dict] = []
    current: dict | None = None
    for message in sorted(messages, key=lambda m: m.get("created_at") or ""):
        body = (message.get("body") or "").strip()
        if not body:
            continue
        created = datetime.fromisoformat(message["created_at"])
        language = language_of(body)
        merged_length = len(" ".join(current["parts"] + [body])) if current else 0
        if (
            current
            and created - current["last"] <= timedelta(minutes=TURN_GAP_MINUTES)
            and merged_length <= MAX_CHARS
            and language == current["language"]
        ):
            current["parts"].append(body)
            current["last"] = created
            current["message_ids"].append(message.get("message_id"))
        else:
            if current:
                turns.append(current)
            current = {
                "conversation_id": message.get("conversation_id"),
                "conversation_mode": message.get("conversation_mode"),
                "created_at": message.get("created_at"),
                "last": created,
                "parts": [body],
                "message_ids": [message.get("message_id")],
                "language": language,
            }
    if current:
        turns.append(current)
    for turn in turns:
        turn["text"] = " ".join(turn.pop("parts"))
        turn.pop("last")
    return turns


def build_case(turn: dict, language: str, glossary: GlossaryService) -> dict:
    text = turn["text"]
    terms = meaningful_terms(glossary.find_terms(text, language, "zh-CN"))
    for term in terms:
        term.setdefault("accepted_variants", [])
    entities = []
    for token in protect_text(text).tokens.values():
        if token not in entities:
            entities.append(token)
    scene = classify_scene(text)
    notes = []
    if scene_evidence(text):
        notes.append("场景信号：" + "、".join(scene_evidence(text)))
    if terms:
        notes.append("命中术语：" + "、".join(t["source"] for t in terms[:4]))
    if entities:
        notes.append("含实体：" + "、".join(entities[:4]))
    if not notes:
        notes.append("纯自然语句，无术语与实体")
    if language not in ("zh-CN", "en", "es", "de"):
        notes.append(f"词库暂无 {language} 列，expected_terms 留空")
    notes.append("术语自动标注，待业务复核")
    return {
        "id": "",
        "origin": "real",
        "scene": scene,
        "tone": SCENE_TONE[scene],
        "source_language": language,
        "target_language": "zh-CN",
        "text": text,
        "expected_terms": terms,
        "must_keep": entities,
        "notes": "；".join(notes),
        # 会话/消息 ID 只留在 .local 报告里，不写进公开仓库。
        "provenance": "b2bcs-pull-20261214",
        "human_review": {
            "gold_translation": "",
            "verdict": "",
            "reviewer": "",
            "reviewed_at": "",
            "notes": "",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pull", default=str(ROOT.parent / ".local" / "pull_20261214"))
    parser.add_argument("--eval", default=str(EVAL_PATH))
    parser.add_argument("--max-per-conv", type=int, default=2)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report", default="")
    parser.add_argument(
        "--denylist",
        default=str(ROOT.parent / ".local" / "extend_inbound_denylist.txt"),
        help="人工抽检后剔除的 message_id 清单，一行一个",
    )
    args = parser.parse_args()

    pull = Path(args.pull)
    eval_path = Path(args.eval)
    messages = load_jsonl(pull / "messages.jsonl")
    denylist_path = Path(args.denylist)
    denylist = (
        {line.strip() for line in denylist_path.read_text(encoding="utf-8").splitlines() if line.strip()}
        if denylist_path.exists()
        else set()
    )

    eval_doc = json.loads(eval_path.read_text(encoding="utf-8"))
    existing_texts = {normalise_for_match(case.get("text") or "") for case in eval_doc["cases"]}
    existing_prefixes = {t[:60] for t in existing_texts}

    outbound_texts = {
        normalise_for_match(m.get("body") or "")
        for m in messages
        if m.get("direction") == "out" and (m.get("body") or "").strip()
    }

    inbound = [
        m for m in messages
        if m.get("direction") == "in" and m.get("author") == "customer" and (m.get("body") or "").strip()
    ]
    detector = LanguageDetector()
    turns = group_turns(inbound, lambda body: resolve_language(body, detector))
    glossary = GlossaryService(GLOSSARY_PATH)
    dropped: Counter[str] = Counter()
    flagged: list[dict] = []
    candidates: list[dict] = []
    seen: set[str] = set()

    for turn in turns:
        text = re.sub(r"\s+", " ", turn["text"]).strip()
        if denylist and any(mid in denylist for mid in turn["message_ids"]):
            dropped["manual_denylist"] += 1
            continue
        key = normalise_for_match(text)
        if key in seen:
            dropped["duplicate"] += 1
            continue
        if len(text) < MIN_CHARS:
            dropped["too_short"] += 1
            continue
        if len(text) > MAX_CHARS:
            dropped["too_long"] += 1
            continue
        if not re.search(r"[A-Za-z\u00c0-\u024f]", text):
            dropped["no_latin_letters"] += 1
            continue
        if re.fullmatch(r"https?://\S+", text):
            dropped["pure_link"] += 1
            continue
        if key in existing_texts or key[:60] in existing_prefixes:
            dropped["already_in_eval"] += 1
            continue
        if key in outbound_texts:
            dropped["quoted_agent_text"] += 1
            continue
        if IDENTITY_PATTERNS.search(text):
            dropped["identity_pii"] += 1
            continue
        if SPAM.search(text):
            dropped["spam"] += 1
            continue
        if SUPPLIER_SOLICITATION.search(text):
            dropped["supplier_solicitation"] += 1
            continue
        if OFF_TOPIC_PERSONAL.search(text):
            dropped["off_topic_personal"] += 1
            continue
        if SMALL_TALK.fullmatch(text):
            dropped["small_talk"] += 1
            continue
        if AUTO_REPLY.search(text):
            dropped["auto_reply"] += 1
            continue

        redacted = redact(text)
        if re.search(r"@|https?://|www\.", redacted, re.IGNORECASE):
            dropped["residual_contact"] += 1
            continue
        meaningful = PLACEHOLDER.sub(" ", redacted)
        if len(re.sub(r"\s+", " ", meaningful).strip()) < MIN_CHARS:
            dropped["mostly_placeholder"] += 1
            continue
        language = turn.get("language") or resolve_language(redacted, detector)
        if not language:
            dropped["unsupported_language"] += 1
            continue

        seen.add(key)
        # 产品术语本身经常是两三个大写词（Full Skin、Human Hair Toupee），
        # 词库或常见礼貌词能解释的放行，解释不了的按品牌/人名处理。
        proper = _unexplained_proper_nouns(redacted, language, glossary)
        if proper:
            flagged.append(
                {
                    "conversation_id": turn["conversation_id"],
                    "language": language,
                    "proper_noun": proper[:3],
                    "text": redacted,
                }
            )
            dropped["proper_noun_flagged"] += 1
            continue

        case = build_case({**turn, "text": redacted}, language, glossary)
        case["_conversation_id"] = turn["conversation_id"]
        case["_message_ids"] = turn["message_ids"]
        candidates.append(case)

    # 每个会话最多保留 N 条，优先正文更长、带术语/实体的。
    by_conv: dict[str, list[dict]] = defaultdict(list)
    for case in candidates:
        by_conv[case["_conversation_id"]].append(case)
    selected: list[dict] = []
    for items in by_conv.values():
        items.sort(key=lambda c: (not c["expected_terms"], not c["must_keep"], -len(c["text"])))
        selected.extend(items[: args.max_per_conv])

    # 同一场景 + 语种 + 首个术语最多 3 条，避免全是同一个问价句。
    signature_counts: Counter[str] = Counter()
    capped: list[dict] = []
    for case in sorted(selected, key=lambda c: (c["source_language"], -len(c["text"]))):
        first = case["expected_terms"][0]["source"].lower() if case["expected_terms"] else ""
        signature = f"{case['scene']}|{case['source_language']}|{first}"
        if first and signature_counts[signature] >= 3:
            dropped["term_signature_cap"] += 1
            continue
        signature_counts[signature] += 1
        capped.append(case)

    capped.sort(key=lambda c: (c["source_language"], c["_conversation_id"] or "", c["text"]))
    for case in capped:
        case.pop("_conversation_id", None)

    summary = {
        "inbound_messages": len(inbound),
        "turns": len(turns),
        "candidates": len(candidates),
        "selected": len(capped),
        "by_language": dict(Counter(c["source_language"] for c in capped)),
        "by_scene": dict(Counter(c["scene"] for c in capped)),
        "with_terms": sum(1 for c in capped if c["expected_terms"]),
        "term_expectations": sum(len(c["expected_terms"]) for c in capped),
        "distinct_terms": len({t["source"].lower() for c in capped for t in c["expected_terms"]}),
        "dropped": dict(dropped),
        "flagged_proper_noun": len(flagged),
    }

    report_path = Path(args.report) if args.report else (ROOT.parent / ".local" / "extend_inbound_report.json")
    report_path.write_text(
        json.dumps(
            {
                "summary": summary,
                "flagged": flagged,
                "selected": [
                    {
                        "id": case["id"],
                        "language": case["source_language"],
                        "scene": case["scene"],
                        "terms": [t["source"] for t in case["expected_terms"]],
                        "message_ids": case.get("_message_ids") or [],
                        "text": case["text"],
                    }
                    for case in capped
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if not args.write:
        print(f"dry-run: 报告写入 {report_path}")
        return

    next_id = max(int(case["id"].split("-")[1]) for case in eval_doc["cases"]) + 1
    for offset, case in enumerate(capped):
        case["id"] = f"ev-{next_id + offset:04d}"
        case.pop("_message_ids", None)
    eval_doc["cases"].extend(capped)
    eval_doc["direction"] = "en/es/de/fr -> zh-CN"
    eval_doc["source"]["description"] = (
        f"{len(eval_doc['cases'])} 条脱敏后的真实客户来信；含 2026-12-14 全量重拉扩充的入站样本"
    )
    eval_path.write_text(json.dumps(eval_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(capped)} new cases -> {eval_path} (total {len(eval_doc['cases'])})")


if __name__ == "__main__":
    main()
