# Runbook triển khai & xử lý lỗi — Little Mary v2

## 1. Thứ tự cài đặt

1. **Supabase SQL**
   - Nếu project chưa có schema legacy: chạy `sql/schema.sql` (không bắt buộc cho v2, chỉ để bảo toàn legacy).
   - Không sửa/chạy lại `sql/little_mary.sql` nếu bảng `mary_*` đã tồn tại.
   - Chạy **`sql/little_mary_v2.sql`** trong Supabase SQL Editor (idempotent, chỉ tạo bảng `lm2_*` + RPC + RLS lockdown; không drop bảng cũ).
   - **RLS:** file SQL bật RLS và revoke `anon`/`authenticated` trên mọi bảng + RPC `lm2_*` (service_role bypass RLS nên server vẫn chạy; publishable key không đọc/ghi trực tiếp được dữ liệu học viên). Nếu đã chạy SQL trước bản có RLS, **chạy lại `sql/little_mary_v2.sql`** (idempotent) để áp dụng RLS.
   - **Demo `/nextday`:** 2 RPC `lm2_rpc_confirm_day`/`lm2_rpc_mark_rest` đọc offset `demo:offset:<uid>` trong `lm2_bot_state` để chấp nhận ngày ảo cho lớp demo. Sau khi cập nhật code demo, **chạy lại `sql/little_mary_v2.sql`** một lần nữa để cập nhật 2 function này.
   - **Duyệt đăng ký & chuyển lớp:** `sql/little_mary_v2.sql` thêm cột `lm2_class_memberships.approved` (default true cho dữ liệu cũ) và bảng `lm2_transfer_requests`. **Bắt buộc chạy lại `sql/little_mary_v2.sql`** sau khi deploy code mới để duyệt pending/chuyển lớp hoạt động. Nếu chưa chạy, học sinh mới đăng ký vẫn có thể lỗi vì cột `approved` chưa có.
   - **Config demo:** `demo_mode` trong `content/settings.json` (mặc định true) hoặc nút **Demo mode** trên Super Admin (ghi `config:demo_mode` vào `lm2_bot_state`, có hiệu lực ngay không cần deploy). Tắt để `/nextday` bị khóa, lớp demo thành lớp bình thường và không sync Sheet inline.
   - Tạo lớp demo + tab Sheets: `python3 scripts/create_demo_class.py` (cần `.env.local` + `google-auth`). Script tạo `Class Demo`, lưu `demo:class_id`, gán `ADMIN_IDS` làm giáo viên, tạo tab `Class Demo`.
2. **Vercel env** (Production; thêm Preview nếu cần) — xem bảng dưới.
3. **Redeploy Production** để function đọc env mới và cài `google-auth` từ `requirements.txt`.
4. **Set webhook** (kèm secret_token nếu có):
   ```bash
   curl -sS -H "Authorization: Bearer $CRON_SECRET" \
     "https://<domain>/api/webhook?diag=1&setwebhook=1"
   ```
   Kiểm tra `get_me`, `webhook_after`, `lm2_tables: "ok"` trong JSON.
5. **Seed** (chọn 1 cách):
   - Cron secret:
     ```bash
     curl -sS -X POST -H "Authorization: Bearer $CRON_SECRET" -H "Content-Type: application/json" \
       -d '{"action":"seed_all"}' "https://<domain>/api/cron"
     ```
   - Hoặc vào `https://<domain>/api/admin` → đăng nhập Supabase Auth → bấm **🧪 Tạo mock data**.
   - `seed_all` = nạp 1000 từ vào `lm2_vocab_words` + tạo 3 lớp/30 học viên mock/lịch sử 7 ngày + outbox Sheets.
6. **Chạy cron thủ công** để worker tạo tab/format và gửi:
   ```bash
   curl -sS -H "Authorization: Bearer $CRON_SECRET" "https://<domain>/api/cron"
   ```
   **Lưu ý Vercel Python:** project dùng `[tool.vercel] entrypoint = "api.webhook:handler"`, nên Vercel có thể route mọi `/api/*` vào handler webhook. `mary/lm2http.py` phân loại request theo path/query/body/header: `/api/admin` → admin UI/API, `/api/cron` (hoặc webhook `?cron=1`) → cron, còn lại → Telegram webhook. Vì vậy cả `/api/admin` và `/api/cron` hoạt động dù chỉ 1 entrypoint được deploy.
   Kiểm tra nhanh sau redeploy:
   - `GET /api/webhook?diag=1` → `lm2_tables: "ok"`, `google_configured: true`, `request_path` đúng, `admin_ids_count > 0`.
   - `GET /api/admin` → HTML admin; `GET /api/admin?action=config` → JSON có `supabase_url` + publishable key.
   - `GET /api/cron` (không header) → JSON 401 `unauthorized` (không còn trả chuỗi webhook).
