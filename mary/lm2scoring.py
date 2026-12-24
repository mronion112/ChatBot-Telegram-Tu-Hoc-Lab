"""Helper thuan (deterministic) cho diem/streak/xep hang/ten lop/sheet key."""
import re
from datetime import date, datetime, timedelta

from .core import VN_TZ

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
CLASS_NAME_MAX = 80
SHEET_NAME_MAX = 100


def parse_hhmm(value: str | None) -> int | None:
    if not value:
        return None
    m = re.match(r"^([01][0-9]|2[0-3]):([0-5][0-9])$", str(value).strip())
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def minutes_since_midnight(dt: datetime) -> int:
    local = dt.astimezone(VN_TZ)
    return local.hour * 60 + local.minute


def day_no_for(start_date: date, local_date: date) -> int:
    return (local_date - start_date).days + 1


def next_calendar_day(d: date) -> date:
    return d + timedelta(days=1)


def compute_streak(current: int, longest: int, last_active: date | None, new_date: date) -> tuple[int, int]:
    if last_active == new_date:
        return current, longest
    if last_active == new_date - timedelta(days=1):
        new_current = (current or 0) + 1
    else:
        new_current = 1
    return new_current, max(longest or 0, new_current)


def competition_ranks(scores: dict[int, int]) -> dict[int, int]:
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    result: dict[int, int] = {}
    prev_score = None
    prev_rank = 0
    for index, (key, score) in enumerate(ordered, 1):
        rank = prev_rank if prev_score == score else index
        result[key] = rank
        prev_score = score
        prev_rank = rank
    return result


def next_milestone(current: int, milestones: list[dict]) -> dict | None:
    for m in sorted(milestones, key=lambda x: x["days"]):
        if m["days"] > current:
            return m
    return None


def validate_class_name(raw: str | None) -> tuple[bool, str | None, str, str]:
    """Tra ve (ok, error_code, name, sheet_name)."""
    name = re.sub(r"\s+", " ", (raw or "").strip())
    if not name:
        return False, "empty", "", ""
    if len(name) > CLASS_NAME_MAX:
        return False, "too_long", "", ""
    if any(ch in name for ch in "\r\n\t"):
        return False, "bad_chars", "", ""
    if INVALID_SHEET_CHARS.search(name):
        return False, "bad_chars", "", ""
    if name.startswith("'") or name.endswith("'"):
        return False, "bad_chars", "", ""
    sheet_name = name[:SHEET_NAME_MAX]
    return True, None, name, sheet_name


def sheet_record_key(class_id: int, user_id: int, local_date: date | str) -> str:
    if isinstance(local_date, date):
        local_date = local_date.isoformat()
    return f"{class_id}:{user_id}:{local_date}"


def register_record_key(event_id: int) -> str:
    return f"register:{event_id}"


def class_sheet_record_key(class_id: int) -> str:
    return f"class_sheet:{class_id}"


def ddmmyyyy(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def fmt_vn_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    local = value.astimezone(VN_TZ) if value.tzinfo else value.replace(tzinfo=VN_TZ)
    return local.strftime("%d/%m/%Y %H:%M")


def status_label(status: str | None) -> str:
    return {
        "COMPLETED": "Hoàn thành",
        "REST_DAY": "Nghỉ có xác nhận",
        "UNCONFIRMED": "Chưa phản hồi",
    }.get(status or "", "Chưa phản hồi")


def completion_rate(completed: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(completed * 100.0 / total, 1)
