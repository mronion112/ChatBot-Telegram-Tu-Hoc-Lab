#!/usr/bin/env python3
"""Trich 105 nhiem vu tu DOCX nguon va sinh content/curriculum_v1.json."""
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
DOCX = ROOT / "Tu-Hoc-Lab-105-Nhiem-Vu-7-Ngay.docx"
OUT = ROOT / "content" / "curriculum_v1.json"

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

KNOTS = [
    ("SPEAKING_CONFIDENCE", "Chưa dám nói"),
    ("USING_EXPRESSIONS", "Chưa quen dùng"),
    ("NO_USAGE_CONTEXT", "Chưa có chỗ dùng"),
    ("INCONSISTENT_RHYTHM", "Chưa giữ được nhịp"),
    ("NO_ADJUSTMENT_METHOD", "Chưa biết điều chỉnh"),
]
KNOT_BY_NAME = {name: key for key, name in KNOTS}
KNOT_PREFIX = {
    "SPEAKING_CONFIDENCE": "speaking_confidence",
    "USING_EXPRESSIONS": "using_expressions",
    "NO_USAGE_CONTEXT": "no_usage_context",
    "INCONSISTENT_RHYTHM": "inconsistent_rhythm",
    "NO_ADJUSTMENT_METHOD": "no_adjustment_method",
}