7. **Kiểm tra Google Sheets**: tab `Register Log`, `Dashboard`, 3 tab `Class 2026-1/2/3` có header + dữ liệu; tab lớp dùng format light/pastel; các lần sync sau không đổi format do người dùng tự chỉnh.

## 2. Environment Variables

| Biến | Bắt buộc | Ghi chú |
|---|---:|---|
| `TELEGRAM_BOT_TOKEN` | ✅ | Bot token |
| `TELEGRAM_WEBHOOK_SECRET` | ✅/khuyến nghị | Khớp `secret_token` khi setWebhook; v2 kiểm tra strict |
| `CRON_SECRET` | ✅ | Phải trùng GitHub Actions secret |
| `SUPABASE_URL` | ✅ | Project URL |
| `SUPABASE_SECRET_KEY` | ✅ | Service role key (server-only; alias `SUPABASE_SERVICE_ROLE_KEY` cũ vẫn đọc được) |
| `SUPABASE_PUBLISHABLE_KEY` | ✅ cho admin | Apikey cho Supabase Auth login phía client |
| `SUPABASE_JWKS_URL` | Tùy | Chỉ dùng nếu website ngoài verify JWT local |
| `ADMIN_IDS` | ✅ | Telegram numeric ID giáo viên bootstrap |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | ✅ | JSON service account (server-only); **bắt buộc cho sync Sheets** (diag `google_configured: true` mới chạy) |
| `GOOGLE_SPREADSHEET_ID` | ✅ | `1FxPRYdm5_PhLyQkMgyEpypOkF8vjdvsqeO0AMT-QibM` |
| `DEFAULT_REMINDER_TIME` | Tùy | Mặc định `10:00` |
| `TEACHER_REPORT_TIME` | Tùy | Mặc định `21:00` |
| `SUPER_ADMIN_EMAILS` | Tùy | Danh sách email Super Admin bootstrap, cách nhau dấu phẩy |

Không cần `LLM_API_KEY`/`LLM_BASE_URL`/`LLM_MODEL`; v2 không đọc các biến này.

GitHub Actions:
- Repo → Settings → Secrets and variables → Actions → Secret `CRON_SECRET` (trùng Vercel).
- Variable `LITTLE_MARY_CRON_URL` nếu domain khác `https://chat-bot-telegram-tu-hoc-lab.vercel.app/api/cron`.
- Workflow `little-mary-cron.yml` giữ mỗi 10 phút; GMT+7 logic nằm ở code.

## 3. Super Admin (website)

- URL: `https://<domain>/api/admin` (HTML nhúng, không cần build frontend).
- Xác thực: Supabase Auth email/password. Bật Auth trên Supabase và tạo user (Authentication → Users → Add user).
- Cấp quyền Super Admin: đặt `SUPER_ADMIN_EMAILS` trên Vercel (rồi redeploy), hoặc thêm email vào bảng `lm2_admins` active:
   ```sql
   INSERT INTO lm2_admins (email, role, active) VALUES ('you@example.com', 'super_admin', TRUE)
   ON CONFLICT (email) DO UPDATE SET active = TRUE;
   ```
   (Sau khi bật RLS, chỉ service_role/server đọc bảng này; UI/API admin đọc qua server.)
- Thiết lập ban đầu nếu chưa có admin nào: chạy SQL trên.
- Không lưu token/password trong source hay localStorage của trang (token giữ trong bộ nhớ trang).
- Contract API: `docs/LM2-ADMIN-API.md`.

## 4. Google Sheets

- Spreadsheet: `1FxPRYdm5_PhLyQkMgyEpypOkF8vjdvsqeO0AMT-QibM`; Service Account phải được Share quyền **Editor**.
- Worker `lm2sheets.process_outbox` chạy trong cron mỗi tick:
  - tạo tab thiếu (`Register Log`, `Dashboard`, tab lớp mới),
  - ghi header nếu tab trống; format một lần; set `sheet_design_applied`,
  - upsert dòng theo `Record Key` cột U (tab lớp) / cột L (Register Log),
  - retry exponential backoff: `attempts` tăng, `next_attempt_at` giãn tới 1 giờ; `attempts >= 8` → `failed` (thấy trên admin, bấm retry).
