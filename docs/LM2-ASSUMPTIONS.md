# Giả định & điểm cần Mary duyệt — Little Mary v2

1. Chu kỳ đầu tiên bắt đầu từ ngày lịch khi học viên hoàn tất onboarding. Sau Day 7, chu kỳ mới bắt đầu ngày liền sau Day 7 nếu học viên chọn sớm (hoặc đã chọn `next_knot` trước); nếu chọn muộn hơn thì bắt đầu từ ngày chọn (không backdate ngày đã trôi qua); Streak giữ nguyên khi chu kỳ liền mạch.
2. Bỏ lỡ ngày: không học bù; Day kế tiếp theo lịch; `UNCONFIRMED` (không phản hồi) khác `REST_DAY` (tự chọn nghỉ). Cả hai không tăng Streak.
3. Điểm: +5 một lần/ngày lịch khi có ≥1 task chính được xác nhận; chọn từ vựng/ghi chú không tạo điểm/Streak.
4. Streak đứt khi có ngày không active; quay lại bắt đầu từ 1; không Streak Freeze. Đổi chu kỳ/nút thắt không reset Streak.
5. Đổi nút thắt trong Cài đặt có hiệu lực kế chu kỳ (không sửa ngày đã giao). Trên Day 7, học viên vẫn chọn nút thắt kế tiếp bằng nút; nếu đã chọn trước thì hệ thống tự mở chu kỳ mới ngày kế tiếp.
6. Nhắc học viên mặc định 10:00 GMT+7, cá nhân hóa được; báo cáo giáo viên mặc định 21:00 GMT+7. Cron trễ vẫn catch-up chốt ngày cũ và gửi báo cáo ngày trước nếu chưa gửi.
7. Ghi chú: học viên gửi tin nhắn chữ thường ngoài flow sẽ được lưu làm ghi chú cho ngày hiện tại; ghi chú là tùy chọn, không bắt buộc để tick.
8. Từ vựng: word bank tĩnh 1000 từ CEFR A1–C1 (nguồn ghi trong `content/README-CONTENT.md`); học viên tự nhập từ không có nghĩa/IPA; quiz lấy từ có nghĩa và 3 đáp án nhiễu từ word bank cùng trình độ.
9. Chuyển lớp: giáo viên phải được phân công lớp hiện tại; lớp đích thuộc danh sách lớp active; lịch sử ghi ở `lm2_class_transfers` + `lm2_events` + Register Log; ngày đã phát sinh giữ snapshot lớp cũ, báo cáo lớp mới tính từ ngày chuyển có hiệu lực.
10. Giáo viên: `ADMIN_IDS` là bootstrap teacher (trừ khi bị tắt trong `lm2_teachers`); giáo viên khác do Super Admin thêm trên website; mỗi giáo viên chỉ thấy lớp được phân công. Tài khoản giáo viên cũng dùng được tính năng học viên (test): `/start` = onboarding/dashboard học sinh; `/teacher` hoặc nút chuyển chế độ mở dashboard giáo viên; lệnh/nút giáo viên mới check quyền giáo viên.
11. Super Admin chỉ trên website (`/api/admin`), xác thực Supabase Auth; email phải có trong `lm2_admins` active hoặc env `SUPER_ADMIN_EMAILS`; không có vai trò Super Admin trong bot Telegram.
12. 18 task có nhắc AI/prompt đã được viết biến thể không-AI trong `content/README-CONTENT.md` và có `adaptation_note`; cần Mary duyệt nội dung này trước khi dùng cho học viên thật.
13. Ngôn ngữ mặc định `vi`; bot mới không hiển thị chuyển ngôn ngữ (chuỗi en/ru cũ vẫn còn nhưng chuỗi mới fallback vi).
14. Mock data: 3 lớp `Class 2026-1/2/3` × 10 học viên, 2 giáo viên mock (1 quản lý 2 lớp), 1 học viên chuyển lớp; ID Telegram mock `9900000201…` + `is_mock=true` để cron không gửi tin thật.
15. Xác minh `TELEGRAM_WEBHOOK_SECRET` được bật khi env có giá trị (bắt buộc setWebhook kèm `secret_token`).
16. Ghi chú muộn: `/note_prev <nội dung>` lưu ghi chú cho ngày hôm qua (`is_late=true`), không sửa daily status/điểm/Streak; giáo viên xem trong báo cáo ngày liên quan và cột Comment sheet. Ghi chú thường (text/📝) gắn ngày hiện tại.
17. Rate limit tối thiểu: ghi chú 1 giây/lần, tự nhập từ vựng 2 giây/lần; các callback còn lại dựa vào idempotency/unique constraint.
18. Lớp demo: `Class Demo` (lưu `demo:class_id` trong `lm2_bot_state`) dùng để test full pipeline; `/nextday` chỉ dành cho học viên lớp demo, cộng offset `demo:offset:<uid>` để dịch ngày ảo (RPC confirm/rest chấp nhận ngày ảo theo offset). Cron nhắc/Day7/báo cáo giáo viên/badges bỏ qua lớp demo; Dashboard không tính lớp demo; tab `Class Demo` sync Sheets **inline ngay sau mỗi thao tác của học viên demo** (đăng ký, xác nhận, nghỉ, ghi chú/vocab, `/nextday`; lỗi Google được log và không làm hỏng bot). Khi hết Day 7, `/nextday` gửi tổng kết + nút chọn nút thắt kế tiếp.
