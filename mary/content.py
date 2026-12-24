"""Doc/load noi dung tinh co version: curriculum 105 nhiem vu, wordbank, settings."""
import json
import os
import re
from functools import lru_cache
from pathlib import Path

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"
HHMM_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


def _load_json(name: str) -> dict:
    with (CONTENT_DIR / name).open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def curriculum() -> dict:
    data = _load_json("curriculum_v1.json")
    validate_curriculum(data)
    return data


@lru_cache(maxsize=1)
def vocabulary() -> dict:
    return _load_json("vocabulary_seed.vi.json")


@lru_cache(maxsize=1)
def settings() -> dict:
    return _load_json("settings.json")


def validate_curriculum(data: dict) -> None:
    tasks = data.get("tasks", [])
    if len(tasks) != 105:
        raise ValueError(f"curriculum phai co 105 task, hien {len(tasks)}")
    ids = [t["id"] for t in tasks]
    if len(set(ids)) != 105:
        raise ValueError("curriculum co task id trung")
    cells: dict[tuple[int, str], list[dict]] = {}
    for t in tasks:
        if not t.get("source_title") or not t.get("source_description"):
            raise ValueError(f"task {t['id']} thieu source text")
        if not t.get("bot_title") or not t.get("bot_description"):
            raise ValueError(f"task {t['id']} thieu bot text")
        cells.setdefault((t["day"], t["knot"]), []).append(t)
    if len(cells) != 35:
        raise ValueError(f"phai co 35 o day x knot, hien {len(cells)}")
    for (d, k), items in cells.items():
        if len(items) != 3:
            raise ValueError(f"day {d} knot {k} co {len(items)} task")
    levels = data.get("cefr_levels", [])
    if levels != ["A1", "A2", "B1", "B2", "C1"]:
        raise ValueError("cefr_levels phai la A1,A2,B1,B2,C1")
    if len(data.get("days", [])) != 7:
        raise ValueError("phai co 7 day")


def cefr_levels() -> list[str]:
    return list(curriculum()["cefr_levels"])


def knot_keys() -> list[str]:
    return [k["key"] for k in curriculum()["knots"]]


def knot_name(key: str) -> str:
    for k in curriculum()["knots"]:
        if k["key"] == key:
            return k["name_vi"]
    return key


def day_info(day: int) -> dict:
    for d in curriculum()["days"]:
        if d["day"] == day:
            return d
    raise KeyError(f"day {day}")


def tasks_for(day: int, knot: str) -> list[dict]:
    items = [t for t in curriculum()["tasks"] if t["day"] == day and t["knot"] == knot]
    return sorted(items, key=lambda t: t["display_order"])


def content_version() -> int:
    return int(curriculum()["content_version"])


def task_snapshot(day: int, knot: str) -> dict:
    tasks = tasks_for(day, knot)
    return {
        "task_ids": [t["id"] for t in tasks],
        "tasks": [
            {
                "id": t["id"],
                "title": t["bot_title"],
                "description": t["bot_description"],
                "order": t["display_order"],
            }
            for t in tasks
        ],
    }


def vocabulary_words() -> list[dict]:
    return vocabulary()["words"]


def vocab_words_for_level(level: str) -> list[dict]:
    return [w for w in vocabulary_words() if w["cefr"] == level]


def badge_milestones() -> list[dict]:
    return sorted(settings()["badge_milestones"], key=lambda m: m["days"])


def _env_time(name: str, fallback: str) -> str:
    value = (os.environ.get(name) or "").strip()
    return value if HHMM_RE.match(value) else fallback


def default_reminder_time() -> str:
    return _env_time("DEFAULT_REMINDER_TIME", settings()["default_reminder_time"])


def teacher_report_time() -> str:
    return _env_time("TEACHER_REPORT_TIME", settings()["teacher_report_time"])
