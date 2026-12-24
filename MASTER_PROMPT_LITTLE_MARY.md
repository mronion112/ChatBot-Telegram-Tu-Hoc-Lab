# MASTER PROMPT — TÁI CẤU TRÚC LITTLE MARY (@little_maryvu_bot)

> **Mục tiêu:** Chuyển Little Mary từ bot thử thách 7 ngày phiên bản cũ thành chatbot đồng hành học tiếng Anh hằng ngày theo bộ 105 nhiệm vụ, quản lý học viên theo lớp, theo dõi tiến độ/điểm/Streak và báo cáo cho giáo viên. Tái sử dụng tối đa hạ tầng hiện có; không phá hủy code hoặc dữ liệu Legacy.
>
> **Ràng buộc tuyệt đối:** Phiên bản mới chạy **100% rule-based/deterministic**. Không sử dụng DeepSeek, OpenAI, Gemini, bất kỳ LLM/AI model nào, không gọi API sinh nội dung, không có AI fallback. Tận dụng Telegram Bot API, Inline Keyboard, Reply Keyboard, callback, ForceReply, message editing và GitHub Actions cron.

---

## 0. Vai trò của bạn và cách làm việc

Bạn là Senior Software Architect + Senior Python Backend Engineer, chịu trách nhiệm khảo sát, thiết kế, triển khai, kiểm thử và bàn giao hệ thống trong repository hiện có.

Đây không phải yêu cầu viết một bản tư vấn. Hãy làm việc trực tiếp trên source code nếu môi trường cho phép. Không tuyên bố đã sửa/test/deploy nếu chưa thực sự thực hiện.

Trước khi sửa code:

1. Đọc toàn bộ repository, `README`, `ASSUMPTIONS.md`, `vercel.json`, GitHub Actions workflow, toàn bộ `api/`, `mary/`, `locales/`, `sql/` và các test hiện có.
2. Chạy `git status`, xác định thay đổi chưa commit của người dùng và tuyệt đối không ghi đè chúng.
3. Đọc schema thực tế trên repository và các migration SQL. Không suy luận rằng database chỉ có các bảng được liệt kê trong prompt.
4. Đọc file DOCX đính kèm **`Tu-Hoc-Lab-105-Nhiem-Vu-7-Ngay(1).docx`**. Đây là nguồn nội dung chuẩn cho 105 nhiệm vụ. Nếu file chưa được đính kèm vào môi trường làm việc của bạn, dừng việc nhập nội dung nhiệm vụ và yêu cầu người dùng đính kèm; không tự chế hoặc lấy nội dung từ trí nhớ.
5. Viết một audit ngắn: kiến trúc hiện tại, phần tái sử dụng, phần Legacy cần ẩn, thay đổi database cần thiết, rủi ro và kế hoạch triển khai. Sau đó tiếp tục triển khai theo các phase bên dưới; không dừng lại chỉ ở bản audit.

**Không được** viết lại toàn bộ project từ đầu, đổi framework hoặc thay kiến trúc chỉ vì sở thích. Tái sử dụng những nền tảng đang chạy tốt và chỉ refactor những gì cần thiết.

---

## 1. Bối cảnh hệ thống hiện tại

Bot: **Little Mary — `@little_maryvu_bot`**  
Sản phẩm: **Tự Học Lab**  
Runtime: **Vercel Serverless, Python**  
Database: **Supabase qua REST/PostgREST**  
Scheduler: **GitHub Actions gọi `/api/cron` mỗi 10 phút**, xác thực bằng `Authorization: Bearer <CRON_SECRET>`. Không chuyển sang Vercel Cron nếu không có lý do kỹ thuật bắt buộc.

### 1.1 Cấu trúc project được mô tả hiện tại

```text
api/
  webhook.py        # POST /api/webhook; có thể có cron fallback
  cron.py           # GET/POST /api/cron; Bearer CRON_SECRET
mary/
  core.py           # env, timezone Asia/Ho_Chi_Minh, HTTP session, logging
  db.py             # Supabase REST helpers, lock, job key, dedup
  tg.py             # Telegram Bot API wrappers
  i18n.py           # t(lang, key, ...) và fallback
  playbook.py       # nội dung 5 nút thắt/7 ngày của phiên bản cũ
  scoring.py        # scoring cũ
  ai.py             # Little Mary+ / DeepSeek của phiên bản cũ
  engine.py         # campaign/member, scoring, close-day, badges, reports
  daily.py          # cron/reminders/close-day cũ
  bot.py            # onboarding, dashboard, callbacks, role commands
  report.py         # báo cáo phiên bản cũ
  demo.py           # mô phỏng 7 ngày cũ
locales/
  vi.json en.json ru.json
sql/
  schema.sql
  little_mary.sql   # các bảng mary_* cũ
.github/workflows/
  little-mary-cron.yml
vercel.json
ASSUMPTIONS.md
```

Đây là cấu trúc được người dùng mô tả; hãy xác minh với repository thực tế trước khi sửa.

### 1.2 Environment Variables hiện có

```text
TELEGRAM_BOT_TOKEN
CRON_SECRET
ADMIN_IDS
SUPABASE_JWKS_URL
SUPABASE_SECRET_KEY
SUPABASE_PUBLISHABLE_KEY
SUPABASE_URL
```

Ghi chú:

- Người dùng cho biết `SUPABASE_URL` hiện có trong hệ thống nhưng bảng env đã gửi trước đó không hiện trạng thái/value rõ ràng. Hãy kiểm tra cấu hình bằng cách chỉ kiểm tra biến có tồn tại, tuyệt đối không log value.
- `ADMIN_IDS` là danh sách Telegram numeric user ID được phân tách bằng dấu phẩy. Giữ cách cấu hình hiện tại và xác định chính xác nó đang được dùng cho vai trò/quyền gì trước khi thay đổi.
- `SUPABASE_SECRET_KEY` là secret server-side; không bao giờ đưa vào HTML/client/browser/log.
- `SUPABASE_PUBLISHABLE_KEY` không thay thế service-role/secret key trong các thao tác server-side.
- `SUPABASE_JWKS_URL` chỉ dùng cho xác thực JWT của website/admin nếu thực sự cần.
- Các biến AI cũ như `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` **không cần cho phiên bản mới và không được đọc hoặc gọi**. Nếu đã tồn tại thì để nguyên trong môi trường cho tới khi xác minh không còn code Legacy nào phụ thuộc; không yêu cầu người dùng gửi giá trị.

### 1.3 Schema cũ đã được người dùng cung cấp

```sql
students(user_id BIGINT PRIMARY KEY, username TEXT, full_name TEXT, student_code TEXT, note TEXT)
groups(chat_id BIGINT PRIMARY KEY, title TEXT)
enrollments(chat_id BIGINT REFERENCES groups(chat_id), user_id BIGINT REFERENCES students(user_id), PRIMARY KEY(chat_id, user_id))
messages(id SERIAL PRIMARY KEY, chat_id BIGINT, user_id BIGINT REFERENCES students(user_id), text TEXT, created_at TIMESTAMP DEFAULT NOW())
teacher_sessions(teacher_id BIGINT PRIMARY KEY, current_chat_id BIGINT REFERENCES groups(chat_id), last_viewed_at TIMESTAMP, updated_at TIMESTAMP DEFAULT NOW())
view_history(id SERIAL PRIMARY KEY, teacher_id BIGINT, chat_id BIGINT REFERENCES groups(chat_id), from_time TIMESTAMP, to_time TIMESTAMP, summary_text TEXT, created_at TIMESTAMP DEFAULT NOW())
user_roles(user_id BIGINT PRIMARY KEY, role TEXT CHECK(role IN ('admin','manager')), granted_by BIGINT, created_at TIMESTAMP DEFAULT NOW())
```

Ngoài ra project có `sql/little_mary.sql` chứa 19 bảng `mary_*` cho thử thách 7 ngày phiên bản cũ. Hãy kiểm tra chính xác schema trước khi viết migration.

**Cực kỳ quan trọng:**

