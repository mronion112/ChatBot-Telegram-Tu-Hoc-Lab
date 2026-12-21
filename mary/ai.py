import json
import re
import time

from .core import HTTP, LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, log_event, utc_iso
from .db import sb_delete, sb_select_one, sb_upsert

LANG_NAMES = {"vi": "Vietnamese", "en": "English", "ru": "Russian"}


def _global_cfg() -> dict:
    if LLM_API_KEY:
        return {
            "enabled": True,
            "key": LLM_API_KEY,
            "model": LLM_MODEL,
            "base_url": LLM_BASE_URL,
            "source": "global",
        }
    return {"enabled": False, "key": "", "model": LLM_MODEL, "base_url": LLM_BASE_URL, "source": "none"}


def resolve_ai(user_id: int | None = None) -> dict:
    global_cfg = _global_cfg()
    if not user_id:
        return global_cfg
    try:
        row = sb_select_one("mary_user_ai", {"user_id": f"eq.{int(user_id)}"})
    except Exception as exc:
        log_event("ai_config_error", user_id=user_id, error=str(exc))
        row = None
    if not row:
        return global_cfg
    own_key = (row.get("api_key") or "").strip()
    enabled = row.get("enabled")
    model = (row.get("model") or LLM_MODEL or "deepseek-chat").strip()
    if own_key:
        if enabled is False:
            return {"enabled": False, "key": "", "model": model, "base_url": LLM_BASE_URL, "source": "own"}
        return {"enabled": True, "key": own_key, "model": model, "base_url": LLM_BASE_URL, "source": "own"}
    if enabled is False:
        return {"enabled": False, "key": "", "model": model, "base_url": LLM_BASE_URL, "source": "global" if global_cfg["key"] else "none"}
    return global_cfg


def ai_public_status(user_id: int) -> dict:
    cfg = resolve_ai(user_id)
    row = None
    try:
        row = sb_select_one("mary_user_ai", {"user_id": f"eq.{int(user_id)}"})
    except Exception:
        pass
    return {
        "enabled": bool(cfg.get("enabled")),
        "source": cfg.get("source"),
        "has_own": bool(row and (row.get("api_key") or "").strip()),
        "global_available": bool(LLM_API_KEY),
        "model": cfg.get("model") or LLM_MODEL,
    }


def validate_api_key(key: str) -> bool:
    key = (key or "").strip()
    return 8 <= len(key) <= 200 and not any(ch.isspace() for ch in key)


def save_user_key(user_id: int, key: str) -> bool:
    # shortcut: user keys are stored server-side in Supabase (service role only); upgrade to KMS/app-level encryption for multi-tenant production.
    key = (key or "").strip()
    if not validate_api_key(key):
        return False
    sb_upsert(
        "mary_user_ai",
        {
            "user_id": int(user_id),
            "api_key": key,
            "enabled": True,
            "model": LLM_MODEL,
            "updated_at": utc_iso(),
        },
        "user_id",
    )
    return True


def set_ai_enabled(user_id: int, enabled: bool) -> None:
    sb_upsert(
        "mary_user_ai",
        {"user_id": int(user_id), "enabled": bool(enabled), "updated_at": utc_iso()},
        "user_id",
    )


def clear_user_key(user_id: int) -> None:
    sb_delete("mary_user_ai", {"user_id": f"eq.{int(user_id)}"})


def call_llm(
    cfg: dict,
    system: str,
    user: str,
    timeout: float = 5.0,
    temperature: float = 0.2,
    max_tokens: int = 600,
) -> str | None:
    if not cfg or not cfg.get("enabled") or not cfg.get("key"):
        return None
    started = time.monotonic()
    try:
        r = HTTP.post(
            f"{cfg['base_url'].rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {cfg['key']}",
                "Content-Type": "application/json",
            },
            json={
                "model": cfg.get("model") or LLM_MODEL,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            },
            timeout=timeout,
        )
        latency = int((time.monotonic() - started) * 1000)
        if r.status_code >= 400:
            log_event("ai_error", status=r.status_code, latency_ms=latency, body=r.text[:200])
            return None
        data = r.json()
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        content = (content or "").strip()
        log_event("ai_call", latency_ms=latency, source=cfg.get("source"), model=cfg.get("model"))
        return content or None
    except Exception as exc:
        log_event("ai_exception", error=str(exc), source=cfg.get("source"))
        return None


def extract_json(text: str | None):
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except Exception:
        return None


