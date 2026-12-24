# Audit hiện trạng & quyết định kiến trúc — Little Mary v2

## 1. Hiện trạng repository (trước khi tái cấu trúc)

- Runtime: Vercel Serverless Python (`api/webhook.py`, `api/cron.py`); `vercel.json` cấu hình 2 function.
- Scheduler: GitHub Actions `little-mary-cron.yml` gọi `/api/cron` mỗi 10 phút, xác thực `Authorization: Bearer CRON_SECRET`.
- DB: Supabase qua REST/PostgREST (`mary/db.py`, `mary/core.py`).
- Bot cũ: thử thách 7 ngày theo Telegram Group — `mary/bot.py`, `engine.py`, `daily.py`, `report.py`, `playbook.py`, `scoring.py`, `demo.py`, `ai.py`; AI tùy chọn (DeepSeek), 19 bảng `mary_*` (`sql/little_mary.sql`) và các bảng legacy (`sql/schema.sql`).
- Có i18n `locales/{vi,en,ru}.json`, Telegram API wrapper `mary/tg.py`, timezone `Asia/Ho_Chi_Minh`.
- Website hiện tại chỉ có `public/index.html` tĩnh; project `Tu-Hoc-Lab` bên cạnh dùng cùng Google Spreadsheet `1FxPRYdm5_PhLyQkMgyEpypOkF8vjdvsqeO0AMT-QibM` qua Service Account.

## 2. Tái sử dụng (giữ nguyên)

- `mary/core.py`: env, timezone, HTTP session, logging.
- `mary/db.py`: REST helpers (`sb_select*`, `sb_insert`, `sb_upsert`, `sb_patch`, `sb_delete`, headers).
- `mary/tg.py`: send/edit/answer/callback wrappers.
- `mary/i18n.py` + `locales/vi.json` (fallback vi cho en/ru).
- Cấu trúc entry Vercel, GitHub Actions cron, `vercel.json`.
- Cơ chế dedup/lock/job key: nhân bản thành bảng `lm2_*` riêng (không dùng bảng legacy `mary_*`).

## 3. Legacy (ẩn khỏi runtime mới, không xóa)

- Không import `mary.bot`, `mary.daily`, `mary.engine`, `mary.report`, `mary.demo`, `mary.scoring`, `mary.playbook`, `mary.ai` từ entry mới.
- `api/webhook.py` và `api/cron.py` chỉ gọi `mary.lm2bot` và `mary.lm2cron`.
- Không dùng Telegram Group cho giao bài, nhận bài, chấm điểm, báo cáo; chỉ DM.
- Không xóa/rename/truncate bảng cũ (`students`, `groups`, `enrollments`, `messages`, `teacher_sessions`, `view_history`, `user_roles`, 19 bảng `mary_*`).
- `mary/ai.py` vẫn tồn tại nhưng không được import/gọi; không đọc env `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`.

## 4. Kiến trúc mới

- Content tĩnh có version: `content/curriculum_v1.json` (105 task = 7 day × 5 nút thắt × 3 lựa chọn, trích trực tiếp từ `Tu-Hoc-Lab-105-Nhiem-Vu-7-Ngay.docx`), `content/vocabulary_seed.vi.json` (1000 từ CEFR A1–C1), `content/settings.json` (mốc danh hiệu + giờ mặc định).
- DB mới prefix `lm2_*` trong `sql/little_mary_v2.sql` (idempotent, không drop legacy): students, teachers, classes, memberships (partial unique 1 lớp active/học viên), teacher_classes, cycles, daily_assignments (snapshot task + content version), ticks, task_completions, daily_status, notes, points_ledger (idempotency key), streak_state, badges, vocab_words, student_vocab, class_transfers, events, teacher_report_log, sheet_outbox, sessions, admins, admin_audit, updates, locks, job_runs, bot_state.
- RPC transaction (`lm2_rpc_confirm_day`, `lm2_rpc_mark_rest`, `lm2_rpc_transfer_student`, `lm2_rpc_create_class`, `lm2_rpc_start_cycle`) đảm bảo atomic + idempotent.
- Bot DM: `mary/lm2bot.py` — onboarding, 3 task/ngày, tick nhiều bằng inline keyboard, rest day, ghi chú, progress/streak/badges, từ vựng tĩnh, giáo viên tạo lớp/chuyển lớp/báo cáo.
- Cron: `mary/lm2cron.py` — chốt ngày (`UNCONFIRMED`), gửi nhắc theo giờ cá nhân (mặc định 10:00), tổng kết Day 7 + chọn nút thắt kế tiếp, trao mốc Streak, báo cáo giáo viên (mặc định 21:00), worker outbox Sheets, refresh Dashboard (throttle 30 phút).
- Google Sheets: `mary/lm2sheets.py` — service account JWT, tạo tab (`Register Log`, `Dashboard`, tab lớp), format light/pastel một lần, sync idempotent bằng `Record Key`, retry exponential backoff trong outbox.
- Super Admin: `api/admin.py` + `mary/lm2admin.py` + UI nhúng (`mary/lm2admin_ui.py`) — xác thực Supabase Auth server-side, phân quyền theo `lm2_admins`/`SUPER_ADMIN_EMAILS`, audit log.
- Mock data: `mary/lm2seed.py` — 3 lớp × 10 học viên + 2 giáo viên mock, lịch sử 7 ngày (active, nghỉ, bỏ phản hồi, chuyển lớp), outbox đẩy Sheets; trigger qua `api/cron?action=seed_all` hoặc nút trong admin.

## 5. Rủi ro & lưu ý

- Chưa có credentials production trong workspace nên chưa chạy migration/Google/Telegram thật; cần chạy SQL + env + seed sau deploy (xem `docs/LM2-RUNBOOK.md`).
- Bật kiểm tra `TELEGRAM_WEBHOOK_SECRET`: nếu Telegram webhook được set không kèm `secret_token`, request sẽ bị 401; dùng diag `setwebhook=1` để set lại.
- Supabase Auth phải bật và có user quản trị (email trong `SUPER_ADMIN_EMAILS` hoặc bảng `lm2_admins`) để vào `/api/admin`.
- Google Service Account phải được share Editor spreadsheet; `GOOGLE_SERVICE_ACCOUNT_JSON` + `GOOGLE_SPREADSHEET_ID` đặt trên Vercel của project bot.
- 3 tab lớp hiện có đang trống sẽ được ghi header + format một lần khi worker chạy; dữ liệu không bị xóa; user tự đổi format sau đó không bị ghi đè.
- Mock student/teacher có `is_mock=true`: cron log/truyền thống bỏ qua gửi Telegram tới các ID giả.
- Không còn chuyển ngôn ngữ trong bot mới (mặc định `vi`); chuỗi mới fallback `vi` cho `en`/`ru`.

## 6. Quyết định nghiệp vụ đã chốt

Xem `docs/LM2-ASSUMPTIONS.md` (các giả định cần Mary duyệt, gồm 18 task có biến thể không-AI trong `content/README-CONTENT.md`).
