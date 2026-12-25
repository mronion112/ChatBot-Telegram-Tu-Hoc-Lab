# Test report — Little Mary v2

## Đã chạy thực tế trong workspace

```bash
python3 -m unittest discover -s tests -v
```

Kết quả: **88 tests OK**.

| File | Nội dung |
|---|---|
| `tests/test_content.py` | 105 task, 7 day × 5 nút thắt × 3, ID unique, nguồn/bot text, CEFR A1–C1, 18 adaptation không-AI, không có chữ `AI`/`prompt` trong bot text, snapshot 3 task |
| `tests/test_vocab.py` | 1000 từ, phân bổ 250/250/250/150/100, đủ nghĩa Việt + IPA + POS, metadata nguồn, lọc CEFR |
| `tests/test_scoring.py` | HH:MM, day_no theo lịch, streak liên tiếp/đứt/quay lại/cùng ngày, xếp hạng 1,2,2,4, mốc danh hiệu, validate tên lớp, Record Key, status labels, callback data ≤ 64 bytes |
| `tests/test_report.py` | Hàng tab lớp 21 cột (☑/□, điểm, streak, vocab, note, Record Key), phân biệt COMPLETED/REST_DAY/UNCONFIRMED, Register Log 12 cột, báo cáo giáo viên, tổng kết Day 7, Dashboard, leaderboard |
| `tests/test_bot_keyboards.py` | Keyboard học viên/giáo viên, callback data ≤ 64 bytes, nút mở tick `tick\|date` vs toggle `t\|date\|task`, `nk\|knot`, ngày chu kỳ kế tiếp, parse ngày, format toàn bộ template `lm2.*`, nút chuyển chế độ |
| `tests/test_roles.py` | Giáo viên `/start`/lệnh học sinh dùng luồng học sinh; lệnh+nút giáo viên vẫn check quyền; `/createclass`/`/move_student` + callback tạo/chuyển lớp báo dùng website; `home_s`/`home_t`/`student_open`/`teacher_open`/legacy `home` routing; `/menu` ưu tiên dashboard học sinh nếu đã onboarding; plain text giáo viên+student lưu ghi chú |
| `tests/test_http_routing.py` | Phân loại `/api/admin`, `/api/cron`, `?cron=1`, `home`/Telegram POST, path bị rewrite; handle_admin (HTML/config/auth/dispatch/lỗi); handle_cron (503/401/seed/run/lỗi) |
| `tests/test_demo_nextday.py` | `_today_for` theo offset; `/nextday` từ chối non-demo; `/nextday` bị khóa khi `demo_mode=false`; demo Day1→Day2 tạo assignment + gửi daily; Day7→`_finalize_demo_cycle`; tổng kết Day7 + nút chọn knot; `_sync_demo_sheets` chỉ sync demo, nuốt lỗi Google; `_enqueue_daily_if_exists` gọi sync demo |
| `tests/test_admin_approvals.py` | Pending view; approve 1/tất cả (start cycle, event, Register Log, notify); reject; add student trực tiếp + validation; create class + duplicate; tạo/duyệt yêu cầu chuyển lớp; đổi lớp trực tiếp; set demo mode; onboarding tạo pending; `/today` hiện thông báo chờ duyệt; demo_mode helpers |
| `tests/test_sheets_logic.py` | Range quote tên tab, cấu trúc request format light (header/banding/filter/width/conditional status), tạo tab mới vs tab trống vs tab custom (không ghi đè), không re-apply design khi flag true, dedup sync theo Record Key (batch update/append) |
| `tests/test_timezone_no_ai.py` | Biên ngày GMT+7 (23:59 / 00:00 UTC), fallback i18n vi, grep audit không import/call AI trong workflow mới & entrypoints |

## Integration test đã chạy trên Postgres 16 + PostgREST 12.2.3 (tạm, local)