def ai_classify(cfg: dict, text: str) -> dict | None:
    if not cfg or not cfg.get("enabled"):
        return None
    system = (
        "You classify one Telegram group message from a 7-day English practice challenge for Vietnamese learners. "
        "Be conservative and evidence-based. Ignore emoji, bare thanks, generic cheers, questions without practice. "
        "A practice report must describe something the learner actually did (not only a future plan). "
        "Return ONLY valid JSON with boolean keys: practice, mentioned, discovery, reflection, helping, "
        "overcoming, comfort_zone, effort, and number confidence 0..1. "
        "practice=concrete completed practice; mentioned=mentions practice/topic without confirmation; "
        "discovery=concrete useful insight applicable next time; reflection=why something was hard or what changed; "
        "helping=concrete suggestion/example/encouragement for another student; "
        "overcoming=tried despite fear/shyness; comfort_zone=tried English in an unfamiliar situation; "
        "effort=notable extra effort or multiple clear practice attempts."
    )
    content = call_llm(cfg, system, text[:2500], timeout=5.0, max_tokens=220)
    data = extract_json(content)
    if not isinstance(data, dict):
        return None
    out = {"confidence": float(data.get("confidence", 0.6) or 0.6)}
    for key in ("practice", "mentioned", "discovery", "reflection", "helping", "overcoming", "comfort_zone", "effort"):
        out[key] = bool(data.get(key))
    return out


def ai_summarize(cfg: dict, title: str, lines: list[str], lang: str) -> str | None:
    if not cfg or not cfg.get("enabled"):
        return None
    system = (
        f"Bạn là trợ lý của giáo viên lớp Tự Học Lab. Tóm tắt ngắn gọn bằng {LANG_NAMES.get(lang, 'Vietnamese')}, "
        "thân thiện, dễ đọc. Nêu ý chính, câu hỏi/vướng mắc, việc cần làm. Không bịa thông tin, không chép nguyên văn dài dòng."
    )
    transcript = "\n".join(lines)[:7000]
    content = call_llm(cfg, system, f"Lớp: {title}\nTin nhắn mới:\n{transcript}", timeout=6.0, max_tokens=500)
    return content[:3500] if content else None


def ai_next_steps_batch(cfg: dict, items: list[dict], lang: str) -> dict[str, str]:
    if not cfg or not cfg.get("enabled") or not items:
        return {}
    system = (
        f"Bạn là Little Mary, trợ lý của thử thách 7 ngày Tự Học Lab. Trả lời bằng {LANG_NAMES.get(lang, 'Vietnamese')}. "
        "Với mỗi học viên, viết đúng MỘT câu hỏi hoặc gợi ý bước tiếp theo ngắn gọn (tối đa 160 ký tự), "
        "dựa trên trạng thái, điểm, nút thắt và trích đoạn chia sẻ của chính họ. Không nhắc tên học viên khác. "
        'Chỉ trả về JSON object dạng {"<user_id>": "<câu gợi ý>"}.'
    )
    payload = [
        {
            "user_id": str(it["user_id"]),
            "status": it.get("status"),
            "day": it.get("day"),
            "bottleneck": it.get("bottleneck"),
            "points_today": it.get("points_today", 0),
            "evidence": (it.get("evidence") or "")[:200],
        }
        for it in items[:40]
    ]
    content = call_llm(cfg, system, json.dumps(payload, ensure_ascii=False), timeout=6.0, max_tokens=800)
    data = extract_json(content)
    if not isinstance(data, dict):
        return {}
    result = {}
    for key, value in data.items():
        if isinstance(value, str) and value.strip():
            result[str(key)] = value.strip()[:200]
    return result


def ai_assistant_reply(cfg: dict, user_text: str, context: str, lang: str) -> str | None:
    if not cfg or not cfg.get("enabled"):
        return None
    system = (
        f"Bạn là Little Mary+, trợ lý dễ thương của bot Telegram thử thách 7 ngày Tự Học Lab. "
        f"Trả lời ngắn gọn (tối đa 6 dòng), ấm áp, chính xác, bằng {LANG_NAMES.get(lang, 'Vietnamese')}. "
        "Quy tắc bất biến: bot không tự đăng hay trả lời trong nhóm; học viên báo cáo thực hành trên nhóm; "
        "điểm +5 đúng hạn, +4 trễ (thay vì +5), +3 phát hiện hữu ích, +2 suy ngẫm, +2 giúp người khác; "
        "tối đa thực hành đúng hạn 35 điểm; chốt ngày 23:45 nhắc và 23:59 chốt (GMT+7); Ngày 7 kết thúc lúc 23:59. "
        "Không bịa thêm điểm thưởng hay tính năng. Nếu không chắc, hướng dẫn người dùng bấm /start hoặc /menu. "
        "Không bao giờ yêu cầu hoặc tiết lộ API key."
    )
    content = call_llm(cfg, system, f"Bối cảnh: {context}\n\nNgười dùng: {user_text}", timeout=5.0, max_tokens=350)
    return content[:1500] if content else None
