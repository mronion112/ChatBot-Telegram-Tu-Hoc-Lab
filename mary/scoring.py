import re
import unicodedata
from datetime import date, timedelta

# shortcut: keyword-based VI/EN/RU classification heuristics, upgrade with Mary-approved rule set or AI classifier once real group data is reviewed.

ACTION_PHRASES = [
    "da noi", "vua noi", "minh noi", "thu noi", "noi lai", "noi tieng anh", "noi cau", "noi voi",
    "noi chuyen", "noi mot cau", "noi bang", "luyen tap", "luyen noi", "luyen viet", "luyen nghe",
    "luyen doc", "thuc hanh", "da luyen", "tap noi", "tap viet", "tap nghe",
    "tap moi ngay", "da tap", "minh tap", "da thu", "minh thu", "thu lam", "thu viet", "thu nghe",
    "thu hoi", "thu tra loi", "thu bat chuyen", "thu ap dung", "da viet", "minh viet", "viet mot",
    "viet cau", "viet email", "viet tin", "viet doan", "viet bai", "viet lai", "da nghe", "nghe lai",
    "nghe video", "nghe podcast", "nghe hoi thoai", "da doc", "doc to", "doc bai", "da goi", "goi dien",
    "goi cho", "da hoi", "hoi ban", "hoi nguoi", "dat cau hoi", "hoi mot cau", "tra loi", "bat chuyen",
    "tro chuyen", "nhai lai", "nhai theo", "ghi am", "shadow", "dat cau", "phat am", "hoi thoai",
    "tin nhan", "chat bang", "doc doan", "xem video", "da sua", "sua loi",
    "practiced", "practised", "tried", "spoke", "said", "talked", "wrote", "listened", "read",
    "asked", "answered", "called", "chatted", "recorded", "repeated", "shadowed", "greeted",
    "introduced", "ordered", "watched", "learned", "studied", "i used english", "i did",
    "попробовал", "попробовала", "практиковал", "практиковала", "говорил", "говорила", "сказал",
    "сказала", "написал", "написала", "слушал", "слушала", "прочитал", "прочитала", "спросил",
    "спросила", "ответил", "ответила", "позвонил", "позвонила", "повторил", "повторила", "записал",
    "записала", "общался", "общалась", "смотрел", "смотрела",
]

TOPIC_MARKERS = [
    "tieng anh", "english", "anh van", "speaking", "vocab", "grammar", "ngu phap", "phat am",
    "tu vung", "tu dien", "английск", "разговор", "практик", "toeic", "ielts",
]

FUTURE_MARKERS = [
    "se ", "minh se", "toi se", "dinh ", "du dinh", "sap ", "ngay mai", "mai minh", "will ",
    "going to", "plan to", "tomorrow", "буду", "планирую", "завтра",
]

PAST_MARKERS = [
    "da", "vua", "vua moi", "hom nay", "i", "i've", "i did", "today", "just", "yesterday",
    "сегодня", "вчера", "я", "попробовал", "попробовала",
]

NEGATIVE_MARKERS = [
    "chua lam", "chua tap", "chua thu", "chua noi", "khong lam", "chua co bao cao", "khong co bao cao",
    "didn't", "did not", "haven't", "have not", "not yet", "не делал", "не делала", "не пробовал",
    "не пробовала", "ещё не", "еще не",
]

DISCOVERY_MARKERS = [
    "phat hien", "nhan ra", "hoc duoc", "hieu ra", "hoa ra", "meo", "bi quyet", "cach hieu qua",
    "giup minh", "ap dung", "lan sau", "rut ra", "kinh nghiem", "realized", "realised", "found out",
    "learned that", "learnt that", "turns out", "tip", "trick", "helped me", "next time", "worked for me",
    "понял", "поняла", "узнал", "узнала", "оказалось", "совет", "помогло", "в следующий раз",
]

