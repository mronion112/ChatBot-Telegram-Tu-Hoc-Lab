# Hướng dẫn nhanh — Little Mary v2 (Tự Học Lab)

## Học viên

1. Mở chat riêng với bot `@little_maryvu_bot`, bấm `/start`.
2. Bấm **✅ Đồng ý & tiếp tục**; gõ tên bạn muốn được gọi (hoặc **⏭️ Bỏ qua** để dùng tên Telegram).
3. Chọn **lớp**, **trình độ A1–C1** và **1 trong 5 nút thắt** bạn muốn tháo gỡ; chọn giờ nhắc (mặc định 10:00) rồi **✅ Xác nhận**.
   - Sau khi xác nhận, yêu cầu vào lớp ở trạng thái **⏳ Chờ duyệt**. Super Admin duyệt trên website thì bạn mới nhận nhiệm vụ (bot sẽ nhắn khi được duyệt).
4. Hằng ngày, đến giờ nhắc: bot gửi Day hiện tại và **3 lựa chọn**.
   - Bấm **🔍 Chi tiết 1/2/3** để đọc mô tả từng việc.
   - Bấm **✅ Tick nhiệm vụ**, chọn các việc bạn đã làm (**☑️**) rồi bấm **✅ Xác nhận**.
   - Làm ít nhất 1 việc → +5 điểm và Streak tăng 1. Tick thêm việc không cộng thêm điểm.
   - Không làm được hôm nay → bấm **🌙 Hôm nay mình nghỉ**. Không cần học bù; ngày mai học Day kế tiếp.
5. Bạn có thể gửi tin nhắn ghi chú ngắn bất cứ lúc nào, hoặc dùng **📝 Ghi chú của tôi** để xem lại.
6. **📚 Từ vựng (tùy chọn)**: xem gợi ý từ theo trình độ, thêm vào sổ từ, tự nhập từ, quiz. Không tính điểm/Streak.
7. Sau 7 ngày: xem tổng kết và chọn nút thắt cho chu kỳ tiếp theo; Streak được giữ nguyên.

Lệnh: `/menu` `/today` `/progress` `/streak` `/vocab` `/settings` `/help`.

## Lớp demo (test 7 ngày nhanh)

- Trong `/start`, chọn lớp **Class Demo** → chờ Super Admin duyệt trên website (mục **Học sinh chờ duyệt**).
- Làm task như bình thường: `/today` → tick → Xác nhận.
- Gõ `/nextday` để chuyển sang ngày thử nghiệm kế tiếp (Day 2, 3, ... 7) ngay lập tức. Hết Day 7 bot gửi tổng kết và nút chọn nút thắt cho chu kỳ tiếp theo.
- `/nextday` chỉ hoạt động với học viên đang ở lớp demo và khi `demo_mode = true`; lớp thật không bị ảnh hưởng.
- Tab `Class Demo` cập nhật Google Sheets **ngay** sau khi đăng ký/xác nhận/nghỉ/ghi chú/vocab/`/nextday` (sync inline chỉ cho lớp demo khi `demo_mode = true`).

## Giáo viên

Telegram của giáo viên **chỉ tổng hợp thông tin** (lớp, báo cáo, học sinh, streak). Tạo lớp, thêm học sinh, duyệt đăng ký, yêu cầu/duyệt chuyển lớp và đổi lớp trực tiếp được thực hiện trên website Super Admin. Lệnh `/createclass` và `/move_student` trong Telegram sẽ báo chuyển sang website.

- Được Super Admin/ADMIN_IDS phân quyền theo Telegram numeric user ID.
- **Giáo viên cũng có thể dùng tính năng học viên để thử:** bấm `/start` là vào luồng học sinh như bình thường (onboarding → nhận 3 task → tick...) hoặc bấm **🎓 Chế độ học sinh** trong bảng giáo viên. Lệnh/nút giáo viên vẫn hoạt động và chỉ yêu cầu đúng tài khoản giáo viên.
- `/teacher` (hoặc nút **👩‍🏫 Chế độ giáo viên** trong dashboard học sinh) mở bảng giáo viên.
- `/menu` mở dashboard học sinh nếu bạn đã onboarding học sinh, ngược lại mở dashboard giáo viên.
- Dashboard giáo viên: xem lớp được phân công, báo cáo hôm nay/ngày khác, danh sách học viên, chuyển học viên, bảng Streak, tạo lớp.
- `/createclass`: nhập tên lớp → xác nhận → bot tạo lớp và tab Google Sheets (có thể chờ đồng bộ ít phút).
- `/move_student`: chọn lớp hiện tại → học viên → lớp đích → xác nhận. Lịch sử được ghi lại; học viên chỉ có 1 lớp active.
- Mỗi tối 21:00 bot gửi báo cáo riêng cho từng lớp: số hoàn thành, nghỉ, chưa phản hồi, tỷ lệ, danh sách 0–3 việc, Streak/danh hiệu, ghi chú nguyên văn.

Lệnh: `/classes` `/report` `/students` `/move_student` `/settings` `/help`.