- Apply `sql/little_mary_v2.sql` **2 lần liên tiếp** trên schema sạch → không lỗi (idempotent).
- Assertion SQL trực tiếp: `lm2_rpc_create_class` (tạo + trùng tên), `lm2_rpc_start_cycle` (active conflict, awaiting_next → active), `lm2_rpc_confirm_day` (+5 lần 1, confirm lại/tái chọn không cộng thêm, ledger 1 dòng, streak 1, invalid_tasks, date_closed), `lm2_rpc_mark_rest` (REST_DAY, sau đó confirm được, rest sau confirm bị chặn), `lm2_rpc_transfer_student` (đổi lớp, lịch sử, event, same_class/class_not_found), partial unique 1 lớp active được enforce.
- E2E qua REST (mock Telegram, Google tắt nên outbox skip): `seed_all` (1000 từ + 3 lớp × 10 học viên + 210 assignment + 241 outbox, ~0.8s), `_build_daily_batch` build 5 dòng 21 cột không lỗi, admin helpers (overview/roster/transfers/sync/audit), onboarding học viên qua callback thật (`ob|agree` → tên → lớp → B1 → knot → 10:00 → confirm), `/today`, mở tick, tick 2 → confirm → +5/Streak 1 → double-click confirm không nhân đôi → tái chọn còn 1 task vẫn 1 điểm/1 Streak → rest bị chặn, progress/streak/note/reminder/knot/level/vocab/quiz/notes history, Day 7 chọn knot mới (cycle cũ completed, cycle mới active, ngày bắt đầu đúng), teacher tạo lớp (ForceReply, chặn trùng tên, tạo 2 lớp + outbox + event), teacher gán lớp + chuyển học viên 4 bước (DB membership đổi, history row), báo cáo/board/danh sách/chi tiết/settings, `lm2cron.run_cron()` chạy 3 lần không lỗi, báo cáo lớp hoàn thành đủ statuses.
- Container test đã stop sau khi chạy; không có gì được đưa vào production từ bước test này.

## Kiểm tra deploy thật (24/12/2026, sau `c6a2ae9` → `eeacf68`)

- Trước `eeacf68`: `GET /api/webhook?diag=1` cho `get_me` OK (`little_maryvu_bot`), `bot_token_set: true`, `cron_secret_set: true`, `lm2_tables: "ok"`, webhook URL đúng, no error; `webhook_secret_set: false`.
- **Lỗi routing đã xác nhận:** mọi `/api/*` vào handler webhook (`/api/admin` trả text webhook, `/api/cron` trả 200 text) do `[tool.vercel] entrypoint`; cron GitHub Actions có thể báo success mà không chạy.
- Sau khi push `eeacf68` + Vercel redeploy:
  - `GET /api/admin` → **200 HTML** (admin UI, 16.5 KB).
  - `GET /api/admin?action=config` → **200 JSON**: `backend: little-mary-v2`, có `supabase_url` + publishable key.
  - `GET /api/cron` (không auth) → **401 JSON `{"ok": false, "error": "unauthorized"}`**.
  - `GET /api/admin?diag=1` → `request_path: "/api/admin"` (Vercel giữ nguyên path).
  - Diag: `supabase_url_set/secret/publishable: true`, `admin_ids_count: 2`, `lm2_tables: "ok"`, **`google_service_json_set: false`, `google_spreadsheet_id_set: false`, `google_configured: false`**, `super_admin_emails_count: 0`, `webhook_secret_set: false`.
- Đọc Supabase bằng publishable key (trước RLS): 9 bảng `lm2_*` đều **0 rows** (migration đã chạy, chưa seed) và **anon đọc được tất cả** → đã bổ sung RLS lockdown vào `sql/little_mary_v2.sql`.
- RLS đã test trên Postgres 16 tạm (giả lập role `anon`, `authenticated`, `service_role BYPASSRLS`): 27 bảng bật RLS; `anon` đọc bảng bị `insufficient_privilege` và gọi RPC bị chặn; `service_role` đọc bảng + gọi RPC OK.
- Demo `/nextday` RPC đã test trên Postgres 16 tạm: không offset → `date_closed`; có `demo:offset:<uid>=1` → `lm2_rpc_confirm_day`/`lm2_rpc_mark_rest` chấp nhận ngày `today+1` và ghi status đúng.
- Lớp demo `Class Demo` (id 4) đã tạo trong Supabase + tab `Class Demo` trong Google Sheets (sync ready, design applied), gán 2 ADMIN_IDS làm giáo viên, lưu `demo:class_id`.
- Schema mới (cột `lm2_class_memberships.approved`, bảng `lm2_transfer_requests`) đã test apply 2 lần liên tiếp (idempotent) trên Postgres 16 tạm với role Supabase: mặc định `approved=true` cho membership cũ, RLS bật cho bảng mới, luồng pending → approve → start cycle → transfer request → approve transfer chạy đúng.
- Smoke test admin read-only trên Supabase production sau khi thêm code: `public_config` có 5 knots + CEFR; `overview` OK (`demo_mode=true`); `pending_memberships` OK; `transfer_requests` trả `needs_sql=true` do chưa chạy lại SQL (đúng dự kiến).
- Chrome/JS: script admin UI đã kiểm tra `node --check` OK.
- Lỗi `/nextday` ngày 25/12/2026: user bấm `/nextday` (offset=1, assignment 26/12 đã tạo) nhưng khi xác nhận Day 2 nhận "Ngày này đã kết thúc" — do Supabase RPC `lm2_rpc_confirm_day` vẫn là bản cũ (chưa chạy lại `sql/little_mary_v2.sql`), so ngày ảo 26/12 với ngày thật 25/12. Đã xác nhận trạng thái DB đúng; cần chạy lại SQL thì RPC mới nhận offset.
- Việc còn phải làm trên production: chạy lại `sql/little_mary_v2.sql` (để áp RLS), thêm `GOOGLE_SERVICE_ACCOUNT_JSON` + `GOOGLE_SPREADSHEET_ID` trên Vercel Production → Redeploy, tạo Supabase Auth user + `lm2_admins`/`SUPER_ADMIN_EMAILS`, rồi trigger `seed_all` (nút admin/curl CRON_SECRET) + chạy `/api/cron` để sync Sheets; tùy chọn set `TELEGRAM_WEBHOOK_SECRET` + setWebhook.
- Chưa seed mock/ghi Sheets thật vì chưa có `CRON_SECRET`/admin Auth token trong workspace.