REFLECTION_MARKERS = [
    "boi vi", "tai vi", "vi minh", "vi no", "vi vay", "ly do", "kho vi", "rat kho", "kho khi",
    "minh kho", "ngai vi", "so sai", "so noi", "so bi", "hoi so", "minh so", "cam thay", "thay doi",
    "truoc day", "hieu vi sao", "nhan ra minh", "because", "difficult", "hard to", "afraid", "scared",
    "shy", "reason", "changed", "used to", "felt", "why i", "потому", "трудно", "сложно", "боялся",
    "боялась", "стеснялся", "стеснялась", "изменилось", "раньше", "причина",
]

SUGGESTION_MARKERS = [
    "ban thu", "ban co the", "ban nen", "ban dung lo", "ban lam duoc", "minh goi y", "goi y ban",
    "vi du", "thu lam theo", "minh nghi ban", "theo minh ban", "co gang len", "co len ban", "dung so",
    "ban cu thu", "chuc ban", "you can", "you should", "try ", "for example", "i suggest",
    "i think you", "don't worry", "you got this", "keep going", "попробуй", "можешь", "советую",
    "например", "не бойся", "у тебя получится", "удачи",
]

OTHER_MARKERS = [
    "ban ", "moi nguoi", "cac ban", "you", "your", "тебе", "вам", "ты ", "вы ", "ai do",
]

FEAR_MARKERS = [
    "ngai", "so ", "hoi hop", "lo lang", "run", "afraid", "scared", "shy", "nervous", "fear",
    "боялся", "боялась", "стеснялся", "стеснялась", "волновался", "волновалась",
]

TRY_MARKERS = [
    "van thu", "van noi", "van lam", "van bat chuyen", "van tra loi", "du van", "du con",
    "still tried", "still spoke", "still did", "even though", "despite", "всё равно", "все равно",
    "несмотря",
]

COMFORT_MARKERS = [
    "lan dau", "bat chuyen", "nguoi la", "khac thoi quen", "chua tung", "ra ngoai", "ngoai gio hoc",
    "quan ca phe", "goi dien", "cuoc hop", "meeting", "first time", "stranger", "new situation",
    "outside", "unusual", "never done", "впервые", "незнаком", "новой ситуации", "вне занятия",
]

EFFORT_MARKERS = [
    "nhieu lan", "lan thu", "rat nhieu", "kien tri", "co gang", "2 tieng", "hai tieng", "mot tieng",
    "30 phut", "ba muoi phut", "hours", "many times", "again and again", "kept trying", "много раз",
    "долго", "упорно", "полчаса", "час",
]

FILLER_WORDS = {
    "cam", "on", "thanks", "thank", "you", "tks", "ok", "oke", "okie", "nha", "nhe", "a", "ah",
    "nhieu", "lam", "qua", "so", "much", "very", "ad", "anh", "chi", "ban", "moi", "nguoi", "oi",
    "good", "great", "nice", "wow", "haha", "hehe", "hihi", "like", "dong", "y", "spasibo",
    "спасибо", "супер", "класс", "отлично", "co", "len",
}

BARE_PHRASES = {
    "cam on", "cam on ad", "cam on anh", "cam on chi", "cam on ban", "cam on moi nguoi",
    "cam on nhieu", "thanks", "thank you", "tks", "thank", "ok", "oke", "okie", "hay qua",
    "tuyet voi", "good", "great", "nice", "wow", "haha", "hehe", "hihi", "co len", "like",
    "dong y", "spasibo", "спасибо", "супер", "класс", "отлично",
}

BADGE_ORDER = [
    "enthusiastic", "reflective", "finder", "diligent", "overcome", "comfort",
    "streak_3", "streak_4", "streak_5", "streak_6", "streak_7",
]
CONTRIBUTION_BADGES = {
    "helping": "enthusiastic",
    "reflection": "reflective",
    "discovery": "finder",
    "diligent": "diligent",
    "overcoming": "overcome",
    "comfort_zone": "comfort",
}
STREAK_MILESTONES = {3: "streak_3", 4: "streak_4", 5: "streak_5", 6: "streak_6", 7: "streak_7"}