# Bản biến thể không-AI: giữ nguyên mục tiêu, không tăng khối lượng, không yêu cầu minh chứng.
NO_AI = {
    "d1_speaking_confidence_3": (
        "Nói 5 phút theo câu hỏi gợi ý",
        "Chọn một chủ đề quen thuộc. Tự trả lời thành tiếng 5 câu hỏi gợi ý có sẵn (chuyện gì? ở đâu? với ai? khi nào? bạn thấy thế nào?) trong 5 phút. Cuối lượt, ghi lại một lúc bạn đã nói tiếp dù ngập ngừng.",
        "Thay hoạt động trò chuyện với AI bằng tự trả lời câu hỏi gợi ý tĩnh; giữ mục tiêu nói 5 phút và ghi lại lúc nói tiếp dù ngập ngừng.",
    ),
    "d1_using_expressions_3": (
        "Tự đặt 3 câu hỏi cho 3 cụm",
        "Chọn 3 cụm từng gặp. Tự viết một câu hỏi cho mỗi cụm, rồi trả lời thành tiếng bằng một câu có dùng cụm đó. Ghi lại cụm nào còn khó dùng.",
        "Thay việc nhờ AI hỏi bằng tự soạn câu hỏi tĩnh cho từng cụm; giữ mục tiêu dùng mỗi cụm trong một câu trả lời.",
    ),
    "d1_no_usage_context_2": (
        "Tìm 2 cách lồng tiếng Anh hợp lịch",
        "Ghi 3 hoạt động thường ngày. Với mỗi hoạt động, tự thử một cách nghe, đọc, nói hoặc viết tiếng Anh trong 5–10 phút. Giữ hai cách hợp lịch của bạn nhất.",
        "Thay prompt gợi ý bằng tự liệt kê theo checklist tĩnh; giữ mục tiêu chọn hai cách lồng tiếng Anh hợp lịch.",
    ),
    "d2_speaking_confidence_3": (
        "Trả lời 3 câu gợi ý dù bí từ",
        "Tự trả lời bằng giọng nói 3 câu hỏi quen thuộc: hôm nay bạn làm gì? có gì thú vị? tiếp theo định làm gì? Nếu bí, chèn tiếng Việt để nói hết ý rồi thử nói lại câu đó bằng tiếng Anh.",
        "Thay prompt AI bằng 3 câu hỏi tĩnh; giữ mục tiêu trả lời bằng giọng nói, chèn tiếng Việt khi bí và thử lại.",
    ),
    "d2_using_expressions_3": (
        "Trả lời 3 câu hỏi bằng 3 cụm",
        "Chọn 3 cụm và một tình huống thật. Tự viết 3 câu hỏi về tình huống đó, rồi trả lời mỗi câu bằng một cụm. Ghi cụm nào còn khó gọi ra.",
        "Thay câu hỏi của AI bằng 3 câu hỏi tự soạn; giữ mục tiêu dùng mỗi cụm để trả lời một câu hỏi.",
    ),
    "d2_no_usage_context_2": (
        "Chọn một cách 5–10 phút vừa lịch",
        "Ghi 3 việc thường ngày. Với mỗi việc, tự liệt kê một cách dùng tiếng Anh 5–10 phút. Chọn một gợi ý hợp nhất và gắn nó với một lần cụ thể bạn sẽ làm việc đó.",
        "Thay prompt gợi ý bằng tự liệt kê theo 3 việc thường ngày; giữ mục tiêu chọn một cách 5–10 phút và gắn với lần cụ thể.",
    ),
    "d2_no_adjustment_method_3": (
        "Soạn một câu hỏi phản hồi",
        "Chọn một đoạn viết và chuẩn bị một câu hỏi cho người có chuyên môn hoặc bạn học, chẳng hạn “Chỗ nào dùng từ khiến ý khó hiểu?”. Hôm nay chưa cần gửi.",
        "Thay prompt Huấn luyện viên bằng người có chuyên môn hoặc bạn học; giữ mục tiêu soạn sẵn câu hỏi phản hồi, chưa cần gửi.",
    ),
    "d3_speaking_confidence_1": (
        "Nói 5–10 phút theo câu hỏi gợi ý",
        "Chọn vật nuôi, món ăn hoặc chủ đề bạn thích. Tự trả lời thành tiếng theo các câu hỏi gợi ý: nó là gì, bạn thích gì về nó, một kỷ niệm liên quan. Nói 5–10 phút; nếu bí từ, nói tiếng Việt rồi tiếp tục.",
        "Thay cuộc trò chuyện với AI bằng câu hỏi gợi ý tĩnh; giữ mục tiêu nói 5–10 phút và tiếp tục khi bí từ.",
    ),
    "d3_using_expressions_2": (
        "Tự luyện 3 lượt hỏi đáp",
        "Lấy 3 cụm và câu gốc của chúng. Tự viết một câu hỏi cho mỗi cụm, trả lời từng câu bằng tiếng Anh trước khi xem lại câu gốc, dùng mỗi cụm ít nhất một lần.",
        "Thay prompt AI bằng tự soạn 3 câu hỏi và tự kiểm câu gốc; giữ mục tiêu 3 lượt hỏi đáp với mỗi cụm.",
    ),
    "d3_no_adjustment_method_1": (
        "Tự nhận xét và chọn một điểm",
        "Dùng một bài có sẵn hoặc viết nhanh 4–5 câu. Đọc lại theo 3 tiêu chí: ý rõ, dùng từ, câu dễ theo; hoặc nhờ bạn học/giáo viên đọc nhanh. Chọn một điểm đáng sửa.",
        "Thay phản hồi từ AI bằng tự nhận xét theo checklist tĩnh hoặc nhờ bạn học/giáo viên; giữ mục tiêu chọn một điểm đáng sửa.",
    ),
    "d3_no_adjustment_method_3": (
        "Nhận phản hồi theo tiêu chí",
        "Đưa một đoạn viết hoặc bản chép lời cho bạn học, giáo viên hoặc người tin cậy. Nêu tiêu chí đã chọn; nếu chưa có, hỏi về độ rõ của ý chính. Lưu một góp ý cụ thể và câu gốc.",
        "Thay prompt Huấn luyện viên bằng người thật; giữ mục tiêu nhận góp ý theo tiêu chí và lưu góp ý cụ thể.",
    ),
    "d4_speaking_confidence_3": (
        "Tập nói tình huống sắp gặp",
        "Chọn một tình huống bạn có thể gặp. Nói trước 3–4 câu bạn sẽ dùng, rồi tự nhắc lại từng câu hoặc nhờ một người bạn đóng vai nghe. Mục tiêu: người đối thoại hiểu điều bạn muốn hỏi hoặc nói.",
        "Thay đóng vai với AI bằng tự nói trước hoặc nhờ bạn đóng vai; giữ mục tiêu 3–4 lượt để người đối thoại hiểu ý.",
    ),
    "d4_using_expressions_3": (
        "Đổi tình huống rồi dùng lại cụm",
        "Chọn 3 cụm đã học và một tình huống khác với lần trước. Nói 3 lượt, mỗi lượt dùng một cụm trong một câu trả lời; ghi cụm nào còn khó.",
        "Thay prompt AI bằng tự chọn tình huống mới và tự nói 3 lượt; giữ mục tiêu dùng lại 3 cụm.",
    ),
    "d5_speaking_confidence_2": (
        "Trả lời thêm một câu nối tiếp",
        "Tự trả lời 3 lượt về một chủ đề quen thuộc, rồi thử thêm một câu hỏi nối tiếp nếu thấy thoải mái. Ghi xem bạn có nói tự nhiên hơn không.",
        "Thay prompt AI bằng tự trả lời 3 lượt và tự thêm câu hỏi nối tiếp; giữ mục tiêu mở rộng một lượt nói.",
    ),
    "d5_using_expressions_3": (
        "Tự hỏi đáp với 3 cụm cũ",
        "Viết 3 câu hỏi tình huống mà không lặp lại 3 cụm đã tập. Tự gọi cụm ra và trả lời từng câu trước khi mở ghi chú kiểm tra.",
        "Thay AI hỏi bằng tự soạn 3 câu hỏi tình huống; giữ mục tiêu tự gọi lại 3 cụm trước khi xem gợi ý.",
    ),
    "d6_no_adjustment_method_3": (
        "Đối chiếu góp ý với ví dụ đáng tin cậy",
        "Chọn một góp ý và so với ví dụ trong tài liệu hoặc nguồn đáng tin cậy, hoặc hỏi người có chuyên môn nếu cần. Áp dụng vào một câu rồi ghi điều gì thực sự đổi.",
        "Bỏ câu nhắc coi AI là đáp án cuối cùng; giữ mục tiêu đối chiếu góp ý với ví dụ/nguồn đáng tin cậy và ghi thay đổi.",
    ),
    "d7_speaking_confidence_3": (
        "Lập kế hoạch nói an toàn",
        "Chọn tự thu âm hoặc nói với người bạn tin tưởng. Ghi vì sao cách đó hợp với bạn, lần tới sẽ nói về gì và khi nào.",
        "Bỏ lựa chọn dùng AI và giữ hai cách an toàn; giữ mục tiêu lập kế hoạch nói với lý do, nội dung và thời gian.",
    ),
    "d7_no_adjustment_method_2": (
        "Chọn cách xin phản hồi",
        "Ghi một câu hỏi cụ thể, mẫu bạn sẽ dùng và nguồn bạn sẽ hỏi: người có chuyên môn, bạn học hoặc nguồn đáng tin cậy. Chốt lúc sẽ hỏi và cách sẽ thử lại.",
        "Bỏ nguồn AI khỏi danh sách; giữ mục tiêu chọn câu hỏi, nguồn và thời điểm xin phản hồi.",
    ),
}


