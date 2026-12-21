# Little Mary — Giả định cần Mary duyệt & ghi chú triển khai

## Giả định nghiệp vụ (cần Mary xác nhận trước khi bật LIVE)
1. **Điểm đóng góp từ bài đăng trễ**: điểm thực hành trễ (+4) ghi cho đúng ngày đã luyện; điểm đóng góp (+3/+2/+2) phát sinh từ bài đăng trễ được ghi cho **ngày đăng bài** để không mở lại bảng xếp hạng/danh hiệu của ngày đã chốt.
2. **Danh hiệu chuỗi** được chốt vào ngày đóng sổ khi chuỗi đạt mốc 3/4/5/6/7 (kể cả khi chuỗi được bù bởi báo cáo trễ), không bổ sung tên vào danh sách của ngày đã chốt trước đó.
3. **Danh hiệu đóng góp** (Người nhiệt tình, Người suy ngẫm sâu sắc, Người tìm ra điều mới, Người chăm chỉ, Người vượt qua chính mình, Người bước ra khỏi vùng an toàn) chỉ trao một lần trong cả chiến dịch, ở lần chốt ngày đầu tiên có căn cứ.
4. **Phân loại bằng rule** (VI/EN/RU) là mặc định; khi Little Mary+ bật, AI chỉ bổ sung cho tin nhắn mơ hồ và luôn có fallback rule + template. Ngưỡng/khóa từ dễ chỉnh trong `mary/scoring.py`, nội dung Playbook trong `mary/playbook.py`.
5. **Báo cáo trễ** phải ghi rõ ngày (hôm qua, ngày N, dd/mm); không ghi rõ ngày thì tính theo ngày đăng bài.
6. **Chia sẻ nhóm**: chỉ tin nhắn của học viên đã hoàn tất onboarding (và không phải Admin/Manager) mới được chấm điểm; tin nhắn trong chế độ Sandbox không được chấm điểm về sau.
7. **Nút chuyển trạng thái bài tập**: “Đã báo cáo hoàn thành” / “Có nhắc đến, chưa xác nhận” / “Chưa có báo cáo”; không suy diễn học viên chưa làm chỉ vì không thấy bài đăng.
8. **Link nhóm 23:45**: ưu tiên `group_link` đặt trong `/settings`; nếu không có, bot thử `getChat` để lấy username/invite link, cuối cùng suy ra `https://t.me/c/...` cho supergroup.
9. **Tài khoản Manager**: chỉ Admin gốc (`ADMIN_IDS`) hoặc role `admin` được cấp/xóa Manager và đổi SANDBOX/LIVE, link nhóm, ngày bắt đầu.
10. **Điều chỉnh kế hoạch**: bản điều chỉnh có mô tả rõ ràng (≥5 ký tự) được ghi nhận; điểm thực hành vẫn chỉ xét theo bài báo cáo thực hành đăng trên nhóm.
11. **Khiếu báo cáo sót**: bot đối chiếu lại log nhóm và chuyển kèm ghi chú cho Mary; bot không tự cộng/đổi điểm theo phỏng đoán.

## Biến môi trường
- `TELEGRAM_BOT_TOKEN`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY` (hoặc `SUPABASE_SERVICE_ROLE_KEY`), `ADMIN_IDS`
- `APP_MODE=sandbox` (mặc định) hoặc `live` cho chiến dịch tạo mới
- `CRON_SECRET` (bắt buộc để gọi `/api/cron`; Vercel gửi `Authorization: Bearer $CRON_SECRET`)
- `TELEGRAM_WEBHOOK_SECRET` (khuyến nghị; đặt cùng `secret_token` khi setWebhook)
- `LLM_API_KEY`, `LLM_BASE_URL` (mặc định `https://api.deepseek.com/v1`), `LLM_MODEL` (mặc định `deepseek-chat`; đặt tên model DeepSeek của bạn nếu gateway dùng tên khác)

## Database & Cron
- Chạy `sql/schema.sql` (nếu chưa có) rồi `sql/little_mary.sql`.
- Webhook: `/api/webhook`; cron: `/api/cron` mỗi 10 phút + 16:59 UTC (23:59 GMT+7). Nếu `/api/cron` không được deploy cùng entrypoint, gọi `/api/webhook?cron=1` với cùng header `Authorization: Bearer <CRON_SECRET>`. Nếu Vercel Hobby giới hạn cron, dùng cron ngoài gọi mỗi 5–10 phút; nhắc theo giờ học viên cần cron chạy ít nhất mỗi giờ.
- Mọi mốc ngày/giờ tính theo `Asia/Ho_Chi_Minh` (GMT+7).
- Bot **không bao giờ** tự đăng hay trả lời trong nhóm; bản nháp danh hiệu/tổng kết chỉ gửi riêng cho Admin để Mary duyệt và tự đăng.
