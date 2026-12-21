# Little Mary (`@little_maryvu_bot`)

Bot Telegram cho thử thách 7 ngày của **Tự Học Lab** — đồng hành cùng học viên chọn trọng tâm, lập kế hoạch, ghi nhận thực hành và tổng kết. Chạy trên **Vercel Serverless (Python)** + **Supabase REST**.

📖 **Hướng dẫn người dùng (cho người không rành công nghệ):** [English](docs/USER-GUIDE.en.docx) · [Русский](docs/USER-GUIDE.ru.docx)

- Bot **không tự đăng hay trả lời trong nhóm**: học viên tự đăng báo cáo trên nhóm, bot chỉ chấm điểm từ bài đã đăng.
- Mặc định chạy **rule + template deterministic** (85–90% việc). AI (*Little Mary+*, DeepSeek) là lớp tùy chọn, có thể tắt; lỗi/timeout luôn fallback về rule.
- Mặc định **`APP_MODE=sandbox`** — chỉ chuyển `LIVE` sau khi Mary duyệt demo, thông báo quyền riêng tư và mẫu báo cáo/danh hiệu.

## Cấu trúc project

```
api/
  webhook.py     Webhook Telegram (POST /api/webhook) + cron fallback (?cron=1)
  cron.py        Endpoint cron (GET/POST /api/cron), xác thực Bearer CRON_SECRET
mary/
  core.py        Env, timezone Asia/Ho_Chi_Minh, HTTP session, log
  db.py          Supabase REST (select/insert/upsert/patch/delete, lock, job key, dedup update)
  tg.py          Telegram Bot API (send/edit/answer/delete/getChat)
  i18n.py        t(lang, key, ...) với fallback vi
  playbook.py    5 nút thắt, gợi ý theo ngày 1–7, bước tiếp theo
  scoring.py     Phân loại rule VI/EN/RU, điểm, chuỗi, hạng đồng hạng
  ai.py          Little Mary+ (DeepSeek): classify, summarize, next steps, chat
  engine.py      Campaign/member, chấm điểm, đóng ngày, danh hiệu, báo cáo, BXH
  daily.py       Tick cron: nhắc theo giờ, nudge 23:45, chốt 23:59
  bot.py         Onboarding, dashboard, settings, callbacks, role commands
  report.py      Template báo cáo riêng, bản nháp danh hiệu, tổng kết Day 1–7
  demo.py        Mô phỏng 7 ngày (6 kiểm tra bắt buộc)
locales/
  vi.json en.json ru.json   Chuỗi giao diện (fallback về vi)
sql/
  schema.sql           Bảng cũ (students, groups, enrollments, messages, ...)
  little_mary.sql      19 bảng mary_* cho thử thách 7 ngày (idempotent)
.github/workflows/
  little-mary-cron.yml Gọi /api/cron mỗi 10 phút (thay Vercel Cron)
vercel.json            Cấu hình function (không dùng Vercel Cron)
ASSUMPTIONS.md         Giả định nghiệp vụ cần Mary duyệt
```

## Biến môi trường (Vercel → Production)

| Biến | Bắt buộc | Ghi chú |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | ✅ | Token bot từ @BotFather |
| `SUPABASE_URL` | ✅ | `https://xxxx.supabase.co` |
| `SUPABASE_SECRET_KEY` | ✅ | Service role key (hoặc `SUPABASE_SERVICE_ROLE_KEY`) |
| `ADMIN_IDS` | ✅ | Danh sách user_id Admin gốc, cách nhau bởi dấu phẩy |
| `CRON_SECRET` | ✅ | Chuỗi random dài; GitHub Action gửi `Authorization: Bearer <CRON_SECRET>` |
| `TELEGRAM_WEBHOOK_SECRET` | Khuyến nghị | Phải khớp `secret_token` khi `setWebhook` |
| `APP_MODE` | Tùy chọn | `sandbox` (mặc định) hoặc `live` cho campaign tạo mới |
| `LLM_API_KEY` | Tùy chọn | Key DeepSeek mặc định cho hệ thống |
| `LLM_BASE_URL` | Tùy chọn | Mặc định `https://api.deepseek.com/v1` |
| `LLM_MODEL` | Tùy chọn | Mặc định `deepseek-chat`; đặt đúng tên model nếu gateway dùng tên khác |

## Cài đặt từ đầu

1. Chạy `sql/schema.sql` (nếu chưa có) rồi **`sql/little_mary.sql`** trong Supabase SQL Editor.
2. Thêm env trên Vercel → Redeploy Production.
3. Set webhook (kèm secret nếu có):
   ```
   https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://<domain>/api/webhook&secret_token=<TELEGRAM_WEBHOOK_SECRET>
   ```
