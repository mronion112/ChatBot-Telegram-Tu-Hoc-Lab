#!/usr/bin/env python3
"""Tao Super Admin cho Little Mary v2: nhap email/password an, goi Supabase Auth Admin API,
roi them email vao lm2_admins (service key doc tu .env.local).

Chay: python3 scripts/create_super_admin.py
"""
import getpass
import json
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent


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
    url = env.get("SUPABASE_URL", "").rstrip("/")
    secret = env.get("SUPABASE_SECRET_KEY", "")
    if not url or not secret:
        raise SystemExit("Thieu SUPABASE_URL hoac SUPABASE_SECRET_KEY trong .env.local.")

    email = input("Email Super Admin: ").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise SystemExit("Email khong hop le.")
    password = getpass.getpass("Mat khau (toi thieu 6 ky tu): ")
    if len(password) < 6:
        raise SystemExit("Mat khau qua ngan.")
    confirm = getpass.getpass("Nhap lai mat khau: ")
    if password != confirm:
        raise SystemExit("Mat khau nhap lai khong khop.")

    headers = {
        "apikey": secret,
        "Authorization": f"Bearer {secret}",
        "Content-Type": "application/json",
    }
    r = requests.post(
        f"{url}/auth/v1/admin/users",
        headers=headers,
        json={"email": email, "password": password, "email_confirm": True},
        timeout=30,
    )
    if r.status_code >= 400:
        body = r.text[:300]
        if "already" in body.lower() or "registered" in body.lower():
            print("User da ton tai trong Supabase Auth; tiep tuc gan quyen Super Admin.")
        else:
            print(f"Tao user that bai: HTTP {r.status_code} {body}")
            return 1
    else:
        print("Da tao user Supabase Auth:", email)

    r2 = requests.post(
        f"{url}/rest/v1/lm2_admins",
        headers={**headers, "Prefer": "resolution=merge-duplicates,return=representation"},
        params={"on_conflict": "email"},
        json={"email": email, "role": "super_admin", "active": True},
        timeout=30,
    )
    if r2.status_code >= 400:
        print(f"Gan quyen Super Admin that bai: HTTP {r2.status_code} {r2.text[:300]}")
        return 1
    print("Da gan quyen Super Admin trong lm2_admins.")
    print("Dang nhap tai: https://chat-bot-telegram-tu-hoc-lab.vercel.app/api/admin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