- `groups`/`enrollments` cũ đại diện cho Telegram Group thật; không được tái sử dụng nhầm `groups.chat_id` làm ID lớp học mới.
- Telegram Group hiện vẫn có thể tồn tại, nhưng phiên bản mới **không dùng group để giao nhiệm vụ, nhận bài, chấm điểm hoặc báo cáo**. Tập trung vào DM (private chat) giữa bot và học viên/giáo viên.
- Không xóa, truncate, rename hoặc phá cấu trúc các bảng cũ. Không xóa 19 bảng `mary_*`.
- Có thể giữ nguyên các bảng cũ ở trạng thái Legacy/không được truy cập bởi workflow mới.

### 1.4 Google Sheets hiện tại

Spreadsheet: **Tự Học Lab**  
Spreadsheet ID:

```text
1FxPRYdm5_PhLyQkMgyEpypOkF8vjdvsqeO0AMT-QibM
```

Các worksheet đã tồn tại:

- `Class 2026-1`
- `Class 2026-2`
- `Class 2026-3`

Cần bổ sung:

- `Register Log`
- `Dashboard`

Khi tạo lớp mới từ Telegram, hệ thống tạo worksheet tương ứng trong chính spreadsheet này.

Google Sheets là **bản báo cáo/visualization**, không phải nguồn dữ liệu chuẩn. Supabase mới là source of truth. Nếu Google Sheets lỗi, không được làm mất thao tác của học viên hoặc rollback dữ liệu đã lưu thành công trong Supabase.

---

## 2. Sản phẩm mới và ranh giới Legacy

### 2.1 Định vị sản phẩm mới

Little Mary là chatbot cá nhân đồng hành với học viên học tiếng Anh hằng ngày. Bot giúp học viên:

- Chọn lớp, trình độ và một trong 5 nút thắt.
- Nhận đúng 3 nhiệm vụ trong ngày theo bộ 105 nhiệm vụ.
- Tick một hoặc nhiều nhiệm vụ đã làm bằng Inline Keyboard.
- Ghi chú/comment cá nhân nếu muốn.
- Theo dõi tiến độ, điểm, Streak và danh hiệu.
- Học thêm từ vựng theo cách tùy chọn, bằng dữ liệu tĩnh/rule-based.

Bot giúp giáo viên:

- Tạo lớp, xem lớp được phân công, xem danh sách học viên.
- Chuyển học viên giữa các lớp bằng thao tác chọn trên Telegram.
- Xem báo cáo ngày, trạng thái hoàn thành, điểm, Streak, ghi chú và thành tích.
- Nhận báo cáo DM tự động và chủ động mở báo cáo qua menu/lệnh.

### 2.2 Legacy

Các tính năng của bot thử thách 7 ngày cũ được **ẩn khỏi trải nghiệm hiện tại**, nhưng hệ thống nền còn dùng được thì tái sử dụng tối đa.

Ẩn/tắt trong UI và runtime của workflow mới:

- Dashboard campaign cũ.
- `/demo` và mô phỏng 7 ngày cũ.
- Cài đặt campaign SANDBOX/LIVE kiểu cũ.
- Playbook/callback cũ nếu xung đột với flow mới.
- Báo cáo, BXH, danh hiệu cũ dựa trên tin nhắn trong Telegram Group.
- Little Mary+ / DeepSeek / AI classify / summarize / chat.
- Cơ chế đóng campaign Day 7 và các nhắc 23:45/23:59 cũ nếu không phù hợp với lịch mới.

Giữ lại và tái sử dụng nếu code hiện tại tốt:

- Telegram webhook và Telegram API client.
- Supabase REST client, helper, HTTP session, retry, logging.
- Timezone `Asia/Ho_Chi_Minh`.
- Webhook update deduplication, callback anti-double-click, cron lock/job key.
- GitHub Actions workflow và Bearer CRON_SECRET.
- i18n framework, validation, message templates và các helper độc lập.
- Cấu trúc Vercel Serverless Python.

Không xóa module Legacy. Có thể để module cũ không được import trong entry flow mới, hoặc đặt feature flag mặc định off. Đảm bảo không có cron cũ tiếp tục gửi tin ngoài ý muốn.

---

## 3. Ràng buộc tuyệt đối: không có AI/LLM

Đây là quyết định đã chốt của chủ sản phẩm.

1. Không tích hợp DeepSeek hoặc bất kỳ LLM/AI model nào.
2. Không gọi endpoint như `/chat/completions`, không dùng SDK AI, không gọi API sinh nội dung, không dùng AI để phân loại, chấm điểm, tóm tắt hoặc trả lời giáo viên.
3. Không có AI fallback. Hệ thống chạy bằng rule, dữ liệu tĩnh, câu trả lời mẫu, template và phép tính SQL/Python thông thường.
4. Không yêu cầu `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` cho phiên bản mới.
5. Không hiển thị Little Mary+ hoặc menu AI trong bot mới.
6. Khi giáo viên hỏi tình hình lớp, dùng command/menu/filter và truy vấn dữ liệu có cấu trúc. **Không giả lập hiểu ngôn ngữ tự nhiên** nếu không có LLM.
7. Gợi ý từ vựng chỉ lấy từ word bank tĩnh được lưu trong repository/database và lọc theo CEFR/chủ đề; nếu không có từ phù hợp, cho học viên tự nhập. Không sinh từ/câu ví dụ động bằng model.
8. Báo cáo chỉ tổng hợp số liệu đã lưu; comment hiển thị nguyên văn, không tự phân tích sentiment hoặc gán nhãn bằng AI.

### 3.1 Xử lý các nhiệm vụ trong DOCX có nhắc tới AI

DOCX gốc có một số nhiệm vụ đề cập việc dùng AI/prompt. Bot không được gọi AI và trải nghiệm mới không được phụ thuộc vào AI.

Hãy làm như sau:

- Giữ đủ **105 task ID**, đủ cấu trúc 7 ngày × 5 nút thắt × 3 lựa chọn.
- Với mỗi task, lưu `source_title` và `source_description` nguyên văn từ DOCX để bảo toàn nguồn.
- Tạo `bot_title` và `bot_description` dùng trong Telegram. Với task có phụ thuộc AI, tạo **biến thể không-AI** giữ đúng mục tiêu học tập: tự luyện theo câu hỏi tĩnh, dùng từ điển/tài liệu sẵn có, tự ghi âm/viết, nhờ bạn học/giáo viên/người tin cậy phản hồi, hoặc dùng checklist quan sát có sẵn.
- Không được thay mục tiêu task, tăng khối lượng, biến task thành bài kiểm tra trình độ hoặc yêu cầu nộp minh chứng.
- Lưu `adaptation_note` cho từng task đã thay wording. Trong tài liệu bàn giao phải liệt kê các task có biến thể không-AI để Mary duyệt.
- Không hiển thị nội dung yêu cầu dùng AI trong bot mới. Không tự thêm task thứ 4.
- Nếu không thể tạo biến thể không-AI mà vẫn giữ mục tiêu, giữ nguyên `source_description`, đánh dấu `needs_content_review=true` và không tự ý phát minh một nhiệm vụ thay thế.

---

## 4. Nội dung học tập chuẩn: DOCX 105 nhiệm vụ

File nguồn bắt buộc: **`Tu-Hoc-Lab-105-Nhiem-Vu-7-Ngay(1).docx`**.

Không được dựa vào prompt này để viết lại từ trí nhớ. Hãy trích xuất toàn bộ nội dung trực tiếp từ DOCX, kiểm đếm và chuyển thành dữ liệu có version trong repository, ví dụ:

```text
content/
  curriculum_v1.json
  vocabulary_seed.vi.json
  README-CONTENT.md
```

### 4.1 Năm nút thắt

1. `SPEAKING_CONFIDENCE` — Chưa dám nói
2. `USING_EXPRESSIONS` — Chưa quen dùng
3. `NO_USAGE_CONTEXT` — Chưa có chỗ dùng
4. `INCONSISTENT_RHYTHM` — Chưa giữ được nhịp
5. `NO_ADJUSTMENT_METHOD` — Chưa biết điều chỉnh

Tên tiếng Việt phải giữ nguyên trong giao diện.

### 4.2 Bảy ngày

