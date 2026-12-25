#!/usr/bin/env python3
"""Tao lop demo (Class Demo) + tab Google Sheets rieng, gan ADMIN_IDS lam giao vien.

Chay: python3 scripts/create_demo_class.py
Can .env.local (SUPABASE_*, GOOGLE_*) va google-auth (pip install google-auth).
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def load_env_local() -> dict:
    path = ROOT / ".env.local"
    if not path.exists():
        raise SystemExit("Khong tim thay .env.local trong repo.")
    lines = path.read_text(encoding="utf-8").splitlines()
    env: dict[str, str] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            i += 1
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key == "GOOGLE_SERVICE_ACCOUNT_JSON" and value.startswith("{"):
            buf = [value]
            while True:
                try:
                    json.loads("\n".join(buf))
                    break
                except Exception:
                    i += 1
                    if i >= len(lines):
                        break
                    buf.append(lines[i])
            value = "\n".join(buf)
        elif len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        env[key] = value
        i += 1
    return env


def main() -> int:
    env = load_env_local()
    os.environ.update(env)
    from mary import lm2db, lm2scoring, lm2sheets
    from mary.db import sb_insert, sb_select

    name = "Class Demo"
    name_key = name.lower()
    existing = sb_select("lm2_classes", {"name_key": f"eq.{name_key}", "limit": "1"})
    if existing:
        cls = existing[0]
        print("Class Demo da ton tai:", cls["id"])
    else:
        res = lm2db.rpc("lm2_rpc_create_class", {
            "p_teacher_id": None, "p_name": name, "p_name_key": name_key, "p_sheet_name": name,
        })
        if not res.get("ok"):
            raise SystemExit(f"Tao class that bai: {res}")
        cls = lm2db.get_class(int(res["class_id"]))
        print("Da tao Class Demo:", cls["id"])
    class_id = int(cls["id"])
    lm2db.set_demo_class_id(class_id)

    admin_ids = [int(x) for x in env.get("ADMIN_IDS", "").split(",") if x.strip().isdigit()]
    for tid in admin_ids:
        lm2db.upsert_teacher(tid, active=True)
        sb_insert(
            "lm2_teacher_classes",
            {"teacher_id": tid, "class_id": class_id},
            ignore=True, on_conflict="teacher_id,class_id",
        )
    print("Gan giao vien:", admin_ids)

    lm2db.enqueue_outbox(lm2scoring.class_sheet_record_key(class_id), "class_sheet", {"class_id": class_id})
    outbox = lm2sheets.process_outbox(limit=50)
    print("outbox:", outbox)
    cls = lm2db.get_class(class_id) or {}
    tabs = lm2sheets.sheet_map()
    print("demo class:", cls.get("id"), cls.get("name"), "| sheet:", cls.get("sheet_name"),
          "| sync:", cls.get("sheet_sync_status"), "| design:", cls.get("sheet_design_applied"),
          "| tab_exists:", cls.get("sheet_name") in tabs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
