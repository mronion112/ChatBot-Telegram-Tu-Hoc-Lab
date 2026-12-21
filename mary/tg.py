from .core import HTTP, TG_API, chunk_text, log_event

TG_TIMEOUT = 12


def tg_call(method: str, payload: dict, timeout: int = TG_TIMEOUT) -> dict | None:
    from .core import TG_API as _tg_api

    if not _tg_api or _tg_api.endswith("/bot"):
        log_event("telegram_token_missing", method=method,
                  hint="TELEGRAM_BOT_TOKEN trong env Vercel dang rong hoac chua redeploy")
        return None
    try:
        r = HTTP.post(f"{_tg_api}/{method}", json=payload, timeout=timeout)
        data = r.json()
        if not data.get("ok"):
            desc = str(data.get("description", ""))
            if "message is not modified" not in desc:
                log_event("telegram_error", method=method, http_status=r.status_code,
                          description=desc[:300])
            return None
        return data.get("result")
    except Exception as exc:
        log_event("telegram_exception", method=method, error=str(exc))
        return None


def btn(text: str, data: str) -> dict:
    return {"text": text, "callback_data": data}


def url_btn(text: str, url: str) -> dict:
    return {"text": text, "url": url}


def send_msg(
    chat_id: int,
    text: str,
    keyboard: list | None = None,
    parse_mode: str | None = None,
    disable_notification: bool = False,
) -> dict | None:
    chunks = chunk_text(text or "", 3900)
    last_result = None
    for idx, part in enumerate(chunks):
        payload = {
            "chat_id": chat_id,
            "text": part,
            "disable_web_page_preview": True,
        }
        if disable_notification:
            payload["disable_notification"] = True
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if keyboard and idx == len(chunks) - 1:
            payload["reply_markup"] = {"inline_keyboard": keyboard}
        last_result = tg_call("sendMessage", payload) or last_result
    return last_result


def edit_msg(chat_id: int, message_id: int, text: str, keyboard: list | None = None) -> bool:
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": (text or "")[:4000],
        "disable_web_page_preview": True,
    }
    if keyboard:
        payload["reply_markup"] = {"inline_keyboard": keyboard}
    return tg_call("editMessageText", payload) is not None


def answer_cb(cb_id: str, text: str | None = None, alert: bool = False) -> None:
    payload = {"callback_query_id": cb_id, "show_alert": alert}
    if text:
        payload["text"] = text[:200]
    tg_call("answerCallbackQuery", payload)


def delete_msg(chat_id: int, message_id: int) -> None:
    tg_call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})


def chat_action(chat_id: int, action: str = "typing") -> None:
    tg_call("sendChatAction", {"chat_id": chat_id, "action": action})


def send_pending(chat_id: int, text: str) -> int | None:
    """Gui tin 'dang xu ly' nhanh; tra message_id de xoa sau khi xong."""
    chat_action(chat_id, "typing")
    res = tg_call("sendMessage", {"chat_id": chat_id, "text": text})
    if isinstance(res, dict):
        return res.get("message_id")
    return None


def get_chat(chat_id: int) -> dict | None:
    return tg_call("getChat", {"chat_id": chat_id})