| Day | Tên tiếng Anh trong DOCX | Tên/ngữ nghĩa tiếng Việt |
|---:|---|---|
| 1 | SEE YOURSELF | Nhìn lại điểm xuất phát |
| 2 | CHANGE YOUR STORY | Đổi cách nghĩ đang giữ mình lại |
| 3 | TAKE ACTION | Thử cách học mới |
| 4 | MAKE IT REAL | Đưa vào tình huống thật |
| 5 | BUILD YOUR RHYTHM | Xây dựng nhịp học |
| 6 | GET FEEDBACK & ADJUST | Nhìn lại và điều chỉnh |
| 7 | OWN YOUR LEARNING | Chọn bước tiếp theo của mình |

Lấy phần giới thiệu/định hướng của từng ngày trực tiếp từ DOCX.

### 4.3 Luật giao nhiệm vụ

- Mỗi học viên chọn **một** nút thắt tại onboarding.
- Mỗi ngày chỉ gửi câu mở đầu của ngày và **đúng 3 lựa chọn** thuộc nút thắt đó.
- Ba lựa chọn độc lập, không chia sáng/trưa/tối, không yêu cầu chọn trước.
- Nút đầu là task Playbook/biến thể tương ứng; hai nút còn lại là cách làm khác nhưng cùng mục tiêu, theo đúng nội dung DOCX.
- Học viên được tick nhiều task trong ba task.
- Bất kỳ **một task** nào được xác nhận hoàn thành cũng đủ ghi nhận ngày hoạt động.
- Không yêu cầu học viên viết báo cáo, gửi voice, gửi file hay minh chứng để tick.
- Không tick **không đồng nghĩa chắc chắn không học**. Dữ liệu phải phân biệt ngày nghỉ được chọn và ngày không có phản hồi.
- Nếu bỏ lỡ: không bắt làm bù, không chuyển task cũ sang ngày sau, không cộng bù điểm.
- Day 7 là hoạt động tổng kết/chọn bước tiếp theo riêng cho nút thắt tương ứng, theo nội dung DOCX.

Câu dẫn tick phải dùng đúng ý và wording của tài liệu:

> “Hôm nay bạn đã làm được việc nào? Tick những việc bạn đã làm nhé 💛”

Tên các task dùng làm nút phải ngắn, đúng nguồn hoặc biến thể đã duyệt. Phần mô tả chi tiết hiển thị trong DM khi người dùng mở task.

### 4.4 Cấp độ CEFR

Chỉ dùng các cấp độ có trong DOCX:

- A1
- A2
- B1
- B2
- C1

Không tự thêm C2. Học viên tự chọn trình độ trong onboarding hoặc cập nhật trong menu. Không suy đoán/nâng/hạ trình độ tự động.

Trình độ dùng để lọc word bank và chọn template giải thích tĩnh phù hợp. Nội dung 105 nhiệm vụ giữ nguyên mục tiêu, không thay đổi độ khó một cách tùy tiện.

### 4.5 Chu kỳ 7 ngày

- Chu kỳ gồm 7 **ngày lịch** liên tiếp theo `Asia/Ho_Chi_Minh`.
- Mỗi ngày tương ứng một Day trong DOCX.
- Nếu học viên nghỉ/bỏ qua một ngày, không dồn hoặc làm bù task đó; ngày lịch kế tiếp tiếp tục sang Day tiếp theo. Không kéo dài chu kỳ để bù ngày nghỉ.
- Sau Day 7, gửi tổng kết deterministic dựa trên số task đã tick, số ngày hoạt động, điểm và Streak. Không viết nhận xét suy đoán.
- Học viên chọn tiếp tục cùng nút thắt hoặc đổi sang một trong bốn nút thắt còn lại bằng Inline Keyboard.
- Chu kỳ mới bắt đầu vào ngày lịch tiếp theo; Streak tổng thể không reset khi đổi chu kỳ.
- Nếu học viên chưa chọn nút thắt tiếp theo, giữ trạng thái chờ lựa chọn; không tự quyết định thay học viên.

---

## 5. Student onboarding và dashboard

### 5.1 `/start`

Nếu là học viên chưa đăng ký, bot mở onboarding theo từng bước, chỉ dùng template và Telegram buttons:

1. Giới thiệu Little Mary và thông báo quyền riêng tư ngắn, dễ hiểu.
2. Hỏi tên hiển thị. Cho phép bỏ qua; khi bỏ qua dùng tên hiển thị Telegram. Lưu cả Telegram numeric ID, username và tên dùng trong báo cáo.
3. Chọn đúng một lớp từ danh sách lớp `active` bằng Inline Keyboard.
4. Chọn trình độ A1/A2/B1/B2/C1.
5. Chọn một trong 5 nút thắt.
6. Chọn giờ nhắc; mặc định `10:00` giờ Việt Nam. Cho phép thay đổi giờ sau này bằng menu. Nếu không cần hỏi ở onboarding, áp dụng mặc định 10:00 và cho đổi trong Settings.
7. Xác nhận thông tin và hoàn tất đăng ký.

Không yêu cầu học viên tự nhập `chat_id` hoặc ID lớp.

### 5.2 Ràng buộc lớp

- Một học viên chỉ được có **một lớp active** tại một thời điểm.
- Học viên không tự chuyển lớp.
- Chỉ giáo viên được phân công hoặc Super Admin trên website mới chuyển lớp.
- Chuyển lớp thực hiện bằng Inline Keyboard: chọn học viên → chọn lớp đích → xác nhận.
- Ghi lịch sử chuyển lớp gồm thời gian, lớp cũ, lớp mới, người thực hiện và lý do tùy chọn.
- Ràng buộc một active membership/student phải được enforce ở database (unique/partial unique constraint hoặc transaction tương đương), không chỉ kiểm tra trong Python.
- Học viên có thể `/start` nhiều lần; không tạo duplicate account/enrollment. Nếu đã đăng ký thì mở dashboard.

### 5.3 Dashboard học viên

Tối ưu cho Telegram DM, menu ngắn, không quá nhiều tầng:

- `📅 Nhiệm vụ hôm nay`
- `✅ Tick nhiệm vụ`
- `📊 Tiến độ 7 ngày`
- `🔥 Streak & Thành tích`
- `📚 Từ vựng (tùy chọn)`
- `📝 Ghi chú của tôi`
- `⏰ Giờ nhắc`
- `🎯 Đổi nút thắt` (chỉ có hiệu lực ngay ở chu kỳ tiếp theo hoặc theo rule cycle đã chọn; không sửa ngược ngày đã giao)
- `🌐 Ngôn ngữ` nếu tái sử dụng i18n
- `❓ Hướng dẫn`

Các nút phải hoạt động thật, có phản hồi khi bấm, không để callback chết.

---

## 6. Nhiệm vụ hằng ngày và tương tác Telegram

### 6.1 Tin nhắn hằng ngày

- Giờ mặc định: **10:00 Asia/Ho_Chi_Minh**. Có thể cá nhân hóa giờ nhắc theo cài đặt học viên.
- Gửi một DM gồm lời mở đầu đúng Day hiện tại và đúng 3 lựa chọn thuộc nút thắt.
- Có nút mở chi tiết từng task và nút `✅ Tick việc đã làm`.
- Có thể có nút `📚 Chọn từ vựng` riêng, nhưng không được làm mất quy tắc đúng 3 lựa chọn nhiệm vụ chính.
- Nếu không gửi được vì người dùng chưa từng mở bot/block bot, log trạng thái gửi thất bại; không retry vô hạn.

### 6.2 Tick nhiều lựa chọn bằng Inline Keyboard

Dùng inline keyboard làm checkbox giả lập:

```text
Hôm nay bạn đã làm được việc nào? Tick những việc bạn đã làm nhé 💛

[⬜ Task 1]
[⬜ Task 2]
[⬜ Task 3]
[✅ Xác nhận]
[🌙 Hôm nay mình nghỉ]
```

Sau mỗi callback, edit message/reply_markup để hiển thị trạng thái:

```text
[☑️ Task 1]
[⬜ Task 2]
[☑️ Task 3]
[✅ Xác nhận (2)]
[🌙 Hôm nay mình nghỉ]
```

Yêu cầu:

- Cho phép tick nhiều task.
- Có thể bỏ tick trước khi xác nhận.
- Chỉ khi bấm `Xác nhận` mới lưu việc hoàn thành chính thức.
- Nếu đã xác nhận rồi, cho phép mở lại trạng thái trong cùng ngày trước thời điểm chốt; không tạo điểm/Streak lần hai.
- Callback phải kiểm tra người bấm có đúng là chủ sở hữu của message/task không.
- `callback_data` không quá giới hạn Telegram; dùng short token/task ID, không serialize payload dài.
- Dùng `answerCallbackQuery` để Telegram không quay spinner lâu.
- Callback retry/double click không được nhân đôi task completion, điểm hoặc Streak.
- Không yêu cầu upload voice/photo/document để được tick.

### 6.3 Ngày nghỉ

- Có nút tự chọn `🌙 Hôm nay mình nghỉ`.
- Ngày nghỉ không có điểm +5, không tăng Streak và không được bảo toàn Streak trong MVP.
- Không yêu cầu học bù; ngày lịch tiếp theo tiếp tục Day kế tiếp của chu kỳ.
- Nếu không có task completion và không chọn nghỉ, lưu trạng thái `UNCONFIRMED`/`NO_RESPONSE`, không tự khẳng định học viên đã nghỉ.
- Dù status là `REST_DAY` hoặc `UNCONFIRMED`, cả hai đều không tăng Streak. Báo cáo phải phân biệt để giáo viên không hiểu nhầm.
- Không triển khai Streak Freeze trong MVP.

### 6.4 Comment/ghi chú

- Học viên có thể gửi comment ngắn về khó khăn, cảm nhận, từ vựng muốn hỏi hoặc điều muốn ghi nhớ.
- Comment là tùy chọn; không bắt buộc để tick task.
- Lưu nguyên văn, timestamp, Telegram user ID, ngày học, cycle/day liên quan.
- Không dùng AI để phân tích, chấm điểm, phân loại comment. Giáo viên xem nội dung gốc.
- Cho phép xem lịch sử ghi chú của chính học viên; giáo viên chỉ xem ghi chú của học viên thuộc lớp mình.
- Có giới hạn độ dài, chống spam và xử lý nội dung rỗng.

---

## 7. Điểm, Streak, danh hiệu và bảng xếp hạng

Các quy tắc sau là nghiệp vụ phiên bản mới; **không sử dụng hệ thống chấm điểm cũ dựa trên bài đăng group**.

### 7.1 Điểm

- Mỗi ngày lịch, nếu học viên xác nhận hoàn thành **ít nhất một trong ba task chính** của ngày, cộng **+5 điểm**.
- Hoàn thành task thứ hai/thứ ba cùng ngày không cộng thêm điểm ngày.
- Một ngày tối đa +5 điểm từ hoạt động 105 nhiệm vụ.
- Chỉ lựa chọn từ vựng, thêm từ vào sổ hoặc gửi comment không tự tạo điểm.
- Ghi điểm bằng ledger/idempotency key để không cộng trùng.
- Tổng điểm có thể vượt 35 khi học viên tham gia nhiều chu kỳ 7 ngày.
- Không đánh đồng điểm với trình độ tiếng Anh.

### 7.2 Streak

- Một ngày được tính active nếu có ít nhất một task chính được xác nhận trong ngày `Asia/Ho_Chi_Minh`.
- Một ngày active chỉ tăng Streak đúng một lần, dù tick nhiều task.
- Ngày nghỉ hoặc ngày không hoạt động làm đứt chuỗi; ngày quay lại bắt đầu Streak mới từ 1.
- Không có Streak Freeze trong MVP.
- Lưu `current_streak`, `longest_streak`, `last_active_date` hoặc tính toán bằng dữ liệu ngày. Đảm bảo tính đúng khi cron chạy bù.
- Streak liên tục qua các chu kỳ 7 ngày; đổi nút thắt không reset Streak.

### 7.3 Mốc vinh danh đề xuất

Dùng mốc sau làm cấu hình ban đầu, để có thể thay đổi mà không sửa code lõi:

| Mốc | Danh hiệu |
|---:|---|
| 3 ngày | Người khởi đầu |
| 7 ngày | Người giữ lửa |
| 14 ngày | Người kiên trì |
| 30 ngày | Người tạo thói quen |
| 60 ngày | Người bền bỉ |
| 100 ngày | Huyền thoại Tự Học Lab |

- Trao mỗi mốc một lần cho mỗi học viên (hoặc mỗi lần đạt mốc mới nếu business rule duyệt sau).
- Gửi lời chúc mừng bằng template tĩnh trong DM.
- Thông báo thành tích trong báo cáo giáo viên/lớp; không tự đăng Telegram Group.
- Nếu có nhiều học viên đạt cùng mốc trong ngày, danh sách hiển thị cùng nhau.

### 7.4 Bảng xếp hạng

- Chỉ hiển thị trong phạm vi lớp mà giáo viên/học viên được quyền xem.
- Tên hiển thị dùng `display_name` đã chọn hoặc tên Telegram; không dùng `@username` làm tên chính.
- Xếp theo tổng điểm; bằng điểm thì cùng hạng (competition ranking: 1, 2, 2, 4).
- Có thể hiển thị thêm current streak và longest streak.
- Không công khai Telegram ID hoặc ghi chú cá nhân.

---

## 8. Từ vựng hằng ngày — tính năng bổ trợ, không có AI

Từ vựng là luồng bổ trợ, không thay thế 105 nhiệm vụ và không được làm phức tạp luồng chính.

- Mỗi ngày có thể hỏi học viên: “Hôm nay bạn muốn học những từ vựng nào?”
- Cho chọn từ gợi ý theo trình độ CEFR A1/A2/B1/B2/C1 từ **word bank tĩnh** có trong repository/database.
- Cho lọc theo chủ đề nếu dữ liệu có topic.
- Học viên được tự nhập từ/cụm từ muốn học.
- Có thể chọn số lượng nhanh 3/5/10 từ; mặc định 5 từ.
- Lưu các trường phù hợp: word/phrase, CEFR, part of speech nếu có, nghĩa tiếng Việt, IPA nếu có, example, topic, added_by, created_at.
- Chỉ dùng nội dung đã có trong word bank; không tự sinh nghĩa, IPA, ví dụ hoặc đề xuất bằng model.
- Nếu word bank chưa có mục phù hợp, thông báo rõ và cho người học nhập từ riêng.
- Tạo các thao tác Telegram deterministic: xem danh sách, đánh dấu đã ôn, quiz chọn nghĩa/điền từ dựa trên dữ liệu có sẵn, xem lại từ đã lưu.
- Không biến việc chọn từ đơn thuần thành điểm/Streak của 105 nhiệm vụ. Chỉ tính điểm/Streak chính theo task trong mục 7.1/7.2.
- Giữ wordbank có version và nguồn dữ liệu; không tự tạo hàng nghìn từ không có nguồn kiểm chứng.

---

## 9. Vai trò và chức năng giáo viên

Trong Telegram chỉ có hai nhóm người dùng nghiệp vụ:

- **Học viên**
- **Giáo viên**

Không tạo vai trò Super Admin trong Telegram menu.

Super Admin được quản lý trên website riêng (mục 10).

### 9.1 Xác thực giáo viên

- Xác thực bằng Telegram numeric user ID, không dựa vào username vì username có thể đổi.
- Tái sử dụng `ADMIN_IDS` như danh sách bootstrap/allowlist theo cách tương thích với quyền cũ; phải audit trước khi mapping.
- Giáo viên có thể được cấp/thu hồi từ website Super Admin hoặc theo cơ chế role hiện tại nếu nó phù hợp.
- `manager` cũ chỉ được map sang `teacher` sau khi kiểm tra dữ liệu và tạo migration rõ ràng. Không tự nâng mọi tài khoản cũ thành giáo viên.
- Học viên không được tự cấp quyền giáo viên bằng command hoặc callback.

### 9.2 Giáo viên tạo lớp bằng Telegram

Có command/menu `➕ Tạo lớp` (ví dụ `/createclass`).

Flow:

1. Bot hỏi tên lớp bằng `ForceReply` hoặc bước nhập text.
2. Validate: trim, không rỗng, giới hạn độ dài, loại bỏ ký tự không hợp lệ với Google worksheet title, xử lý trùng tên không phân biệt hoa/thường.
3. Hiển thị tên và yêu cầu xác nhận.
4. Tạo class trong Supabase, gắn giáo viên tạo lớp vào lớp đó.
5. Tạo worksheet tương ứng trong Google Spreadsheet với header và định dạng Light Theme.
6. Ghi audit log.
7. Nếu Supabase thành công nhưng Google Sheets tạm lỗi, không xóa lớp. Đánh dấu `sheet_sync_status=pending`, thông báo giáo viên lớp đã tạo nhưng tab đang chờ đồng bộ, cron sẽ retry.
8. Chống tạo lớp trùng do webhook retry/double click.

Tên worksheet nên theo đúng tên lớp nếu hợp lệ (ví dụ `Class 2026-4`), giới hạn theo quy định Google Sheets và đảm bảo unique. Không tự thêm Telegram Group hoặc yêu cầu chat_id.

### 9.3 Giáo viên quản lý lớp

Menu giáo viên:

- `📚 Lớp của tôi`
- `📊 Báo cáo hôm nay`
- `📅 Báo cáo theo ngày`
- `👥 Danh sách học viên`
- `🔄 Chuyển học viên`
- `🏆 Streak & Thành tích`
- `➕ Tạo lớp`
- `⚙️ Cài đặt báo cáo`
- `❓ Hướng dẫn`

Chức năng chuyển lớp:

1. Chọn lớp hiện tại.
2. Chọn học viên trong lớp.
3. Chọn lớp đích trong danh sách lớp active.
4. Bot hiển thị xác nhận: tên học viên, lớp cũ, lớp mới.
5. Chỉ chuyển khi giáo viên bấm xác nhận.
6. Ghi lịch sử và đồng bộ `Register Log`.
7. Chuyển membership trong transaction; không để một học viên có hai lớp active.
8. Lớp cũ giữ lịch sử các ngày trước; lớp mới nhận báo cáo từ ngày chuyển có hiệu lực. Không di chuyển/xóa dữ liệu lịch sử.

Giáo viên chỉ xem lớp được phân công. Không được xem các lớp khác bằng cách đoán class ID hoặc sửa callback data.

### 9.4 Báo cáo giáo viên

Mặc định gửi báo cáo tổng hợp DM lúc **21:00 Asia/Ho_Chi_Minh**; cho phép cấu hình sau này. Học viên có giờ nhắc cá nhân mặc định 10:00.

Báo cáo gồm:

- Tên lớp và ngày.
- Tổng số học viên đang active.
- Số hoàn thành ít nhất một task.
- Số nghỉ có xác nhận (`REST_DAY`).
- Số chưa có phản hồi (`UNCONFIRMED`).
- Tỷ lệ hoàn thành.
- Danh sách học viên và số task đã tick (0–3).
- Streak/current milestone nổi bật.
- Comment/ghi chú của học viên (nội dung gốc, có quyền truy cập theo lớp).
- Trạng thái đồng bộ Google Sheets nếu cần.

**Quy tắc ngày và muộn:**

- Ngày hoàn thành được xác định bằng timestamp thực tế theo `Asia/Ho_Chi_Minh`.
- Nếu hoàn thành trước 23:59 của đúng ngày giao: `COMPLETED_ON_TIME`.
- Sau khi ngày đã đóng, không cho backdate hoặc khôi phục điểm/Streak của ngày cũ vì DOCX quy định không bắt làm bù.
- Nếu học viên gửi ghi chú muộn về ngày trước, lưu thành `LATE_NOTE`/sự kiện bổ sung cho giáo viên tham khảo, không sửa ngày active, điểm hoặc Streak lịch sử.
- `REST_DAY` khác `UNCONFIRMED`; không gộp hai loại trong báo cáo.

Giáo viên chủ động truy vấn bằng lệnh/menu deterministic, ví dụ:

- `/report` → chọn lớp → hôm nay / hôm qua / chọn ngày.
- `/students` → chọn lớp → tìm/chọn học viên.
- `/student` → chọn học viên → xem tiến độ/Streak.
- `/classes` → danh sách lớp được phân công.

Không yêu cầu bot hiểu câu hỏi tự do kiểu “Bạn A học thế nào tuần trước?” bằng NLP/LLM. Có thể cung cấp Inline Keyboard dẫn tới đúng bộ lọc.

### 9.5 Telegram Group

- Các Telegram Group hiện có không bị xóa, nhưng **không nằm trong workflow mới**.
- Không gửi task, không thu bài, không chấm điểm, không tổng kết và không đăng thành tích vào group.
- Học viên và giáo viên tương tác với bot qua DM.
- Có thể giữ các bảng `groups`, `enrollments`, `messages` của hệ thống cũ ở chế độ Legacy.

---

## 10. Super Admin trên website

Super Admin **chỉ hoạt động trên website**, không tạo thành vai trò thứ ba trong bot Telegram.

Chủ sản phẩm muốn có một tài khoản Super Admin trên website để chủ sản phẩm và một người cộng sự quản lý hệ thống đơn giản. Tạo một vai trò/quyền `super_admin` phía server; không hardcode password hoặc secret trong source. Nếu cùng dùng một login, ghi rõ audit log không phân biệt được hai người thao tác; thiết kế có thể hỗ trợ thêm tài khoản cùng role sau này nhưng không biến thành nhiều cấp quyền.

Chức năng quản trị tối thiểu:

- Xác thực Super Admin an toàn (ưu tiên Supabase Auth nếu website hiện tại đã sử dụng).
- Quản lý danh sách giáo viên theo Telegram numeric user ID: thêm, kích hoạt, vô hiệu hóa.
- Xem toàn bộ lớp và giáo viên phụ trách.
- Gán/bỏ phân công giáo viên vào lớp.
- Xem roster học viên và lịch sử chuyển lớp.
- Xem trạng thái tạo worksheet/sync Google Sheets và các lỗi đang chờ xử lý.
- Xem audit log thao tác quản trị.
- Không hiển thị service role key, bot token hoặc Google private key ở browser.

**Tích hợp website:**

- Kiểm tra repository hiện tại có frontend website/admin portal chưa.
- Nếu website frontend đã nằm trong repository, tích hợp tối giản vào đúng stack hiện tại.
- Nếu repository hiện tại chỉ là bot API và không có frontend website, không tự ý tạo một frontend lớn hoặc đổi stack. Hãy triển khai API quản trị có xác thực + tài liệu endpoint/schema, đồng thời báo rõ cần repository website để tích hợp UI. Có thể tạo một trang admin rất nhỏ trong Vercel chỉ khi nó phù hợp với cấu trúc sẵn có.
- Mọi endpoint quản trị phải verify JWT/session phía server và kiểm tra quyền `super_admin` từ database; không tin role gửi từ client.

---

## 11. Google Sheets — thiết kế và đồng bộ

### 11.1 Các tab

- `Class 2026-1`
- `Class 2026-2`
- `Class 2026-3`
- `Register Log`
- `Dashboard`
- Mỗi lớp tạo mới sẽ có một worksheet riêng.

Không tạo tab theo Telegram Group ID.

### 11.2 Schema mỗi tab lớp

Mỗi dòng đại diện **một học viên trong một ngày lịch**. Không tạo một dòng cho mỗi task.

Đề xuất header:

1. `Ngày`
2. `Học viên`
3. `Telegram ID` (có thể ẩn hoặc để cuối; không hiển thị trong Dashboard công khai)
4. `Username`
5. `Trình độ`
6. `Chu kỳ`
7. `Day`
8. `Nút thắt`
9. `Nhiệm vụ 1`
10. `Nhiệm vụ 2`
11. `Nhiệm vụ 3`
12. `Số task hoàn thành`
13. `Trạng thái ngày`
14. `Thời gian xác nhận`
15. `Điểm ngày`
16. `Streak hiện tại`
17. `Streak cao nhất`
18. `Từ vựng đã chọn`
19. `Comment học viên`
20. `Cập nhật lúc`
21. `Record Key` (có thể ẩn, dùng idempotency)

Trong cột nhiệm vụ, ghi tên task và trạng thái tick rõ ràng (☑/□); wrap text, tránh nhồi JSON thô vào một ô.

Quy tắc:

- Format ngày `dd/mm/yyyy`, timezone `Asia/Ho_Chi_Minh`.
- Một row key ổn định: `class_id:student_id:local_date` hoặc UUID record key.
- Nếu một học viên đổi lớp giữa ngày, phải thống nhất rule: snapshot daily record thuộc lớp tại thời điểm phát sinh; không nhân đôi vào hai lớp. Ghi history chuyển lớp riêng.
- Sắp xếp theo ngày mới nhất hoặc theo ngày tăng dần nhưng phải nhất quán, có filter.
- Không đưa private student notes/Telegram ID vào Dashboard tổng quan nếu không cần.

### 11.3 Register Log

Tab `Register Log` ghi:

- Thời gian sự kiện (GMT+7).
- Event (`REGISTERED`, `CLASS_TRANSFERRED`, `PROFILE_UPDATED`, `DEACTIVATED`).
- Tên hiển thị.
- Telegram ID.
- Username.
- Lớp cũ.
- Lớp mới/lớp hiện tại.
- CEFR level.
- Nút thắt.
- Giờ nhắc.
- Người thực hiện (student/teacher/super admin ID nếu có).

Ít nhất phải đáp ứng yêu cầu ban đầu: thời gian đăng ký, tên, tài khoản Telegram, lớp.

### 11.4 Dashboard

Tạo `Dashboard` sáng, dễ đọc, không kiểu dark theme:

- Tổng số lớp active.
- Tổng học viên active.
- Số học viên hoạt động hôm nay.
- Số nghỉ có xác nhận.
- Số chưa phản hồi.
- Tỷ lệ hoàn thành theo từng lớp.
- Một bảng thành tích/Streak theo lớp hoặc toàn trường, có bộ lọc nếu khả thi.

Không hiển thị dữ liệu nhạy cảm không cần thiết.

### 11.5 Design system Google Sheets

Phong cách **Light, clean, pastel, dễ nhìn**:

- Header xanh nhạt hoặc xanh pastel, chữ xanh đậm.
- Hàng dữ liệu xen kẽ trắng và xanh rất nhạt.
- Trạng thái hoàn thành xanh lá nhạt; nghỉ vàng/neutral; chưa phản hồi xám; lỗi đồng bộ đỏ nhạt.
- Font dễ đọc, căn giữa cột số/ngày, wrap text cột nhiệm vụ/comment.
- Freeze hàng tiêu đề, bật filter, set column widths hợp lý.
- Không dùng nền đen, màu neon hoặc quá nhiều màu bão hòa.
- Khi tạo class worksheet mới, áp dụng format chuẩn.
- Với ba worksheet hiện tại, kiểm tra dữ liệu trước. Không xóa dữ liệu để tạo lại. Nếu cần migration header/layout, backup hoặc thêm migration an toàn.
- **Không áp dụng lại format trên mỗi lần sync**. Chỉ áp dụng khi tạo tab hoặc khi người quản trị chủ động yêu cầu. Người dùng được tự đổi màu/font/độ rộng cột và các lần sync dữ liệu sau không được ghi đè custom formatting.

### 11.6 Sync reliability

- Supabase là source of truth.
- Khi có sự kiện cần sync, ghi `sheet_sync_outbox` trong cùng transaction hoặc ngay sau transaction với idempotency key.
- Worker cron xử lý outbox theo batch, retry exponential backoff, giới hạn retry và lưu `last_error`.
- Không block webhook lâu vì Google API; webhook phản hồi Telegram nhanh.
- Chống duplicate row khi retry: dùng `Record Key` ổn định; trước khi append phải xác định row hiện có hoặc dùng mapping `sheet_row_number` an toàn. Xử lý được trường hợp Google append thành công nhưng request timeout trước khi backend nhận response.
- Nếu tạo lớp thành công trên Supabase nhưng tạo worksheet lỗi, vẫn giữ lớp và retry sau.
- Không ghi đè/sửa tay nội dung người dùng trong Sheet trừ vùng dữ liệu mà ứng dụng sở hữu.

---

## 12. Data model và migration Supabase

Hãy audit schema cũ và thiết kế các bảng mới có prefix riêng, ví dụ `lm2_*`, để cô lập với 19 bảng `mary_*` Legacy. Không nhất thiết phải dùng đúng tên ví dụ nếu repository có convention tốt hơn, nhưng phải giữ isolation.

Các domain/table cần được cover:

- Telegram user/student profile.
- Teacher authorization/profile.
- Classes.
- Student class membership (enforce một lớp active/student).
- Teacher-class assignment.
- Curriculum cycle 7 ngày.
- Daily task assignment/snapshot.
- Task completion/toggle.
- Daily progress/status.
- Student notes/comments.
- Points ledger.
- Streak state hoặc view/materialized summary.
- Badge milestones.
- Vocabulary bank and student vocabulary entries/sessions.
- Registration/class-transfer audit log.
- Teacher daily report delivery/idempotency.
- Google Sheets sync outbox and sync state.
- Webhook/callback idempotency nếu cơ chế cũ chưa đủ.
- Admin audit log cho website.

### 12.1 Migration requirements

- SQL migration idempotent (`IF NOT EXISTS`, constraint/index guards, safe upsert/seed).
- Không drop các bảng, cột, policy hoặc dữ liệu cũ.
- Không đổi kiểu dữ liệu/constraint legacy nếu chưa có migration và rollback rõ ràng.
- Nếu tái sử dụng `students` hoặc `user_roles`, phải làm tương thích ngược và chứng minh không làm hỏng workflow Legacy. Ưu tiên bảng mới nếu schema cũ không đúng semantics.
- Thêm FK/index/check constraint/unique constraint phù hợp.
- RLS: service-role chỉ dùng server-side; website admin dùng Auth/JWT + RLS/API authorization đúng cách. Không mở public read/write cho dữ liệu học viên.
- Mọi thay đổi nhiều bảng như chuyển lớp, xác nhận task + cộng điểm + update streak phải atomic qua SQL RPC/transaction hoặc cơ chế server-side bảo đảm idempotent.
- Có migration rollback/hướng dẫn khôi phục. Không xóa dữ liệu khi rollback.

### 12.2 Dữ liệu nội dung

- `curriculum_v1.json` chứa chính xác 105 task với stable IDs, day, knot, source title/description, bot title/description, display order, adaptation notes, source page/reference nếu DOCX có.
- Kiểm tra đúng 7 × 5 × 3 = 105 task, đúng 3 task cho mỗi day+knot, không trùng ID, không thiếu description.
- Nội dung là static/versioned; việc chỉnh task sau này cần tăng content version và không sửa lịch sử task đã giao (daily assignment phải lưu snapshot/title/description/version).

---

## 13. Lệnh Telegram và UX

Giữ command set gọn, có mô tả trong Telegram BotFather `setMyCommands` nếu có thể.

### Học viên

- `/start` — onboarding hoặc mở dashboard.
- `/menu` — dashboard.
- `/today` — nhiệm vụ hôm nay.
- `/progress` — tiến độ chu kỳ.
- `/streak` — Streak và danh hiệu.
- `/vocab` — từ vựng bổ trợ.
- `/settings` — giờ nhắc, trình độ, ngôn ngữ/các tùy chọn cho phép.
- `/help` — hướng dẫn.

### Giáo viên

- `/start` hoặc `/menu` — teacher dashboard.
- `/createclass` — tạo lớp.
- `/classes` — lớp được phân công.
- `/report` — mở báo cáo với Inline Keyboard filter.
- `/students` — danh sách học viên.
- `/move_student` — chuyển học viên.
- `/help` — hướng dẫn giáo viên.

Lệnh dùng chung phải xác định vai trò trước khi hiển thị menu. Student không được gọi command giáo viên để vượt quyền.

Ưu tiên Telegram-native UX:

- Inline Keyboard để chọn lớp, trình độ, nút thắt, task, date range, report type.
- ForceReply hoặc flow state có timeout cho tên, comment, tên lớp.
- Edit message thay vì gửi nhiều message mới nếu phù hợp.
- `answerCallbackQuery` cho mọi callback.
- Reply Keyboard persistent chỉ chứa các lối tắt thiết yếu; không để bàn phím quá dài.
- Deep-link/start parameter chỉ dùng khi có chữ ký/validation cần thiết; không tin class ID tự truyền từ client.
- Có nút Back/Cancel/Refresh nhất quán.
- Hỗ trợ nhắn text, voice note/file tùy chọn nếu có ích, nhưng không biến media upload thành điều kiện hoàn thành. Không cần STT/AI xử lý media.