## Test cần môi trường production (chưa chạy — thiếu credentials thật)

Workspace không có env Supabase/Telegram/Google/CRON, không có CLI `vercel`/`supabase`, nên các test sau **chưa thể chạy** và chưa tuyên bố đã chạy:

- Telegram webhook: nhận update thật, reject secret sai, dedup `update_id`.
- Student `/start` → onboarding → chọn lớp/level/knot/time → `/today` → tick nhiều → confirm; `/today` lần 2 không duplicate; double click confirm không nhân đôi điểm/Streak.
- Rest day / UNCONFIRMED closing; Day 7 summary + chọn knot kế tiếp; Streak qua chu kỳ.
- Teacher `/createclass` tạo lớp + tab Sheets; `/move_student` 4 bước + lịch sử; phân quyền lớp.
- Google Sheets tạo tab/format một lần, sync record key không duplicate, retry khi timeout, không ghi đè format custom.
- Cron chạy 2 lần không gửi trùng/nhân đôi.
- `/api/admin` đăng nhập Supabase Auth + thao tác + audit.

## Checklist kiểm thử sau deploy (dùng tài khoản thật)

1. `GET /api/webhook?diag=1` → `lm2_tables: "ok"`, `get_me` ok; `diag=1&setwebhook=1` (Bearer CRON_SECRET) → webhook secret set.
2. Chạy `sql/little_mary_v2.sql`.
3. `POST /api/cron {"action":"seed_all"}` → `vocab.total=1000`, `mock.students=30`, `outbox>0`.
4. `GET /api/cron` (Bearer CRON_SECRET) → xem `sheets_outbox` processed, `close_past_days`, `badges`; chạy lại lần 2 → không duplicate (`shipped` không tăng bất thường).
5. Kiểm tra Google Sheet có 3 tab lớp + Register Log + Dashboard; không trùng Record Key.
6. Tài khoản học viên test: `/start` → chọn lớp/level/knot → `/today`; tick 2 việc → xác nhận → nhận "Xác nhận (2)" +5 + Streak 1; double click confirm → không +5 lần 2.
7. Tk học viên chọn 🌙 Hôm nay mình nghỉ → REST_DAY; báo cáo giáo viên phân biệt Nghỉ / Chưa phản hồi.
8. Tk giáo viên (ADMIN_IDS): `/createclass` → lớp mới + tab mới; `/move_student` → lịch sử + Register Log.
9. `/api/admin`: login, assign teacher, gán lớp, xem roster, retry sync, seed mock.
10. Disable cron, đổi ngày test (nếu cần) hoặc chờ tick: xác nhận không gửi tin trùng / không cộng điểm trùng.

## Ghi chú

- `scripts/build_curriculum.py` đã chạy: `wrote content/curriculum_v1.json tasks=105 adapted=18`.
- `scripts/build_vocabulary.py` đã chạy: `wrote content/vocabulary_seed.vi.json count=1000`.
- Chưa chạy `sql/little_mary_v2.sql` trên Postgres thật vì không có DB trong môi trường; cần chạy trên Supabase trước khi deploy.
