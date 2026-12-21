import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
import requests

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_SECRET_KEY = os.environ.get("SUPABASE_SECRET_KEY", "")
ADMIN_IDS = {
    int(x.strip())
    for x in os.environ.get("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
REST_URL = f"{SUPABASE_URL}/rest/v1"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sb_headers(prefer: str | None = None) -> dict:
    headers = {
        "apikey": SUPABASE_SECRET_KEY,
        "Authorization": f"Bearer {SUPABASE_SECRET_KEY}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def sb_upsert(table: str, row: dict, on_conflict: str) -> None:
    r = requests.post(
        f"{REST_URL}/{table}",
        params={"on_conflict": on_conflict},
        headers=sb_headers("resolution=merge-duplicates,return=minimal"),
        json=row,
        timeout=10,
    )
    r.raise_for_status()


def sb_insert(table: str, row: dict) -> None:
    r = requests.post(
        f"{REST_URL}/{table}",
        headers=sb_headers("return=minimal"),
        json=row,
        timeout=10,
    )
    r.raise_for_status()


def sb_patch(table: str, params: dict, patch: dict) -> None:
    r = requests.patch(
        f"{REST_URL}/{table}",
        params=params,
        headers=sb_headers("return=minimal"),
        json=patch,
        timeout=10,
    )
    r.raise_for_status()


def sb_select(table: str, params: dict) -> list[dict]:
    r = requests.get(
        f"{REST_URL}/{table}",
        params=params,
        headers=sb_headers(),
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def tg_post(method: str, payload: dict) -> None:
    requests.post(f"{TG_API}/{method}", json=payload, timeout=10)


def send_msg(chat_id: int, text: str, keyboard: list | None = None) -> None:
    payload = {"chat_id": chat_id, "text": text[:4000]}
    if keyboard:
        payload["reply_markup"] = {"inline_keyboard": keyboard}
    tg_post("sendMessage", payload)


def answer_cb(cb_id: str) -> None:
    tg_post("answerCallbackQuery", {"callback_query_id": cb_id})


def is_teacher(user_id: int) -> bool:
    return not ADMIN_IDS or user_id in ADMIN_IDS


def show_class_picker(chat_id: int) -> None:
    rows = sb_select("groups", {"select": "chat_id,title", "order": "title.asc"})
    if not rows:
        send_msg(chat_id, "Chưa có lớp nào. Hãy thêm bot vào group lớp và gửi 1 tin nhắn.")
        return
    kb = [[{"text": f"📁 {r['title']}", "callback_data": f"cd:{r['chat_id']}"}] for r in rows]
    send_msg(chat_id, "Chọn lớp muốn vào (giống cd):", kb)


def show_class_home(teacher_id: int, chat_id: int, group_id: int) -> None:
    groups = sb_select("groups", {"select": "title", "chat_id": f"eq.{group_id}", "limit": "1"})
    title = groups[0]["title"] if groups else str(group_id)

    sess = sb_select(
        "teacher_sessions",
        {"select": "last_viewed_at", "teacher_id": f"eq.{teacher_id}", "limit": "1"},
    )
    last_viewed = sess[0]["last_viewed_at"][:16].replace("T", " ") if (sess and sess[0].get("last_viewed_at")) else "Chưa từng xem"

    kb = [
        [{"text": "🆕 Tin mới từ lần xem trước", "callback_data": "new_msgs"}],
        [{"text": "🕘 Lịch sử các lần đã xem", "callback_data": "history_list"}],
        [{"text": "👩‍🎓 Danh sách & chi tiết học viên", "callback_data": "students_list"}],
        [{"text": "📂 Đổi lớp", "callback_data": "pick_class"}],
    ]
    send_msg(chat_id, f"Đang ở lớp: {title}\nLần xem gần nhất: {last_viewed}", kb)


def handle_callback(cb: dict) -> None:
    user_id = cb["from"]["id"]
    chat_id = cb["message"]["chat"]["id"]
    data = cb.get("data", "")
    answer_cb(cb["id"])

    msg_id = cb["message"]["message_id"]
    answer_cb(cb["id"], "Đang xử lý...")

    if data == "new_msgs":
        edit_msg(chat_id, msg_id, "⏳ Đang tải và tổng hợp tin mới, vui lòng chờ...")
        # ... chạy truy vấn + summarize_messages ...
        edit_msg(chat_id, msg_id, f"Tổng hợp {len(msgs)} tin mới:\n\n{summary}")
        show_class_home(user_id, chat_id, group_id)

    if not is_teacher(user_id):
        send_msg(chat_id, "Bạn không có quyền truy cập mục quản lý lớp.")
        return

    if data == "pick_class":
        show_class_picker(chat_id)

    elif data.startswith("cd:"):
        group_id = int(data.split(":")[1])
        sb_upsert(
            "teacher_sessions",
            {"teacher_id": user_id, "current_chat_id": group_id, "updated_at": now_iso()},
            "teacher_id",
        )
        show_class_home(user_id, chat_id, group_id)

    elif data == "new_msgs":
        sess = sb_select(
            "teacher_sessions",
            {"select": "current_chat_id,last_viewed_at", "teacher_id": f"eq.{user_id}", "limit": "1"},
        )
        if not sess or not sess[0].get("current_chat_id"):
            show_class_picker(chat_id)
            return

        group_id = sess[0]["current_chat_id"]
        last_viewed = sess[0].get("last_viewed_at")
        params = {
            "select": "user_id,text,created_at",
            "chat_id": f"eq.{group_id}",
            "order": "id.asc",
            "limit": "80",
        }
        if last_viewed:
            params["created_at"] = f"gt.{last_viewed}"

        msgs = sb_select("messages", params)
        if not msgs:
            send_msg(chat_id, "Không có tin nhắn mới kể từ lần xem trước.")
            show_class_home(user_id, chat_id, group_id)
            return

        students = sb_select("students", {"select": "user_id,full_name"})
        name_map = {s["user_id"]: (s.get("full_name") or "Ẩn danh") for s in students}

        lines = [
            f"[{m['created_at'][5:16].replace('T', ' ')}] {name_map.get(m['user_id'], 'Ẩn danh')}: {m['text']}"
            for m in msgs
        ]
        summary = "\n".join(lines)[:3500]
        from_t = msgs[0]["created_at"]
        to_t = msgs[-1]["created_at"]

        sb_insert(
            "view_history",
            {
                "teacher_id": user_id,
                "chat_id": group_id,
                "from_time": from_t,
                "to_time": to_t,
                "summary_text": summary,
            },
        )
        sb_patch("teacher_sessions", {"teacher_id": f"eq.{user_id}"}, {"last_viewed_at": to_t})
        send_msg(chat_id, f"Tổng hợp {len(msgs)} tin mới:\n\n{summary}")
        show_class_home(user_id, chat_id, group_id)

    elif data == "history_list":
        sess = sb_select(
            "teacher_sessions",
            {"select": "current_chat_id", "teacher_id": f"eq.{user_id}", "limit": "1"},
        )
        if not sess or not sess[0].get("current_chat_id"):
            show_class_picker(chat_id)
            return
        group_id = sess[0]["current_chat_id"]
        rows = sb_select(
            "view_history",
            {
                "select": "id,created_at",
                "teacher_id": f"eq.{user_id}",
                "chat_id": f"eq.{group_id}",
                "order": "id.desc",
                "limit": "5",
            },
        )
        if not rows:
            send_msg(chat_id, "Chưa có lịch sử lần xem nào cho lớp này.")
            return
        kb = [
            [{"text": f"📄 #{r['id']} ({r['created_at'][5:16].replace('T', ' ')})", "callback_data": f"hist:{r['id']}"}]
            for r in rows
        ]
        send_msg(chat_id, "Chọn lần xem trước để mở lại:", kb)

    elif data.startswith("hist:"):
        hid = int(data.split(":")[1])
        rows = sb_select(
            "view_history",
            {"select": "created_at,summary_text", "id": f"eq.{hid}", "teacher_id": f"eq.{user_id}", "limit": "1"},
        )
        if rows:
            send_msg(chat_id, f"Lịch sử #{hid} ({rows[0]['created_at'][:16].replace('T', ' ')}):\n\n{rows[0]['summary_text']}")

    elif data == "students_list":
        sess = sb_select(
            "teacher_sessions",
            {"select": "current_chat_id", "teacher_id": f"eq.{user_id}", "limit": "1"},
        )
        if not sess or not sess[0].get("current_chat_id"):
            show_class_picker(chat_id)
            return
        group_id = sess[0]["current_chat_id"]
        enrolls = sb_select("enrollments", {"select": "user_id", "chat_id": f"eq.{group_id}"})
        uids = [e["user_id"] for e in enrolls]
        if not uids:
            send_msg(chat_id, "Chưa có học viên nào ở lớp này.")
            return
        students = sb_select("students", {"select": "user_id,student_code,full_name", "user_id": f"in.({','.join(map(str, uids))})"})
        kb = [
            [{"text": f"{s.get('student_code') or 'Mã?'} - {s.get('full_name') or 'Ẩn danh'}", "callback_data": f"stu:{s['user_id']}"}]
            for s in students
        ]
        send_msg(chat_id, "Bấm vào học viên để xem chi tiết:", kb)

    elif data.startswith("stu:"):
        uid = int(data.split(":")[1])
        sess = sb_select(
            "teacher_sessions",
            {"select": "current_chat_id", "teacher_id": f"eq.{user_id}", "limit": "1"},
        )
        group_id = sess[0]["current_chat_id"]
        st = sb_select("students", {"select": "student_code,full_name,username,note", "user_id": f"eq.{uid}", "limit": "1"})[0]
        msgs = sb_select(
            "messages",
            {"select": "text,created_at", "chat_id": f"eq.{group_id}", "user_id": f"eq.{uid}", "order": "id.desc", "limit": "3"},
        )
        recent = "\n- " + "\n- ".join(m["text"] for m in msgs) if msgs else "Chưa có"
        info = (
            f"Mã SV: {st.get('student_code') or 'Chưa có'}\n"
            f"Họ tên: {st.get('full_name') or 'Ẩn danh'}\n"
            f"Username: @{st['username']}" if st.get("username") else f"Mã SV: {st.get('student_code') or 'Chưa có'}\nHọ tên: {st.get('full_name') or 'Ẩn danh'}\nUsername: không có"
        )
        info += f"\nGhi chú: {st.get('note') or '-'}\n3 tin gần nhất:{recent}"
        send_msg(chat_id, info)


def handle_update(update: dict) -> None:
    if "callback_query" in update:
        handle_callback(update["callback_query"])
        return

    msg = update.get("message")
    if not msg or "text" not in msg:
        return

    chat = msg["chat"]
    chat_id = chat["id"]
    chat_type = chat.get("type", "private")
    user = msg.get("from", {})
    uid = user.get("id")
    username = user.get("username", "")
    full_name = f"{user.get('first_name', '')} {user.get('last_name', '')}".strip()
    text = msg["text"].strip()

    sb_upsert("students", {"user_id": uid, "username": username, "full_name": full_name}, "user_id")

    if chat_type in ("group", "supergroup"):
        title = chat.get("title", str(chat_id))
        sb_upsert("groups", {"chat_id": chat_id, "title": title}, "chat_id")
        sb_upsert("enrollments", {"chat_id": chat_id, "user_id": uid}, "chat_id,user_id")

        if text.startswith("/dangky"):
            raw = text.replace("/dangky", "", 1).strip()
            parts = [p.strip() for p in raw.split("|")]
            if len(parts) >= 2:
                code, name = parts[0], parts[1]
                note = parts[2] if len(parts) > 2 else ""
                sb_patch("students", {"user_id": f"eq.{uid}"}, {"student_code": code, "full_name": name, "note": note})
                send_msg(chat_id, f"Đã lưu thông tin: {code} - {name}")
            else:
                send_msg(chat_id, "Cú pháp: /dangky <Mã SV> | <Họ tên> | <Ghi chú>")
        elif not text.startswith("/"):
            sb_insert("messages", {"chat_id": chat_id, "user_id": uid, "text": text})
    else:
        if is_teacher(uid) and (text.startswith("/start") or text.startswith("/menu")):
            show_class_picker(chat_id)

def sb_delete(table: str, params: dict) -> None:
    r = requests.delete(
        f"{REST_URL}/{table}",
        params=params,
        headers=sb_headers("return=minimal"),
        timeout=10,
    )
    r.raise_for_status()


def get_role(user_id: int) -> str | None:
    # 1. Bootstrap Admin từ env luôn lớn nhất, không bao giờ bị xóa
    if user_id in ADMIN_IDS:
        return "admin"

    rows = sb_select(
        "user_roles",
        {"select": "role", "user_id": f"eq.{user_id}", "limit": "1"},
    )
    if not rows:
        return None
    role = rows[0].get("role")
    return role if role in ("admin", "manager") else "manager"


def can_manage_users(role: str | None) -> bool:
    return role in ("admin", "manager")


def grant_manager(actor_id: int, target_id: int) -> tuple[bool, str]:
    actor_role = get_role(actor_id)
    if not can_manage_users(actor_role):
        return False, "Bạn không có quyền cấp quyền."
    if target_id in ADMIN_IDS:
        return False, "Không thể ghi đè quyền của Admin gốc."

    sb_upsert(
        "user_roles",
        {"user_id": target_id, "role": "manager", "granted_by": actor_id},
        "user_id",
    )
    return True, f"Đã cấp quyền Manager cho ID {target_id}."


def revoke_role(actor_id: int, target_id: int) -> tuple[bool, str]:
    actor_role = get_role(actor_id)
    if not can_manage_users(actor_role):
        return False, "Bạn không có quyền xóa quyền."

    # Không ai được xóa Admin gốc (hoặc bất kỳ Admin nào nếu bạn muốn khóa cứng)
    if target_id in ADMIN_IDS or get_role(target_id) == "admin":
        return False, "Không thể xóa quyền của Admin."

    sb_delete("user_roles", {"user_id": f"eq.{target_id}"})
    return True, f"Đã xóa quyền của ID {target_id}."

def edit_msg(chat_id: int, message_id: int, text: str, keyboard: list | None = None) -> None:
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text[:4000]}
    if keyboard:
        payload["reply_markup"] = {"inline_keyboard": keyboard}
    tg_post("editMessageText", payload)


def answer_cb(cb_id: str, text: str = "Đang xử lý...") -> None:
    tg_post("answerCallbackQuery", {"callback_query_id": cb_id, "text": text, "show_alert": False})


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            handle_update(json.loads(body.decode("utf-8")))
        except Exception as e:
            print("Webhook error:", e)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

