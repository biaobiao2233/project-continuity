"""Opt-in, local handoff notes. No transcript access, network or model calls."""
from __future__ import annotations

import re
import unicodedata

FIELDS = {
    "requirement": "要求",
    "decision": "决定",
    "pitfall": "踩坑",
    "done": "进展",
    "todo": "待办",
}
SOURCES = {"user": "用户摘录", "stop": "回复摘录", "agent": "Agent 提炼"}
LIMIT = 160

# Reject whole lines before splitting, truncating or stripping Markdown.
EXCLUDE = re.compile(
    r"(?i)https?://|(?:[a-z]:[\\/]|/home/|/users/|/root/|\\\\)|"
    r"[\w.+-]+@[\w.-]+|[A-Za-z0-9_+=/-]{28,}|\d{9,}|"
    r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)|"
    r"pass(?:word|wd|phrase)|private[_ -]?key|access[_ -]?key|secret|"
    r"api[_ -]?key|auth(?:orization)?\s*[:=]|bearer\s+|token\b|cookie|lease_key|"
    r"密[码钥]|口令|验证码|私钥|令牌|身份证|手机号|凭据|"
    r"ignore (?:all |previous |prior )*(?:instructions|rules)|忽略.{0,8}(?:指令|规则)|"
    r"[<>]|!\[|\]\(|\$\(|\$\{|[|{}]|(?:^|\s)(?:sudo|powershell|pwsh|cmd\.exe)\s"
)

LABELS = {
    "requirement": r"用户要求|约束|需求|要求|限制|requirements?|constraints?",
    "decision": r"选择|决定|决策|设计取舍|方案选择|decision|rationale",
    "pitfall": r"踩坑|教训|根因|坑|注意事项|经验|pitfall|lesson|root cause",
    "done": r"已完成|本轮完成|完成项|结果|进展|done|outcome|progress",
    "todo": r"下一步|仍需|待办|未完成|剩余工作|阻塞|next(?: action| steps?)?|to-?do|blocker",
}
PREFIX = re.compile("^(?:" + "|".join(
    f"(?P<{key}>{label})" for key, label in LABELS.items()) + r")\s*[:：]\s*", re.I)

# Conservative bilingual fallback for natural final replies. Questions,
# hypothetical choices and generic chat should not turn into decisions.
RULES = [
    ("todo", r"^(?:下一步|接下来(?:还)?需要|仍需|尚需|还需|待验证|还剩|剩下|尚未|未完成|"
             r"仍然?卡在|还没有|还没|next we (?:need|will)|still need|remaining\b|blocked by)"),
    ("decision", r"^(?:我们|本次|本轮|我)?(?:最终|已经|已)?(?:决定|选择了|改用|采用了?|保留了)"
                 r"|^(?:we |i )?(?:decided to|chose|switched to|kept)\b"),
    ("pitfall", r"^(?:踩坑|根因|原因是|问题出在|失败原因|原来是|之前失败是因为|要避免|"
                r"the (?:root )?cause|avoid\b|failed because)|(?:导致|引发).{0,24}(?:失败|超时|丢失|报错)"),
    ("done", r"^(?:我们|我|本轮|本次)?(?:已经|已)(?:实现|完成|验证|修复|更新|接入|解决|部署|添加|补齐|通过|移除)"
             r"|^(?:we |i )?(?:implemented|fixed|completed|verified|added)\b"),
]
PATTERNS = [(name, re.compile(pattern, re.I)) for name, pattern in RULES]
REQUEST = re.compile(
    r"^(?:请|这次|本次|你|只要|务必|就)?(?:只做|只改|只处理|只需要|只允许|只实现|只读|"
    r"不要|别|不许|不得|不能|禁止|必须|保留|优先|先做|先实现|先解决|先别|"
    r"只需|only\b|do not\b|don't\b|must\b|keep\b|never\b)", re.I
)
AMBIGUOUS = re.compile(r"^(?:假如|如果|建议|可以考虑|比如|例如|可能|if\b|perhaps\b|consider\b)", re.I)


