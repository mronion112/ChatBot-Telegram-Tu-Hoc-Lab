# Little Mary (`@little_maryvu_bot`) — Tự Học Lab v2

Chatbot Telegram **thuần rule-based** đồng hành học tiếng Anh hằng ngày theo bộ **105 nhiệm vụ (7 ngày × 5 nút thắt × 3 lựa chọn)**. Chạy trên **Vercel Serverless (Python)** + **Supabase REST/PostgREST** + **GitHub Actions cron**; Google Sheets là lớp báo cáo; Super Admin trên website `/api/admin`.

- **Không có AI/LLM**: không đọc `LLM_*`, không gọi DeepSeek/OpenAI/Gemini, không AI fallback. Nội dung lấy từ `content/curriculum_v1.json` và `content/vocabulary_seed.vi.json`.
- **DM only**: học viên và giáo viên tương tác với bot qua tin nhắn riêng; Telegram Group không nằm trong workflow mới.
- **Legacy an toàn**: 19 bảng `mary_*`, các bảng cũ (`students/groups/enrollments/...`) và module cũ (`mary/bot.py`, `engine.py`, `daily.py`, `ai.py`, ...) **không bị xóa** nhưng không được entrypoint mới import/gọi.

📖 Tài liệu: [Audit](docs/LM2-AUDIT.md) · [Runbook & rollback](docs/LM2-RUNBOOK.md) · [Giả định cần duyệt](docs/LM2-ASSUMPTIONS.md) · [Nội dung & 18 task không-AI](content/README-CONTENT.md) · [Admin API](docs/LM2-ADMIN-API.md) · [Test report](docs/LM2-TEST-REPORT.md) · [Hướng dẫn người dùng](docs/LM2-USER-GUIDE.vi.md)

## Cấu trúc project (v2)

```text
api/
  webhook.py         POST /api/webhook (Telegram, strict secret, dedup update_id) + diag/setwebhook + cron fallback
  cron.py            GET/POST /api/cron (Bearer CRON_SECRET) + action seed_all/seed_vocab/seed_mock
  admin.py           /api/admin: HTML Super Admin (GET no action) + JSON API (Supabase Auth JWT)
mary/
  core.py            Env, timezone Asia/Ho_Chi_Minh, HTTP session, log (tái sử dụng)
  db.py              Supabase REST helpers (tái sử dụng)
  tg.py              Telegram Bot API wrappers (tái sử dụng)
  i18n.py            t(lang, key) fallback vi (tái sử dụng)
  content.py         Load/validate curriculum, vocabulary, settings
  lm2db.py           DB lm2_*: RPC, dedup/lock/job, session, outbox, queries
  lm2scoring.py      Helper thuần: HH:MM, streth, xếp hạng, tên lớp, record key
  lm2report.py       Format hàng tab lớp/Register Log, báo cáo, tổng kết Day 7, Dashboard
  lm2sheets.py       Google Sheets client + format light + outbox worker
  lm2http.py         Dispatch dùng chung: phân loại /api/admin, /api/cron, Telegram webhook trên Vercel entrypoint
  lm2bot.py          Toàn bộ flow DM học viên + giáo viên + callback
  lm2cron.py         Chốt ngày, nhắc, Day 7, badges, báo cáo 21:00, outbox, Dashboard
  lm2seed.py         Seed 1000 từ + mock 3 lớp × 10 học viên + lịch sử 7 ngày
  lm2admin.py        Super Admin logic + verify Supabase Auth
  lm2admin_ui.py     HTML admin nhúng
  (bot.py, engine.py, daily.py, report.py, demo.py, scoring.py, playbook.py, ai.py — legacy, không dùng)
content/
  curriculum_v1.json        105 task + source/bot text + adaptation_note
  vocabulary_seed.vi.json   1000 từ CEFR A1–C1 (nghĩa Việt + IPA + POS + nguồn)
  settings.json             Mốc danh hiệu + giờ mặc định
locales/{vi,en,ru}.json     Chuỗi cũ + key lm2.* (vi; fallback vi cho en/ru)
sql/
  schema.sql, little_mary.sql   Legacy (giữ nguyên)
  little_mary_v2.sql            Bảng lm2_* + RPC (idempotent, không drop legacy)
scripts/
  build_curriculum.py, build_vocabulary.py
tests/                        Unit tests (unittest)
.github/workflows/little-mary-cron.yml   Gọi /api/cron mỗi 10 phút
vercel.json                   maxDuration 60 + includeFiles content/**
.env.example                  Placeholder env (không secret)
```

## Cài đặt nhanh

1. **SQL**: chạy `sql/little_mary_v2.sql` trong Supabase SQL Editor (không cần chạy lại `little_mary.sql` nếu đã có).
2. **Vercel env** (Production) rồi Redeploy:

| Biến | Bắt buộc | Ghi chú |
|---|---:|---|
| `TELEGRAM_BOT_TOKEN` | ✅ | Token bot |
| `TELEGRAM_WEBHOOK_SECRET` | ✅/khuyến nghị | Khớp `secret_token` của setWebhook (v2 verify strict) |
| `CRON_SECRET` | ✅ | Trùng GitHub Actions secret |
| `SUPABASE_URL` | ✅ | URL project Supabase |
| `SUPABASE_SECRET_KEY` | ✅ | Service role key (server-only) |
| `SUPABASE_PUBLISHABLE_KEY` | ✅ cho admin | Apikey cho Supabase Auth |
| `ADMIN_IDS` | ✅ | Telegram numeric ID các giáo viên bootstrap |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | ✅ | JSON service account (server-only) |
| `GOOGLE_SPREADSHEET_ID` | ✅ | `1FxPRYdm5_PhLyQkMgyEpypOkF8vjdvsqeO0AMT-QibM` |
| `DEFAULT_REMINDER_TIME` | Tùy | Mặc định `10:00` |
| `TEACHER_REPORT_TIME` | Tùy | Mặc định `21:00` |
| `SUPER_ADMIN_EMAILS` | Tùy | Email Super Admin bootstrap |
| `SUPABASE_JWKS_URL` | Tùy | Nếu website ngoài verify JWT |

3. **Set webhook**:
   ```bash
   curl -sS -H "Authorization: Bearer $CRON_SECRET" \
     "https://<domain>/api/webhook?diag=1&setwebhook=1"
   ```
4. **Seed** (vocab + 3 lớp × 10 học viên mock + lịch sử 7 ngày + outbox Sheets):
   ```bash
   curl -sS -X POST -H "Authorization: Bearer $CRON_SECRET" -H "Content-Type: application/json" \
     -d '{"action":"seed_all"}' "https://<domain>/api/cron"
   ```
   Hoặc `/api/admin` → đăng nhập → **🧪 Tạo mock data**.
5. **Cron GitHub Actions**: thêm secret `CRON_SECRET`; (tùy chọn) variable `LITTLE_MARY_CRON_URL`. Chạy thử:
   ```bash
   curl -sS -H "Authorization: Bearer $CRON_SECRET" "https://<domain>/api/cron"
   ```
6. **Super Admin**: mở `https://<domain>/api/admin`, đăng nhập bằng user Supabase Auth; cấp quyền qua `SUPER_ADMIN_EMAILS` hoặc bảng `lm2_admins`/nút thêm admin.

Chi tiết & xử lý lỗi: `docs/LM2-RUNBOOK.md`.

## Người dùng bot (DM)

### Học viên
- `/start` — onboarding học sinh (quyền riêng tư → tên (bỏ qua được) → lớp → CEFR A1–C1 → 1 trong 5 nút thắt → giờ nhắc, mặc định 10:00 → xác nhận). Sau khi xác nhận, đăng ký vào lớp ở trạng thái **chờ duyệt** trên Super Admin (chưa nhận task cho đến khi được duyệt). Đã đăng ký thì mở dashboard học sinh, không tạo duplicate. **Giáo viên cũng dùng được `/start` như học sinh** để test luồng.
- `/menu`, `/today`, `/progress`, `/streak`, `/vocab`, `/settings`, `/help`; `/note_prev <nội dung>` lưu ghi chú muộn cho hôm qua (không đổi điểm/Streak).
- **Lớp demo `Class Demo`:** dùng để test full pipeline (đăng ký → duyệt trên web → nhận task → tick → 7 ngày). Bật/tắt demo bằng `demo_mode` trong `content/settings.json` hoặc nút **Demo mode** trên Super Admin. Học viên trong lớp demo có thêm lệnh `/nextday` để chuyển sang ngày thử nghiệm kế tiếp (không cần chờ 7 ngày thật); hết Day 7 sẽ gửi tổng kết + chọn nút thắt kế tiếp. Cron nhắc/báo cáo tự động bỏ qua lớp demo; Dashboard không tính lớp demo; tab `Class Demo` được **sync Google Sheets ngay sau mỗi thao tác** khi demo_mode bật. Tắt demo_mode → lớp demo hoạt động như lớp bình thường, `/nextday` bị khóa.
- Mỗi ngày nhận tin mở đầu Day hiện tại + đúng 3 task của nút thắt; mở chi tiết; **tick nhiều task** bằng inline keyboard rồi bấm Xác nhận; dùng nút 🌙 Hôm nay mình nghỉ.
- Tick ≥1 task chính trong ngày → +5 điểm **một lần/ngày** (ledger idempotent) và Streak +1. Tick 2/3 việc không cộng thêm. Có thể chỉnh lựa chọn trong ngày trước khi chốt mà không cộng điểm/Streak lần hai.
- Bỏ lỡ không học bù; `REST_DAY` và `UNCONFIRMED` không tăng Streak và được báo cáo khác nhau.
- Ghi chú tùy chọn (tin nhắn chữ thường hoặc nút 📝), lưu nguyên văn; từ vựng tùy chọn (gợi ý 3/5/10 theo CEFR, tự nhập, sổ từ, quiz tĩnh) — không tạo điểm/Streak.
- Day 7: tổng kết deterministic + chọn nút thắt kế tiếp (hoặc giữ nút cũ); Streak giữ nguyên qua chu kỳ.
- Mốc danh hiệu: 3/7/14/30/60/100 ngày (cấu hình trong `content/settings.json`).
- Không cần gửi voice/ảnh/file để tick; bot chỉ xử lý chữ.