def style_of(para):
    ppr = para.find("w:pPr", NS)
    if ppr is None:
        return ""
    s = ppr.find("w:pStyle", NS)
    return s.get(W + "val") if s is not None else ""


def text_of(para):
    return "".join(t.text or "" for t in para.findall(".//w:t", NS))


def bold_text_of(para):
    out = ""
    for r in para.findall("w:r", NS):
        rpr = r.find("w:rPr", NS)
        if rpr is not None and rpr.find("w:b", NS) is not None:
            out += "".join(t.text or "" for t in r.findall("w:t", NS))
    return out


def parse():
    root = ET.fromstring(zipfile.ZipFile(DOCX).read("word/document.xml"))
    paras = root.findall(".//w:body/w:p", NS)

    days = []
    tasks = []
    day = None
    knot = None
    seq_in_knot = 0
    expect_en = False
    expect_intro = False

    for para in paras:
        st = style_of(para)
        txt = text_of(para).strip()
        if not txt:
            continue
        if st == "Heading1" and txt.startswith("Day "):
            m = re.match(r"Day (\d+)\s*[—-]\s*(.+)", txt)
            day = int(m.group(1))
            days.append({
                "day": day,
                "title_vi": m.group(2).strip(),
                "title_en": "",
                "intro": "",
            })
            expect_en = True
            expect_intro = False
            knot = None
            continue
        if expect_en:
            days[-1]["title_en"] = txt
            expect_en = False
            expect_intro = True
            continue
        if expect_intro:
            days[-1]["intro"] = txt
            expect_intro = False
            continue
        if st == "Heading2" and re.match(r"^[1-5]\.\s*", txt):
            knot_name = re.sub(r"^[1-5]\.\s*", "", txt).strip()
            knot = KNOT_BY_NAME[knot_name]
            seq_in_knot = 0
            continue
        if txt.startswith("☐"):
            seq_in_knot += 1
            title_raw = bold_text_of(para)
            title = title_raw.replace("☐", "").strip().rstrip(". ").strip()
            desc = txt.replace("☐", "", 1).strip()
            prefix = title + "."
            if desc.startswith(prefix):
                desc = desc[len(prefix):].strip()
            else:
                desc = re.sub(r"^[^.]+?\.\s*", "", desc, count=1).strip()
            task_id = f"d{day}_{KNOT_PREFIX[knot]}_{seq_in_knot}"
            ref = None
            mref = re.search(r"\(tr\.\s*(\d+)\)", desc)
            if mref:
                ref = f"tr. {mref.group(1)}"
            source_title = title
            source_desc = desc
            adapted = NO_AI.get(task_id)
            if adapted:
                bot_title, bot_desc, note = adapted
            else:
                bot_title, bot_desc, note = source_title, source_desc, None
            tasks.append({
                "id": task_id,
                "day": day,
                "knot": knot,
                "display_order": seq_in_knot,
                "source_title": source_title,
                "source_description": source_desc,
                "bot_title": bot_title,
                "bot_description": bot_desc,
                "adaptation_note": note,
                "needs_content_review": False,
                "source_ref": ref,
            })
    return days, tasks


