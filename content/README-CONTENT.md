# Nội dung Little Mary v2 — README-CONTENT

## 1. `curriculum_v1.json`

- Nguồn: `Tu-Hoc-Lab-105-Nhiem-Vu-7-Ngay.docx` (trích tự động bằng `scripts/build_curriculum.py`, không chép từ trí nhớ).
- Kiểm chứng: 105 task, 7 day × 5 nút thắt × 3 lựa chọn = 35 ô × 3; 105 ID ổn định duy nhất; đủ `source_title`, `source_description`, `bot_title`, `bot_description`; CEFR chỉ `A1,A2,B1,B2,C1`.
- `content_version = 1`. Khi sửa nội dung: tăng version (tạo `curriculum_v2.json`), không sửa task đã giao vì daily assignment lưu snapshot trong DB.
- `source_ref`: lưu trang Playbook nếu DOCX ghi `(tr. N)`.

### 18 task có biến thể không-AI (Mary duyệt)

Danh sách ID, giữ nguyên mục tiêu/khối lượng, bỏ yêu cầu AI/prompt, ghi `adaptation_note`:

| ID | Nguồn | Biến thể bot |
|---|---|---|
| d1_speaking_confidence_3 | Trò chuyện 5 phút với AI | Nói 5 phút theo câu hỏi gợi ý |
| d1_using_expressions_3 | Dùng 3 cụm với AI | Tự đặt 3 câu hỏi cho 3 cụm |
| d1_no_usage_context_2 | Tìm chỗ dùng với AI | Tìm 2 cách lồng tiếng Anh hợp lịch |
| d2_speaking_confidence_3 | Trả lời 3 câu dù bí từ | Trả lời 3 câu gợi ý dù bí từ |
| d2_using_expressions_3 | Trả lời AI bằng 3 cụm | Trả lời 3 câu hỏi bằng 3 cụm |
| d2_no_usage_context_2 | Chọn gợi ý vừa với lịch | Chọn một cách 5–10 phút vừa lịch |
| d2_no_adjustment_method_3 | Soạn câu hỏi phản hồi | Soạn một câu hỏi phản hồi |
| d3_speaking_confidence_1 | Trò chuyện 5–10 phút | Nói 5–10 phút theo câu hỏi gợi ý |
| d3_using_expressions_2 | Luyện 3 lượt hỏi đáp | Tự luyện 3 lượt hỏi đáp |
| d3_no_adjustment_method_1 | Xin phản hồi, chọn một điểm | Tự nhận xét và chọn một điểm |
| d3_no_adjustment_method_3 | Xin phản hồi theo tiêu chí | Nhận phản hồi theo tiêu chí |
| d4_speaking_confidence_3 | Đóng vai tình huống sắp gặp | Tập nói tình huống sắp gặp |
| d4_using_expressions_3 | Đổi vai rồi dùng lại cụm | Đổi tình huống rồi dùng lại cụm |
| d5_speaking_confidence_2 | Trả lời thêm một câu nối tiếp | Trả lời thêm một câu nối tiếp |
| d5_using_expressions_3 | Dùng cụm cũ trong lượt hỏi đáp | Tự hỏi đáp với 3 cụm cũ |
| d6_no_adjustment_method_3 | Đối chiếu phản hồi với ví dụ | Đối chiếu góp ý với ví dụ đáng tin cậy |
| d7_speaking_confidence_3 | Lập kế hoạch nói an toàn | Lập kế hoạch nói an toàn |
| d7_no_adjustment_method_2 | Chọn cách xin phản hồi | Chọn cách xin phản hồi |

Không có task nào bị xóa/thêm; không đổi mục tiêu hay tăng khối lượng; không yêu cầu nộp minh chứng.

## 2. `vocabulary_seed.vi.json`

- 1000 từ: A1 250 · A2 250 · B1 250 · B2 150 · C1 100; mỗi từ có `cefr`, `pos`, `meaning_vi`, `ipa`, `example_en`/`example_vi` (hiện trống), `topic` ("general"), `source` metadata.
- Nguồn (ghi rõ trong `source_metadata`):
  - CEFR + POS: `mangomint1805/minto-dictionary` `tools/cefr-ref.json` (Oxford 3000/5000; CEFR-J Wordlist 1.5 — OLP; Octanove Vocabulary Profile C1/C2).
  - Nghĩa Việt + IPA: `mangomint1805/minto-dictionary` `data/basic.js` (en_vn_dic MIT + CMU Pronouncing Dictionary).
  - Ưu tiên tần suất: `first20hours/google-10000-english`.
- Hạn chế: ví dụ chưa có (trường trống, word bank hiển thị nghĩa/IPA); topic chặc định "general"; từ là từ đơn/đa từ phổ biến theo nguồn, không tự sinh bằng model.
- Có thể tái sinh bằng `python3 scripts/build_vocabulary.py` (cache vào `scripts/.cache/`, đã gitignore).
- Seed vào DB: `lm2_vocab_words` qua `lm2seed.seed_vocab()` (cron action hoặc admin). Bot dùng JSON tĩnh để gợi ý/quiz nên vẫn chạy dù bảng trống.

## 3. `settings.json`

- Mốc danh hiệu (3/7/14/30/60/100 ngày) và giờ mặc định (10:00 học viên, 21:00 báo cáo giáo viên) đổi được không sửa code lõi; env `DEFAULT_REMINDER_TIME`/`TEACHER_REPORT_TIME` override nếu cần.