### Giáo viên
- `ADMIN_IDS` là giáo viên bootstrap; giáo viên khác do Super Admin cấp trên website. Mỗi giáo viên chỉ thấy lớp được phân công.
- **Giáo viên cũng dùng được tính năng học viên** (test thử): `/start` là luồng học sinh; dashboard học sinh có nút **👩‍🏫 Chế độ giáo viên**, dashboard giáo viên có nút **🎓 Chế độ học sinh**. Lệnh/nút giáo viên (`/report`, `/classes`, `/students`, `/move_student`, `/createclass`, `/teacher`) mới check quyền giáo viên.
- `/menu` mở dashboard học sinh nếu đã onboarding học sinh, ngược lại mở dashboard giáo viên; `/teacher` mở dashboard giáo viên.
- `/teacher` → dashboard giáo viên: `📚 Lớp của tôi`, `📊 Báo cáo hôm nay`, `📅 Báo cáo theo ngày`, `👥 Danh sách học viên`, `🔄 Chuyển học viên`, `🏆 Streak & Thành tích`, `➕ Tạo lớp`, `⚙️ Cài đặt báo cáo`.
- `/createclass` — nhập tên → validate tên Google Sheet → xác nhận → tạo lớp + tự gán giáo viên + enqueue tab Sheets (lỗi Sheets không xóa lớp, cron retry).
- `/move_student` — 4 bước chọn lớp hiện tại → học viên → lớp đích → xác nhận; RPC transaction, giữ 1 lớp active/học viên, ghi `lm2_class_transfers` + Register Log.
- Báo cáo DM tự động 21:00 GMT+7 (cấu hình `TEACHER_REPORT_TIME`), gồm: active, hoàn thành, nghỉ có xác nhận, chưa phản hồi, tỷ lệ, danh sách 0–3 việc, streak/danh hiệu, comment nguyên văn, trạng thái sync Sheets. Không ghi chú Telegram ID/ghi chú cá nhân ra ngoài phạm vi lớp.
- `/classes`, `/report`, `/students`, `/help`.

## Google Sheets

- Tab `Class 2026-1`, `Class 2026-2`, `Class 2026-3` (đang trống → ghi header + format một lần), `Register Log`, `Dashboard`; lớp mới có tab riêng.
- Mỗi dòng tab lớp = 1 học viên × 1 ngày lịch (21 cột: Ngày, Học viên, Telegram ID, Username, Trình độ, Chu kỳ, Day, Nút thắt, Nhiệm vụ 1–3, Số task, Trạng thái ngày, Thời gian xác nhận, Điểm ngày, Streak hiện tại/cao nhất, Từ vựng, Comment, Cập nhật lúc, Record Key).
- Sync idempotent theo `Record Key`; outbox retry exponential backoff; Supabase là source of truth.
- Design light/pastel: header xanh nhạt + chữ xanh đậm, banding trắng/xanh rất nhạt, conditional format trạng thái (xanh lá/vàng/xám), freeze header, filter, wrap cột nhiệm vụ/comment, width hợp lý. **Chỉ áp dụng khi tạo tab/header lần đầu**; không ghi đè format người dùng tự chỉnh.

## Super Admin (website)

- `/api/admin` — UI nhỏ + JSON API, xác thực Supabase Auth server-side; quản lý giáo viên, phân công lớp, xem roster/lịch sử chuyển lớp, trạng thái sync Sheets (retry), audit log, seed mock, quản lý email Super Admin.
- Contract chi tiết: `docs/LM2-ADMIN-API.md`.

## Kiểm thử

```bash
python3 -m unittest discover -s tests -v
```
Kết quả hiện tại: 88 unit tests OK; integration test đã chạy trên Postgres 16 + PostgREST 12.2.3 tạm (mock Telegram, Google tắt) đều pass. Các test cần production credentials được liệt kê trong `docs/LM2-TEST-REPORT.md`.

## Nâng cấp từ phiên bản cũ

- Không migrate dữ liệu nhóm cũ; học viên cũ bấm `/start` để onboarding DM mới.
- Bảng cũ, 19 bảng `mary_*`, tab Sheets hiện có và file legacy không bị xóa.
- Bot cũ (`/demo`, Little Mary+, cài đặt campaign, chấm điểm bài group) không còn trong entry flow.
- Rollback và hướng dẫn chi tiết: `docs/LM2-RUNBOOK.md`.
- Hai file `docs/USER-GUIDE.{en,ru}.docx` là hướng dẫn của phiên bản cũ (legacy); hướng dẫn v2: `docs/LM2-USER-GUIDE.vi.md`.