def validate(days, tasks):
    assert len(days) == 7, f"days={len(days)}"
    assert len(tasks) == 105, f"tasks={len(tasks)}"
    ids = {t["id"] for t in tasks}
    assert len(ids) == 105, "duplicate ids"
    cells = {}
    for t in tasks:
        cells.setdefault((t["day"], t["knot"]), []).append(t)
        assert t["bot_title"].strip() and t["bot_description"].strip()
        assert t["source_title"].strip() and t["source_description"].strip()
        assert t["display_order"] in (1, 2, 3)
    assert len(cells) == 35, f"cells={len(cells)}"
    for (d, k), items in cells.items():
        assert len(items) == 3, f"day {d} knot {k} has {len(items)}"
    for i, day in enumerate(days, 1):
        assert day["day"] == i and day["title_en"] and day["intro"]


def main():
    days, tasks = parse()
    validate(days, tasks)
    payload = {
        "content_version": 1,
        "source_file": DOCX.name,
        "source_title": "7 ngày tháo gỡ nút thắt tiếng Anh — Bộ 105 nhiệm vụ",
        "cefr_levels": ["A1", "A2", "B1", "B2", "C1"],
        "knots": [{"key": k, "name_vi": n} for k, n in KNOTS],
        "days": days,
        "tasks": tasks,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    adapted = [t["id"] for t in tasks if t["adaptation_note"]]
    print(f"wrote {OUT} tasks={len(tasks)} adapted={len(adapted)}")
    print("adapted:", ", ".join(adapted))


if __name__ == "__main__":
    main()
