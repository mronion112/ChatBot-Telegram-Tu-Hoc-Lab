BOTTLENECK_ORDER = ["speak", "use", "place", "rhythm", "adjust"]

BOTTLENECKS = {
    "speak": {
        "vi": "Chưa dám nói",
        "en": "Afraid to speak",
        "ru": "Страшно говорить",
    },
    "use": {
        "vi": "Chưa quen dùng",
        "en": "Not used to using it",
        "ru": "Не привык использовать",
    },
    "place": {
        "vi": "Chưa có chỗ dùng",
        "en": "No place to use it",
        "ru": "Нет места для практики",
    },
    "rhythm": {
        "vi": "Chưa giữ được nhịp",
        "en": "Can't keep the rhythm",
        "ru": "Не получается держать ритм",
    },
    "adjust": {
        "vi": "Chưa biết điều chỉnh",
        "en": "Not sure how to adjust",
        "ru": "Не знаю, как корректировать",
    },
}

BOTTLENECK_FOCUS = {
    "speak": {
        "vi": "Mục tiêu nhỏ: nói to một câu, không cần hoàn hảo — cứ thử nói thành tiếng.",
        "en": "Small goal: say one sentence out loud; it doesn't need to be perfect — just speak.",
        "ru": "Маленькая цель: произнеси одно предложение вслух, не нужно идеально — просто говори.",
    },
    "use": {
        "vi": "Chọn một mẫu câu ngắn, nghe–nhại 2–3 lần rồi dùng lại bằng câu của bạn.",
        "en": "Pick one short phrase, listen–repeat 2–3 times, then reuse it in your own sentence.",
        "ru": "Выбери короткую фразу, послушай и повтори 2–3 раза, затем используй её в своём предложении.",
    },
    "place": {
        "vi": "Tạo một chỗ dùng nhỏ: tự nói một mình, nhắn cho bạn bè hoặc tham gia một đoạn chat ngắn.",
        "en": "Create a tiny place to use it: talk to yourself, message a friend, or join a short chat.",
        "ru": "Создай маленькое место для практики: поговори с собой, напиши другу или зайди в короткий чат.",
    },
    "rhythm": {
        "vi": "Đặt mốc 5 phút cố định, làm đúng một việc nhỏ rồi ghi lại ngay — duy trì nhịp hơn là làm thật nhiều.",
        "en": "Set a fixed 5-minute slot, do one small thing and note it right away — consistency beats volume.",
        "ru": "Выдели фиксированные 5 минут, сделай одно маленькое дело и сразу запиши — регулярность важнее объёма.",
    },
    "adjust": {
        "vi": "Sau khi thử, tự nhận xét một điểm: chỗ nào chưa ổn và lần sau bạn sẽ đổi thế nào?",
        "en": "After trying, notice one thing: what didn't work, and what will you change next time?",
        "ru": "После попытки заметь одно: что не получилось и что изменишь в следующий раз?",
    },
}

DAY_THEMES = {
    1: {
        "vi": "Làm quen: nói một câu thật ngắn giới thiệu về mình bằng tiếng Anh.",
        "en": "Get started: say one short, true sentence introducing yourself in English.",
        "ru": "Начнём: скажи одно короткое правдивое предложение о себе на английском.",
    },
    2: {
        "vi": "Bắt chước: nghe và nhại lại một đoạn hội thoại ngắn.",
        "en": "Shadowing: listen and repeat a short dialogue.",
        "ru": "Повторение: послушай и повтори короткий диалог.",
    },
    3: {
        "vi": "Thử một tình huống nhỏ: đặt một câu hỏi hoặc câu trả lời trong ngữ cảnh quen thuộc.",
        "en": "Try a small situation: ask one question or give one answer in a familiar context.",
        "ru": "Попробуй маленькую ситуацию: задай один вопрос или дай короткий ответ в знакомом контексте.",
    },
    4: {
        "vi": "Mở rộng: thêm một câu hỏi tiếp nối (follow-up) khi trò chuyện.",
        "en": "Expand: add one follow-up question in a conversation.",
        "ru": "Расширяй: добавь один уточняющий вопрос в разговор.",
    },
    5: {
        "vi": "Phản hồi có lý do: nói một ý kiến kèm 'because' hoặc lý do ngắn.",
        "en": "Give a reason: share one opinion with 'because' or a short reason.",
        "ru": "Объясни причину: выскажи мнение с 'because' или короткой причиной.",
    },
    6: {
        "vi": "Ứng dụng thật: dùng tiếng Anh trong một tình huống ngoài giờ học.",
        "en": "Real use: use English in a situation outside practice time.",
        "ru": "Реальное применение: используй английский в ситуации вне занятия.",
    },
    7: {
        "vi": "Tổng kết: kể lại điều mình đã thay đổi và bước tiếp theo.",
        "en": "Wrap up: tell what changed for you and your next step.",
        "ru": "Итог: расскажи, что изменилось, и какой следующий шаг.",
    },
}