def fold(text: str) -> str:
    text = (text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def has_phrase(norm: str, phrases: list[str]) -> bool:
    for phrase in phrases:
        p = fold(phrase) if any(ord(c) > 127 for c in phrase) else phrase
        p = p.strip()
        if not p:
            continue
        if re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", norm):
            return True
    return False


def is_noise(text: str) -> bool:
    norm = fold(text)
    if len(norm.replace(" ", "")) < 3:
        return True
    if not any(ch.isalpha() for ch in norm):
        return True
    if norm in BARE_PHRASES:
        return True
    tokens = norm.split()
    if len(tokens) <= 7 and all(tok in FILLER_WORDS for tok in tokens):
        return True
    return False


def is_duplicate(text: str, prior_texts: list[str]) -> bool:
    norm = fold(text)
    tokens = set(norm.split())
    if len(tokens) < 4:
        return False
    for prior in prior_texts or []:
        pnorm = fold(prior)
        if pnorm == norm:
            return True
        ptokens = set(pnorm.split())
        if not ptokens:
            continue
        union = tokens | ptokens
        if union and len(tokens & ptokens) / len(union) >= 0.85:
            return True
    return False


def classify_message(text: str, is_reply_to_other: bool = False) -> dict:
    norm = fold(text)
    words = norm.split()
    word_count = len(words)
    char_len = len(norm)
    flags = {
        "noise": is_noise(text),
        "practice": False,
        "mentioned": False,
        "discovery": False,
        "reflection": False,
        "helping": False,
        "overcoming": False,
        "comfort_zone": False,
        "effort": False,
        "negative": False,
        "future": False,
    }
    if flags["noise"]:
        return flags

    has_action = has_phrase(norm, ACTION_PHRASES)
    has_topic = has_phrase(norm, TOPIC_MARKERS)
    has_future = has_phrase(norm, FUTURE_MARKERS)
    has_negative = has_phrase(norm, NEGATIVE_MARKERS)
    flags["future"] = has_future
    flags["negative"] = has_negative

    has_past = has_phrase(norm, PAST_MARKERS)
    past_action = has_action and (not has_future or has_past)
    if has_negative and not has_phrase(norm, ["nhung", "but", "но"]):
        past_action = False

    if past_action and char_len >= 30 and word_count >= 5:
        flags["practice"] = True
        flags["mentioned"] = True
    elif (has_action or has_topic or has_future) and char_len >= 12 and word_count >= 3:
        flags["mentioned"] = True

    if char_len >= 35 and word_count >= 6 and has_phrase(norm, DISCOVERY_MARKERS):
        flags["discovery"] = True

    if char_len >= 30 and word_count >= 5 and has_phrase(norm, REFLECTION_MARKERS):
        if not re.fullmatch(r"(co len|co gang len|good luck|you can do it|удачи|ты сможешь)\s*", norm):
            flags["reflection"] = True

    other_target = is_reply_to_other or has_phrase(norm, OTHER_MARKERS)
    if (
        other_target
        and char_len >= 25
        and word_count >= 5
        and has_phrase(norm, SUGGESTION_MARKERS)
    ):
        flags["helping"] = True

    if (
        has_phrase(norm, FEAR_MARKERS)
        and has_phrase(norm, TRY_MARKERS)
        and (flags["practice"] or flags["mentioned"])
    ):
        flags["overcoming"] = True

    if flags["practice"] and has_phrase(norm, COMFORT_MARKERS):
        flags["comfort_zone"] = True

    if flags["practice"] and has_phrase(norm, EFFORT_MARKERS):
        flags["effort"] = True

    return flags


def needs_ai_hint(flags: dict, text: str) -> bool:
    if flags.get("noise") or flags.get("negative"):
        return False
    norm = fold(text)
    if len(norm) < 50:
        return False
    already = any(flags.get(k) for k in ("practice", "discovery", "reflection", "helping"))
    if already:
        return False
    return True


def merge_ai_flags(flags: dict, ai_flags: dict) -> dict:
    merged = dict(flags)
    confidence = float(ai_flags.get("confidence", 1) or 0)
    if confidence < 0.55:
        return merged
    for key in ("practice", "mentioned", "discovery", "reflection", "helping", "overcoming", "comfort_zone", "effort"):
        if ai_flags.get(key) is True:
            if key == "practice" and flags.get("negative"):
                continue
            merged[key] = True
            if key == "practice":
                merged["mentioned"] = True
    return merged


def parse_practice_day(text: str, msg_date: date, campaign_start: date) -> tuple[date | None, bool]:
    norm = fold(text)
    ref = None

    if has_phrase(norm, ["hom kia", "day before yesterday", "позавчера"]):
        ref = msg_date - timedelta(days=2)
    elif has_phrase(norm, ["hom qua", "yesterday", "вчера"]):
        ref = msg_date - timedelta(days=1)
    else:
        m = re.search(r"(?:ngay|day|день)\s*(?:thu\s*)?(\d{1,2})\b", norm)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 7:
                ref = campaign_start + timedelta(days=n - 1)
        if ref is None:
            m = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", norm)
            if m:
                d, mo = int(m.group(1)), int(m.group(2))
                y = int(m.group(3)) if m.group(3) else msg_date.year
                if y < 100:
                    y += 2000
                try:
                    candidate = date(y, mo, d)
                except ValueError:
                    candidate = None
                if candidate:
                    if candidate > msg_date:
                        try:
                            candidate = candidate.replace(year=y - 1)
                        except ValueError:
                            candidate = None
                    ref = candidate

    if ref is None:
        return msg_date, False
    if ref > msg_date:
        return msg_date, False
    return ref, ref != msg_date


def rank_rows(rows: list[dict], key: str = "total") -> list[dict]:
    ordered = sorted(rows, key=lambda r: (-int(r.get(key, 0) or 0), str(r.get("user_id", ""))))
    result = []
    last_total = None
    last_rank = 0
    for idx, row in enumerate(ordered, start=1):
        total = int(row.get(key, 0) or 0)
        if last_total is not None and total == last_total:
            rank = last_rank
        else:
            rank = idx
            last_rank = rank
            last_total = total
        result.append({**row, "rank": rank})
    return result


def max_streak(dates: set[date], start: date | None = None, end: date | None = None) -> int:
    usable = sorted(d for d in dates if (start is None or d >= start) and (end is None or d <= end))
    best = current = 0
    prev = None
    for d in usable:
        if prev is not None and d == prev + timedelta(days=1):
            current += 1
        else:
            current = 1
        best = max(best, current)
        prev = d
    return best


def current_streak(dates: set[date], through: date) -> int:
    anchor = through if through in dates else through - timedelta(days=1)
    count = 0
    cursor = anchor
    while cursor in dates:
        count += 1
        cursor -= timedelta(days=1)
    return count


def badge_keys_from_flags(flags: dict, second_practice: bool = False) -> list[str]:
    keys = []
    if flags.get("helping"):
        keys.append("enthusiastic")
    if flags.get("reflection"):
        keys.append("reflective")
    if flags.get("discovery"):
        keys.append("finder")
    if flags.get("effort") or second_practice:
        keys.append("diligent")
    if flags.get("overcoming"):
        keys.append("overcome")
    if flags.get("comfort_zone"):
        keys.append("comfort")
    return keys


def flags_to_kinds(flags: dict) -> list[str]:
    kinds = []
    if flags.get("discovery"):
        kinds.append("discovery")
    if flags.get("reflection"):
        kinds.append("reflection")
    if flags.get("helping"):
        kinds.append("helping")
    return kinds
