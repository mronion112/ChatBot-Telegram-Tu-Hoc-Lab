# Super Admin API — Little Mary v2

Endpoint: `https://<domain>/api/admin`
Giao diện nhúng sẵn: mở `GET /api/admin` (HTML). Không có build frontend riêng; nếu website ngoài muốn tích hợp thì gọi API dưới đây.

## Xác thực

1. `GET /api/admin?action=config` (không cần token) → `{ ok, supabase_url, supabase_publishable_key }`.
2. Đăng nhập Supabase Auth phía client:
   `POST {supabase_url}/auth/v1/token?grant_type=password`
   header `apikey: {supabase_publishable_key}`, body `{ "email": "...", "password": "..." }`.
3. Gửi mọi request API với header `Authorization: Bearer <access_token>`.
4. Server gọi `${SUPABASE_URL}/auth/v1/user` để verify token, lấy email; chỉ cho phép nếu email nằm trong `lm2_admins` (active) hoặc `SUPER_ADMIN_EMAILS`. Role từ client không được tin.

## Actions

| Action | Method | Params | Kết quả |
|---|---|---|---|
| `overview` | GET | — | counts, classes (kèm teachers), teachers, audit gần đây |
| `teachers` | GET | — | danh sách `lm2_teachers` |
| `add_teacher` | POST | `user_id`, `display_name?` | thêm/bật giáo viên theo Telegram numeric ID |
| `set_teacher_active` | POST | `user_id`, `active` | bật/tắt giáo viên (không xóa lịch sử) |
| `set_student_active` | POST | `user_id`, `active` | vô hiệu hóa/kích hoạt lại học viên (không xóa lịch sử; ghi event DEACTIVATED + Register Log khi tắt) |
| `assign_teacher` | POST | `class_id`, `teacher_id` | gán giáo viên vào lớp |
| `unassign_teacher` | POST | `class_id`, `teacher_id` | gỡ phân công |
| `roster` | GET | `class_id` | học viên active của lớp + streak + lịch sử chuyển lớp |
| `sync_status` | GET | — | outbox pending/failed + trạng thái sync từng lớp |
| `retry_sync` | POST | `record_key?` | đặt lại 1 record hoặc toàn bộ `failed` về `pending` |
| `transfers` | GET | — | 100 lần chuyển lớp gần nhất (kèm tên lớp/học viên) |
| `audit` | GET | — | 100 audit log gần nhất |
| `seed_mock` | POST | — | chạy `seed_vocab` + `seed_mock` (guard: nếu đã có mock student thì bỏ qua mock) |
| `admins` | GET | — | danh sách Super Admin (`lm2_admins`) |
| `add_admin` | POST | `email` | thêm email vào `lm2_admins` |

Mọi action ghi vào `lm2_admin_audit` (trừ action đọc) với email admin, target, details.

## Ví dụ curl

```bash
TOKEN="<supabase access token>"
curl -sS -H "Authorization: Bearer $TOKEN" "https://<domain>/api/admin?action=overview"
curl -sS -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"action":"assign_teacher","class_id":1,"teacher_id":123456789}' "https://<domain>/api/admin"
```

## Bảo mật

- `SUPABASE_SECRET_KEY`, `GOOGLE_SERVICE_ACCOUNT_JSON`, bot token chỉ ở server env; không trả về browser.
- `/api/admin?action=config` chỉ trả publishable key + Supabase URL (an toàn cho client).
- UI giữ access token trong bộ nhớ trang, không localStorage; đăng xuất/reload sẽ mất token.
- Không có vai trò Super Admin trong Telegram; giáo viên quản lý lớp qua bot DM theo phân công.