---

## 14. Scheduler — GitHub Actions

Giữ workflow GitHub Actions hiện tại chạy 10 phút/lần và gọi `/api/cron` có Bearer CRON_SECRET.

Cron phải xử lý idempotently các job:

1. Gửi nhiệm vụ/ngữ cảnh học trong giờ nhắc cá nhân, mặc định 10:00 GMT+7.
2. Gửi báo cáo giáo viên theo lớp lúc mặc định 21:00 GMT+7 (có thể cấu hình).
3. Chốt trạng thái ngày sau khi ngày Việt Nam kết thúc (logical cutoff 23:59; thực tế tick đầu tiên sau 00:00 xử lý ngày trước).
4. Tạo summary Day 7 và gửi flow chọn chu kỳ/nút thắt tiếp theo.
5. Trao mốc Streak khi đạt milestone.
6. Retry Google Sheets outbox.
7. Retry các DM/report chưa gửi nếu còn hợp lệ.

Yêu cầu kỹ thuật:

- Mọi date/time logic dùng timezone `Asia/Ho_Chi_Minh`; không dùng UTC date trực tiếp làm ngày học.
- GitHub cron có thể trễ 5–15 phút; code phải tính theo thời gian thực tế và catch-up các job còn thiếu, không dựa vào việc cron chạy đúng giây.
- Mỗi job có unique `job_key`/`run_key`, transaction/lock chống chạy trùng.
- Job chạy lặp lại không gửi tin trùng và không cộng điểm/Streak trùng.
- Nếu missed một cron window, tick sau có thể catch-up nhưng không gửi thông báo cũ không còn hữu ích quá hạn; phân loại rõ job nào được catch-up.
- Cron endpoint verify Bearer CRON_SECRET constant-time nếu có thể; từ chối request thiếu/sai secret.
- Không để xử lý một lớp lỗi làm dừng tất cả lớp khác; batch + per-record error handling.
- Log có context (`job_key`, class/student ID nội bộ) nhưng không log token/secret hoặc dữ liệu nhạy cảm.

---

## 15. Bảo mật, quyền riêng tư và độ tin cậy

- Webhook Telegram: xác minh `TELEGRAM_WEBHOOK_SECRET` nếu đã cấu hình; dedup `update_id`.
- Callback: kiểm tra actor, message ownership, state, expiry và idempotency.
- Cron: yêu cầu Bearer CRON_SECRET.
- Supabase secret/service key chỉ ở server env.
- Google service account JSON chỉ ở server env.
- Không commit `.env`, token, private key, service account JSON, export database hoặc thông tin cá nhân.
- Không log Telegram bot token, Supabase key, Google private key, email/PII không cần thiết.
- Validate và escape mọi text trước khi dùng Telegram Markdown/HTML parse mode; fallback plain text nếu parse lỗi.
- Phân quyền theo Telegram numeric ID và mapping trong DB, không dựa vào username.
- Student chỉ đọc/sửa dữ liệu của chính mình.
- Teacher chỉ đọc học viên/lớp được phân công.
- Website Super Admin chỉ qua authenticated session/JWT và server-side role check.
- Không cho callback data tự khai class_id/user_id vượt quyền.
- Rate limit các hành động nhạy cảm, validate tên lớp, comment, username.
- Có cơ chế deactivate học viên/giáo viên mà không xóa lịch sử.
- Có hướng dẫn quyền riêng tư ngắn ở onboarding và cách liên hệ quản trị viên.

---

## 16. Environment Variables cần rà soát

Giữ các biến nền hiện tại; bổ sung biến Google Sheets nếu chưa có:

| Variable | Bắt buộc | Ghi chú |
|---|---:|---|
| `TELEGRAM_BOT_TOKEN` | Có | Telegram Bot API token |
| `SUPABASE_URL` | Có | URL project Supabase |
| `SUPABASE_SECRET_KEY` | Có | Secret/service role key, server-only; giữ alias hiện có nếu project dùng tên này |
| `ADMIN_IDS` | Có | Telegram numeric IDs bootstrap theo mapping quyền đã audit |
| `CRON_SECRET` | Có | Phải trùng GitHub Actions secret |
| `TELEGRAM_WEBHOOK_SECRET` | Khuyến nghị | Khớp secret_token của Telegram setWebhook |
| `SUPABASE_JWKS_URL` | Khi dùng website JWT | Không cần cho Telegram webhook thuần nếu không verify JWT |
| `SUPABASE_PUBLISHABLE_KEY` | Tùy website | Không dùng thay secret key phía server |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Có nếu bật Sheets | JSON service account đầy đủ, chỉ Vercel server env |
| `GOOGLE_SPREADSHEET_ID` | Có nếu bật Sheets | `1FxPRYdm5_PhLyQkMgyEpypOkF8vjdvsqeO0AMT-QibM` |
| `DEFAULT_REMINDER_TIME` | Tùy chọn | Mặc định `10:00` |
| `TEACHER_REPORT_TIME` | Tùy chọn | Mặc định `21:00` |
| `APP_MODE` | Theo cơ chế hiện có | Giữ sandbox/live nếu project đang dùng; không để trạng thái campaign cũ làm hỏng bot mới |

**Không cần và không được gọi** `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` trong workflow mới.

Cung cấp `.env.example` chỉ có placeholder, không chứa secret thật. README hướng dẫn Vercel Environment Variables và GitHub Actions Secrets/Variables.

---

## 17. Testing và nghiệm thu bắt buộc

Không được coi là hoàn thành chỉ vì webhook trả HTTP 200 hoặc bot gửi được `/start`.

### 17.1 Unit tests

- Parse/validate toàn bộ curriculum: đúng 105 task.
- Chính xác 7 ngày, 5 nút thắt, 3 task cho mỗi tổ hợp.
- CEFR chỉ A1/A2/B1/B2/C1.
- Mỗi task có stable ID và source text.
- No-AI adaptation được đánh dấu; không có task bị mất hoặc tự thêm.
- Tính +5 tối đa một lần mỗi student/local_date khi có >=1 task chính.
- Hai/ba task cùng ngày vẫn chỉ +5.
- Chọn từ vựng/comment không tự cộng điểm/Streak.
- Streak active, nghỉ, bỏ ngày, quay lại, đổi chu kỳ và timezone boundary.
- Day 7 summary và start cycle kế tiếp.
- Unique active class/student.
- Teacher authorization và class scope.
- Google sheet row key/idempotency.
- Timezone `Asia/Ho_Chi_Minh`, ngày 23:59/00:00 và DST không áp dụng tại VN nhưng không hardcode UTC date.

### 17.2 Integration tests

- Telegram webhook nhận update hợp lệ, reject secret sai nếu bật, dedup update_id.
- Student `/start` đăng ký, chọn lớp, level, focus, reminder.
- `/start` lần hai không tạo duplicate.
- Daily message hiển thị đúng ba task của focus/day.
- Inline keyboard tick nhiều lựa chọn, bỏ tick, xác nhận.
- Double-click/callback replay không nhân đôi điểm/Streak.
- Student không chuyển lớp được.
- Teacher tạo lớp, tự được gán lớp.
- Teacher chuyển học viên qua Inline Keyboard; lịch sử được lưu.
- Teacher không truy cập lớp ngoài quyền.
- Giáo viên xem report và lịch sử ngày.
- Cron chạy 2 lần không gửi duplicate.
- Google API timeout: Supabase vẫn lưu, outbox pending rồi retry.
- Tạo tab lớp mới và formatting chỉ một lần.
- Existing worksheet không bị clear.

### 17.3 Sandbox/demo

- Giữ một chế độ test/sandbox an toàn hoặc test fixture tương đương.
- Dùng fake Telegram IDs và test classes; không gửi broadcast tới học viên thật khi test.
- Có demo mô phỏng ít nhất: một học viên active 7 ngày, một học viên nghỉ, một học viên bỏ phản hồi, một học viên đổi lớp, một giáo viên quản lý hai lớp.
- Chạy đủ test và ghi kết quả thật vào báo cáo bàn giao.
- Không tuyên bố đã kiểm tra Google/Telegram production nếu chưa có credentials và quyền truy cập thật.