4. GitHub Action cron:
   - Repo → **Settings → Secrets and variables → Actions → Secrets** → thêm `CRON_SECRET` (cùng giá trị với Vercel).
   - (Tùy chọn) **Variables** → thêm `LITTLE_MARY_CRON_URL` nếu domain khác `https://chat-bot-telegram-tu-hoc-lab.vercel.app/api/cron`.
   - GitHub chỉ chạy `schedule` cho repo **public** hoặc ở repo private/ gói Free giới hạn 2.000 phút/tháng (workflow này tốn rất ít phút). Nếu schedule toàn báo skipped: bật **Actions** tab → **Enable** hoặc chạy `workflow_dispatch` để test tay.
   - Cron GitHub có thể trễ 5–15 phút; nếu trễ qua 23:59, tick kế tiếp vẫn chốt bù ngày hôm trước.
5. Test sandbox: thêm bot vào nhóm test → gửi 1 tin → DM bot `/start` → chọn nhóm → **🧪 Mô phỏng 7 ngày**.
6. Chuyển LIVE: `/settings` → **🚀 Chuyển sang LIVE** → xác nhận 2 bước.

## Ngôn ngữ

Hỗ trợ **vi / en / ru** (tiếng Việt mặc định, fallback vi). Đổi ngay trong onboarding hoặc `/settings` (giáo viên) và bảng điều khiển học viên. Chuỗi UI nằm trong `locales/{vi,en,ru}.json`.

## Các lệnh `/` (DM)

| Lệnh | Người dùng | Chức năng |
|---|---|---|
| `/start` | Tất cả | Giáo viên: mở dashboard (hoặc chọn nhóm). Học viên: onboarding nếu chưa xong, sau đó mở bảng điều khiển. `/start join_<chat_id>` để tham gia nhóm. |
| `/menu` | Tất cả | Mở lại dashboard/bảng điều khiển |
| `/settings` | Giáo viên | Cài đặt chiến dịch: ngôn ngữ, SANDBOX/LIVE, link nhóm, ngày bắt đầu, Little Mary+ |
| `/capquyen <user_id>` hoặc reply | Admin gốc | Cấp quyền Manager |
| `/xoaquyen <user_id>` hoặc reply | Admin gốc | Xóa quyền Manager |
| `/dsquyen` | Admin/Manager | Danh sách quyền (Admin gốc + role trong DB) |
| `/demo` | Giáo viên (khi Sandbox) | Mô phỏng 7 ngày và 6 kiểm tra bắt buộc |
| `/help` | Tất cả | Mở dashboard/bảng điều khiển |

## Nút & callback (Inline Keyboard)

**Giáo viên — Dashboard:**
- 🆕 **Tổng hợp tin mới** — pending state, chống double-click; tóm tắt bằng Little Mary+ hoặc rule
- 🏅 **Bản nháp danh hiệu hôm nay** — 📋 Gửi lại để copy · 🔍 Xem raw check · ✅ Đã duyệt (không tự đăng)
- 📊 **BXH & Chuỗi (7 ngày)** — xếp hạng đồng hạng 1, 2, 2, 4
- 🆘 **Khiếu báo cáo sót** — hàng chờ khiếu nại + ✅ Đã kiểm tra
- 🧪 **Mô phỏng 7 ngày (Demo)** — chỉ ở Sandbox
- ⚙️ **Cài đặt** · 📂 **Đổi chiến dịch/lớp** (`cd:<chat_id>`) · 📖 **Hướng dẫn nhanh** · 🔄 **Làm mới**
- Dashboard tự hiển thị **➡️ Bước tiếp theo** còn thiếu (đặt link nhóm, chọn ngày bắt đầu, chạy mô phỏng, chuyển LIVE).

**Giáo viên — Cài đặt:**
- 🇻🇳/🇬🇧/🇷🇺 đổi ngôn ngữ · 🧪/🚀 chuyển SANDBOX/LIVE (có xác nhận) · 🔗 đặt link nhóm · 📅 đặt ngày bắt đầu = hôm nay · 🤖 Little Mary+ · 📖 Hướng dẫn nhanh · ⬅️ quay lại

**Little Mary+ (AI):**
- ✅ Bật / ⏸️ Tắt · 🔑 Nhập API key DeepSeek (lưu server-side, tin nhắn chứa key bị xóa ngay) · 🗑️ Xóa API key
- Khi có key: tự bật, dùng cho phân loại mơ hồ, tóm tắt tin mới, gợi ý bước tiếp theo trong báo cáo riêng, trò chuyện ngắn trong DM. Không có key hoặc lỗi → fallback rule/template.