NEXT_STEPS = {
    "speak": {
        "vi": [
            "Ngày mai thử nói to một câu ngắn trước khi viết ra giấy — chỉ cần nghe rõ giọng mình.",
            "Thử ghi âm một câu bạn hay ngại nói, nghe lại và sửa đúng một chỗ nhỏ.",
            "Nói một câu chào hoặc giới thiệu ngắn bằng tiếng Anh khi gặp người quen hôm nay.",
        ],
        "en": [
            "Tomorrow say one short sentence out loud before writing it down — just hear your own voice.",
            "Record one sentence you usually avoid saying, listen back and fix one small thing.",
            "Try one short English greeting or introduction with someone you meet today.",
        ],
        "ru": [
            "Завтра произнеси одно короткое предложение вслух до того, как запишешь — просто услышь свой голос.",
            "Запиши одно предложение, которое обычно избегаешь говорить, послушай и исправь одну мелочь.",
            "Попробуй короткое приветствие или представление на английском с кем-нибудь сегодня.",
        ],
    },
    "use": {
        "vi": [
            "Chọn một mẫu câu bạn vừa dùng và đặt thêm hai câu mới với mẫu đó.",
            "Thử dùng lại cụm từ hôm nay trong một tin nhắn ngắn cho bạn bè.",
            "Ghi lại một mẫu câu nghe được hôm nay và nhại lại ba lần trước khi ngủ.",
        ],
        "en": [
            "Take one phrase you used today and make two new sentences with it.",
            "Reuse today's phrase in a short message to a friend.",
            "Note one phrase you heard today and repeat it three times before bed.",
        ],
        "ru": [
            "Возьми одну фразу, которую использовал сегодня, и составь с ней два новых предложения.",
            "Используй сегодняшнюю фразу в коротком сообщении другу.",
            "Запиши одну услышанную сегодня фразу и повтори её три раза перед сном.",
        ],
    },
    "place": {
        "vi": [
            "Tìm một chỗ dùng nhỏ cho ngày mai: một cuộc gọi ngắn, một tin nhắn hoặc tự nói khi đi bộ.",
            "Thử bắt chuyện bằng một câu tiếng Anh ngắn ở nơi bạn thường ghé qua.",
            "Đặt một khung giờ cố định 5 phút và một địa điểm cụ thể để dùng tiếng Anh.",
        ],
        "en": [
            "Find one tiny place to use English tomorrow: a short call, a message, or self-talk on a walk.",
            "Try one short English sentence in a place you usually visit.",
            "Pick a fixed 5-minute slot and a specific place for English practice.",
        ],
        "ru": [
            "Найди одно маленькое место для английского завтра: короткий звонок, сообщение или разговор с собой на прогулке.",
            "Попробуй короткую английскую фразу в месте, где ты обычно бываешь.",
            "Выбери фиксированные 5 минут и конкретное место для практики английского.",
        ],
    },
    "rhythm": {
        "vi": [
            "Giữ mốc 5 phút cố định vào cùng giờ mỗi ngày, chỉ cần một việc nhỏ và ghi lại ngay.",
            "Ngày mai làm một việc nhỏ hơn hôm nay nhưng đúng giờ đã chọn — ưu tiên không bỏ nhịp.",
            "Chuẩn bị trước một câu/từ cho ngày mai để bắt đầu nhanh trong 5 phút.",
        ],
        "en": [
            "Keep the same 5-minute slot each day, do one small thing and note it immediately.",
            "Tomorrow do something smaller than today but at your chosen time — protect the streak.",
            "Prepare one sentence or word for tomorrow so you can start within 5 minutes.",
        ],
        "ru": [
            "Держи те же 5 минут каждый день, делай одно маленькое дело и сразу записывай.",
            "Завтра сделай меньше, чем сегодня, но в выбранное время — главное не прервать ритм.",
            "Подготовь одно предложение или слово на завтра, чтобы начать за 5 минут.",
        ],
    },
    "adjust": {
        "vi": [
            "Ghi lại một điểm bạn muốn sửa và thử lại đúng điểm đó vào ngày mai.",
            "Chọn một cách điều chỉnh nhỏ (chậm hơn, ngắn hơn, đơn giản hơn) và thử ngay ngày mai.",
            "Hỏi lại một câu bạn từng nói chưa ổn và nói lại theo cách khác vào lần tới.",
        ],
        "en": [
            "Note one thing you want to fix and retry exactly that tomorrow.",
            "Pick one small adjustment (slower, shorter, simpler) and try it tomorrow.",
            "Revisit one sentence that didn't feel right and say it another way next time.",
        ],
        "ru": [
            "Запиши один момент, который хочешь исправить, и попробуй его завтра.",
            "Выбери одну маленькую корректировку (медленнее, короче, проще) и попробуй завтра.",
            "Вернись к одному предложению, которое звучало не так, и скажи иначе в следующий раз.",
        ],
    },
}


def bottleneck_name(key: str, lang: str) -> str:
    return BOTTLENECKS.get(key, {}).get(lang) or BOTTLENECKS.get(key, {}).get("vi") or key


def suggestion(day: int, bottleneck: str, lang: str) -> str:
    day = day if day in DAY_THEMES else 1
    theme = DAY_THEMES[day].get(lang) or DAY_THEMES[day]["vi"]
    focus = BOTTLENECK_FOCUS.get(bottleneck, BOTTLENECK_FOCUS["speak"]).get(lang) or \
        BOTTLENECK_FOCUS.get(bottleneck, BOTTLENECK_FOCUS["speak"])["vi"]
    return f"📖 {theme}\n🎯 {focus}"


def next_step(day: int, bottleneck: str, lang: str) -> str:
    options = NEXT_STEPS.get(bottleneck, NEXT_STEPS["speak"]).get(lang) or \
        NEXT_STEPS.get(bottleneck, NEXT_STEPS["speak"])["vi"]
    return options[(max(1, day) - 1) % len(options)]