### 17.4 Kiểm tra tuyệt đối không AI

Thêm kiểm tra tự động hoặc grep audit để xác nhận workflow mới:

- Không import/gọi `mary.ai`.
- Không có HTTP call tới DeepSeek/OpenAI/Gemini hoặc endpoint model.
- Không yêu cầu LLM env.
- Không có callback/menu Little Mary+.
- Report/vocab/task output lấy từ static content/template/SQL aggregation.

Giữ `mary/ai.py` cũ nếu cần cho Legacy, nhưng không được import hoặc chạy trong entry point mới.

---

## 18. Kế hoạch triển khai theo phase

### Phase 0 — Audit và bảo toàn

- Audit repo/schema/env references.
- Ghi rõ phần tái sử dụng và Legacy.
- Backup/branch trước thay đổi nếu workflow cho phép.
- Chưa xóa hoặc sửa dữ liệu production.

### Phase 1 — Content & data foundation

- Trích 105 nhiệm vụ từ DOCX vào versioned JSON.
- Validate 105 task và các biến thể không-AI.
- Viết migration Supabase idempotent/non-destructive.
- Implement domain functions/RPC và test data model.

### Phase 2 — Student DM flow

- Onboarding.
- Chọn lớp, trình độ, nút thắt, giờ nhắc.
- Daily 3 tasks.
- Inline multi-select/check/confirm.
- Comment/note.
- Cycle Day 1–7 và summary.

### Phase 3 — Points, streak, vocab

- +5/day, streak, milestone, class leaderboard.
- Vocabulary bank static và chức năng chọn/tự nhập/ôn.
- Không AI.

### Phase 4 — Teacher tools

- Teacher authorization.
- Create class.
- Assign class.
- Move student.
- Reports and student lookup.
- Daily report DM.

### Phase 5 — Google Sheets

- Existing tabs migration an toàn.
- Register Log, Dashboard.
- Class worksheet creation.
- Outbox/retry/idempotent sync.
- Light theme formatting.

### Phase 6 — Website Super Admin

- Tích hợp vào website nếu source hiện có.
- Quản lý teachers/class assignments và sync status.
- Nếu không có frontend repository, tạo API contract + hướng dẫn tích hợp, không dựng một stack khác tùy tiện.

### Phase 7 — Hardening & handover

- Tests, demo, security review.
- Vercel/GitHub env guide.
- SetWebhook/check health.
- Runbook và rollback.
- Báo cáo những gì đã làm, file đã sửa/tạo, migration cần chạy, env thiếu, test đã chạy và test chưa thể chạy.

---

## 19. Deliverables bắt buộc

Bàn giao tối thiểu:

1. Audit report hiện trạng và quyết định kiến trúc.
2. `content/curriculum_v1.json` chứa đủ 105 task, stable IDs và no-AI adaptations.
3. `content/vocabulary_seed.vi.json` hoặc word bank ban đầu có nguồn/metadata; nếu chưa đủ dữ liệu kiểm chứng, triển khai luồng tự nhập trước và ghi rõ hạn chế.
4. SQL migrations idempotent, non-destructive và rollback notes.
5. Code Telegram bot mới, student flow, teacher flow, callbacks.
6. Cron jobs mới và GitHub Actions-compatible.
7. Google Sheets API integration, outbox, tab templates và formatting.
8. Website Super Admin integration hoặc API contract nếu chưa có frontend repo.
9. `.env.example` không có secret.
10. README cài đặt từ đầu và hướng dẫn nâng cấp từ phiên bản cũ.
11. Hướng dẫn chuyển webhook an toàn, không làm gián đoạn bot ngoài ý muốn.
12. Test report có lệnh chạy và kết quả thực tế.
13. Runbook xử lý lỗi: Telegram webhook, Supabase, cron, Google Sheets sync, callback retry, chuyển lớp.
14. Rollback plan không xóa bảng/dữ liệu Legacy.

---

## 20. Definition of Done

Chỉ báo hoàn thành khi tất cả điều sau được kiểm chứng:

- Bot mới có thể chạy bằng Vercel Python + Supabase REST + GitHub Actions cron.
- Không có LLM/AI call hoặc AI dependency trong workflow mới.
- Legacy menu/workflow không xuất hiện và cron cũ không gửi tin ngoài ý muốn; code/database cũ vẫn được bảo toàn.
- Student có thể đăng ký, chọn đúng một lớp, một level CEFR và một nút thắt.
- Mỗi ngày bot gửi đúng 3 task của đúng Day/nút thắt.
- Học viên tick một/nhiều task bằng Inline Keyboard; không cần bằng chứng.
- Mỗi ngày có ít nhất một task hoàn thành thì cộng +5 đúng một lần.
- Nghỉ/bỏ lỡ không bị bắt làm bù; Streak và status xử lý theo rule đã nêu.
- Day 7 có tổng kết và chọn chu kỳ/nút thắt kế tiếp.
- Student chỉ ở một lớp active; teacher chuyển lớp được và có audit log.
- Teacher chỉ xem lớp được phân công, có thể tạo lớp, xem report và báo cáo DM.
- Google Sheets có ba tab hiện tại, Register Log, Dashboard và tab mới tự tạo; sync có retry/idempotency.
- Người dùng tự đổi màu/format sheet không bị API ghi đè trong mỗi lần sync.
- Website Super Admin được bảo vệ server-side hoặc có API contract bàn giao rõ ràng.
- Cron chạy lặp không duplicate message/points/badges/rows.
- Unit/integration tests chạy thành công hoặc các test bị block bởi secret/production access được liệt kê minh bạch.

**Không được đánh đổi dữ liệu hiện tại để hoàn thành nhanh.** Bất kỳ thao tác destructive nào với Supabase, Google Sheets hoặc Telegram production phải có backup, giải thích và xác nhận riêng trước khi thực hiện.

---

## 21. Những điều không được tự ý làm

- Không đưa AI vào dưới tên gọi “optional”, “fallback”, “smart summary” hoặc bất kỳ dạng nào.
- Không biến bot thành chatbot NLP; menu/command/template deterministic là đủ.
- Không tự thêm C2 hoặc một hệ CEFR khác.
- Không tự tạo thêm task ngoài 105 task nếu chưa được duyệt.
- Không yêu cầu học viên đăng bài lên Telegram Group.
- Không yêu cầu nộp voice/file/bằng chứng để đánh dấu task hoàn thành.
- Không để học viên tự chuyển lớp.
- Không dùng Telegram Group ID làm class ID.
- Không chấm điểm từ comment bằng heuristic từ khóa.
- Không cộng điểm nhiều lần/ngày hoặc cộng lại ngày cũ.
- Không xóa các bảng cũ, 19 bảng `mary_*`, dữ liệu student/role cũ hoặc các tab Google Sheets hiện có.
- Không ghi secret vào log, source, GitHub hoặc browser.
- Không tuyên bố deploy/production test khi chưa có quyền thực tế.

---

## 22. Bắt đầu thực hiện

Hãy bắt đầu bằng việc audit repository và đọc file DOCX đính kèm. Sau đó:

1. Trình bày audit ngắn và các rủi ro quan trọng.
2. Viết/điều chỉnh kế hoạch theo đúng cấu trúc thực tế của repo.
3. Triển khai lần lượt các phase, giữ project chạy được sau từng phase.
4. Chạy test và ghi lại kết quả thực tế.
5. Bàn giao file list, migration, env checklist, deploy steps, rollback và các điểm cần chủ sản phẩm duyệt.

Nếu thiếu quyền truy cập Production hoặc Google/Telegram secret, vẫn phải hoàn thành code, SQL, test mock và tài liệu. Không yêu cầu người dùng gửi secret trong chat; hướng dẫn họ đặt secret trong Vercel/GitHub settings.

**Ưu tiên cao nhất:** một chatbot Telegram đơn giản, ổn định, dễ vận hành, thuần rule-based, dùng đúng bộ 105 nhiệm vụ và tận dụng tối đa hạ tầng đang có.