**Học viên — Onboarding:**
1. Thông báo quyền riêng tư → chọn ngôn ngữ → **✅ Đồng ý & tiếp tục**
2. Tên gọi: nhập hoặc **⏭️ Bỏ qua** (dùng tên hiển thị Telegram)
3. Chọn 1 trong 5 nút thắt: Chưa dám nói · Chưa quen dùng · Chưa có chỗ dùng · Chưa giữ được nhịp · Chưa biết điều chỉnh
4. Chọn giờ nhắc (0–23, GMT+7) hoặc ✏️ giờ khác

**Học viên — Bảng điều khiển:**
- 📝 Đổi giờ nhắc · 🎯 Đổi nút thắt · 🌐 Ngôn ngữ · 📊 Điểm & chuỗi · 🆘 Báo cáo của mình bị sót · 🤖 Little Mary+ · 📖 Hướng dẫn nhanh

**Học viên — Hằng ngày (DM):**
- Tin nhắc theo giờ: **✅ Mình sẽ làm theo Playbook** · **✏️ Mình muốn điều chỉnh**
- Tin nhắc 23:45 (chỉ 1 nút): **Gửi báo cáo thực hành trên nhóm** (mở link nhóm)

## Quy tắc điểm & danh hiệu

| Loại | Điểm | Ghi chú |
|---|---|---|
| Báo cáo đúng hạn | +5 | Tối đa 1 lần/ngày thực hành; mô tả cụ thể đã làm gì |
| Báo cáo trễ | +4 | Thay cho +5; ghi đúng ngày luyện nếu bài ghi rõ ngày; giữ chuỗi; không mở lại ngày đã chốt |
| Phát hiện hữu ích | +3 | Có phát hiện cụ thể, áp dụng được lần sau |
| Bình luận có suy ngẫm | +2 | Có suy nghĩ cụ thể (vì sao khó/điều thay đổi) |
| Giúp người khác | +2 | Gợi ý/ví dụ/động viên cụ thể cho bạn khác |

- Có thể cộng nhiều loại trên cùng tin nhắn (vd. báo cáo + phát hiện = +8).
- Không tính emoji, cảm ơn suông, nội dung lặp; không cộng thêm điểm thực hành cho lượt báo cáo thứ hai trong ngày.
- Tối đa thực hành đúng hạn 35 điểm; điểm đóng góp đưa tổng lên trên 35. Hạng theo tổng điểm, bằng điểm = cùng hạng.
- **Khuôn khổ thời gian (GMT+7)**: nhắc theo giờ học viên chọn → **23:45** nhắc người chưa báo cáo (đúng 1 nút mở nhóm) → **23:59** chốt ngày, gửi báo cáo riêng + bản nháp danh hiệu cho Mary → **23:59 Ngày 7** khóa sổ, gửi bản tổng kết Day 1–7, không nhận thêm điểm.
- **Danh hiệu đóng góp**: Người nhiệt tình · Người suy ngẫm sâu sắc · Người tìm ra điều mới · Người chăm chỉ · Người vượt qua chính mình · Người bước ra khỏi vùng an toàn.
- **Danh hiệu chuỗi**: 3 ngày — Người khởi đầu bền bỉ · 4 — Người giữ nhịp · 5 — Người vun đắp thói quen · 6 — Người bền bỉ tới chặng cuối · 7 — Người về đích trọn vẹn.
- Báo cáo cá nhân gửi riêng mỗi ngày, kể cả Ngày 7; nếu chưa báo thực hành mở đầu đúng câu: *"[Tên] ơi! Bạn chưa có báo cáo thực hành hôm nay"*.

## Bảng xếp hạng & bảo mật dữ liệu

- BXH/danh hiệu dùng **tên hiển thị Telegram**, không dùng `@username` hay tên riêng.
- Bot không đăng gì vào nhóm; bản nháp danh hiệu/tổng kết gửi riêng Admin để Mary tự copy và đăng.
- Webhook chống retry trùng (`update_id`), callback chống double-click (khóa tạm + pending state), cron chống chạy trùng (`job_key` + `run_key`).
- API key người dùng lưu server-side trong `mary_user_ai` (chỉ service role truy cập), tin nhắn chứa key bị xóa ngay sau khi lưu.

## Giả định & việc cần Mary duyệt

Xem [`ASSUMPTIONS.md`](ASSUMPTIONS.md).