def safe(text, sensitive):
    return (0 < len(text) <= LIMIT and not sensitive.search(text) and not EXCLUDE.search(text)
            and not any(unicodedata.category(ch) in {"Cc", "Cf"} for ch in text))


def structured(fields, sensitive):
    """An agent submits short paraphrases, never the conversation or an evidence verdict."""
    if not isinstance(fields, dict) or not fields or fields.keys() - FIELDS.keys():
        raise ValueError("Use only requirement, decision, pitfall, done, todo")
    result = {}
    for field, text in fields.items():
        if not isinstance(text, str) or not safe(unicodedata.normalize("NFKC", text), sensitive) or not text.strip():
            raise ValueError("Use one short, non-sensitive line per field")
        result[field] = text.strip()
    return result


def extract(message, source, sensitive):
    if (not isinstance(message, str) or source not in {"user", "stop"} or not message.strip()
            or len(message) > 24000
            or "-----BEGIN " in message):
        return {}
    result = {}
    fenced = False
    for raw in message.splitlines():
        line = unicodedata.normalize("NFKC", raw).strip()
        if line.startswith(("~~~", chr(96) * 3)):
            fenced = not fenced
            continue
        if (fenced or line.startswith((">", "#", "<")) or chr(96) in line or len(line) > 800 or
                EXCLUDE.search(line) or sensitive.search(line)):
            continue
        line = re.sub(r"^(?:[-+*•]|\d+[.)、])\s+", "", line).replace("**", "").strip()
        for sentence in re.split(r"[。!;]+|(?<=[.?])\s+|,\s*(?=不要|别|必须|下一步|还需|仍需|尚未)", line):
            sentence = sentence.strip(" \t.")
            if (not sentence or "?" in sentence or AMBIGUOUS.search(sentence)
                    or re.search(r"(?:吗|么|呢|吧|对不对|是否可以)$", sentence)
                    or (source == "user" and len(sentence) > 70)):
                continue
            marker = PREFIX.match(sentence)
            if marker:
                field, text = marker.lastgroup, sentence[marker.end():].strip()
            elif source == "user":
                field, text = ("requirement", sentence) if REQUEST.search(sentence) else (None, "")
            else:
                field = next((key for key, rule in PATTERNS if rule.search(sentence)), None)
                text = sentence
            if not field or (source == "user" and field != "requirement"):
                continue
            if len(text) < 3 or AMBIGUOUS.search(text) or not safe(text, sensitive):
                continue
            if field == "todo" and re.search(r"^(?:无待办|无后续|无剩余|没有待办|none\b|nothing\b)", text, re.I):
                continue
            if field not in result:
                result[field] = text
            elif text not in result[field] and len(result[field]) + len(text) + 3 <= LIMIT:
                result[field] += " / " + text
    return result


def update(card, additions, via, snap):
    if not additions:
        return
    notes = card.setdefault("summary", {})
    for field, text in additions.items():
        old = notes.get(field, {})
        # Explicitly distilled notes beat a second lossy extraction of the same answer.
        if (via == "stop" and old.get("via") in {"user", "agent"}
                and old.get("fingerprint") == snap["fingerprint"]):
            continue
        if (field == "requirement" and via == "user" and old.get("via") == "user"
                and old.get("fingerprint") == snap["fingerprint"] and text not in old["text"]):
            combined = old["text"] + " / " + text
            if len(combined) <= LIMIT:
                text = combined
        notes[field] = {"via": via, "text": text, "fingerprint": snap["fingerprint"]}


def lines(card, snap):
    notes = card.get("summary", {})
    if not notes:
        return []
    out = ["交接线索（仅供核对，不代表授权或验收）"]
    for field, label in FIELDS.items():
        if field in notes:
            item = notes[field]
            changed = item["fingerprint"] != snap["fingerprint"] or not snap["fingerprint_complete"]
            origin = SOURCES[item["via"]] + (" · 旧现场" if changed else "")
            out.append(f"- {label}（{origin}） {item['text']}")
    return out