- Nếu Supabase lưu thành công nhưng Google lỗi: dữ liệu Supabase là chuẩn; outbox pending tự retry; lớp vẫn tồn tại.
- Không ghi đè format người dùng: design chỉ áp dụng khi tạo tab/ghi header lần đầu.

## 5. Xử lý lỗi nhanh

| Triệu chứng | Nguyên nhân / xử lý |
|---|---|
| Webhook trả 401 | `TELEGRAM_WEBHOOK_SECRET` không khớp `secret_token`; gọi `?diag=1&setwebhook=1` với Bearer CRON_SECRET để set lại. |
| `/api/cron` 401/503 | Sai `CRON_SECRET` hoặc chưa set secret; 503 = chưa cấu hình env. |
| `lm2_tables: error` trong diag | Chưa chạy `sql/little_mary_v2.sql`. |
| Bot không trả lời callback | Xem log Vercel `lm2_callback_error`/`lm2_message_error`; kiểm tra bảng `lm2_sessions`/`lm2_updates`. |
| Cron không gửi nhắc | Kiểm tra `lm2_students.reminder_time` (GMT+7), `lm2_cycles.status='active'`, `lm2_job_runs` key `lm2:remind:<uid>:<date>` (nếu đã claim thì không gửi lại). |
| Không nhận báo cáo giáo viên | Kiểm tra `lm2_teacher_classes` có phân công, `lm2_teachers.active`, giờ ≥ 21:00 (hoặc catch-up ngày trước), log `lm2_teacher_report_send_failed`. |
| Sheet chưa có dữ liệu | `lm2_sheet_outbox` status pending/failed; kiểm tra `GOOGLE_*` env, share Editor, xem `last_error`; bấm retry trên admin hoặc gọi `retry_sync`. |
| Lớp mới chưa có tab | `sheet_sync_status=pending`; cron worker sẽ tạo; retry nếu lỗi Google. |
| Chuyển lớp bị chặn | Chỉ lớp nguồn phải được phân công cho giáo viên; học viên phải còn active trong lớp nguồn; lỗi `concurrent_transfer` → thử lại. |
| Callback bấm nhiều lần | Tick/confirm/rest idempotent nhờ `lm2_points_ledger` unique + RPC; callback ngày cũ trả "Ngày này đã kết thúc". |

## 6. Rollback (không xóa legacy)

1. Tạm dừng GitHub Actions cron (disable workflow) để dừng gửi tin/ghi Sheets.
2. Nếu cần quay về bot cũ: revert commit/block entry `api/webhook.py` + `api/cron.py` (git); các module legacy còn nguyên.
3. Dữ liệu v2 nằm riêng trong bảng `lm2_*`; không chạm bảng legacy. **Không drop bảng `lm2_*` trên production nếu chưa backup** (`pg_dump`/Supabase backup trước).
4. Gỡ RPC (an toàn, không ảnh hưởng dữ liệu):
   ```sql
   DROP FUNCTION IF EXISTS lm2_rpc_confirm_day(BIGINT, DATE, TEXT[]);
   DROP FUNCTION IF EXISTS lm2_rpc_mark_rest(BIGINT, DATE);
   DROP FUNCTION IF EXISTS lm2_rpc_transfer_student(BIGINT, BIGINT, BIGINT, TEXT);
   DROP FUNCTION IF EXISTS lm2_rpc_create_class(BIGINT, TEXT, TEXT, TEXT);
   DROP FUNCTION IF EXISTS lm2_rpc_start_cycle(BIGINT, TEXT, DATE);
   ```
5. Google Sheets: không xóa tab; nếu cần ngừng sync chỉ tắt env `GOOGLE_*` hoặc dừng cron.

## 7. Nâng cấp từ phiên bản cũ

- Không có migration dữ liệu từ nhóm Telegram/chiến dịch cũ; học viên cũ cần `/start` trong DM để onboarding mới.
- Bảng `mary_*` và `students/groups/enrollments/messages/...` giữ nguyên, không bị workflow mới đọc/ghi.
- Lệnh bot cũ (`/demo`, `/capquyen`, cài đặt chiến dịch, Little Mary+) không còn trong entry flow mới; `mary/ai.py` không được import.
- Sau khi deploy v2, bản diễn đàn/demo cũ ngừng gửi tin vì `api/cron.py` chỉ chạy `lm2cron`; muốn quay lại dùng rollback mục 6.
