import json
import logging
import queue
import re
import threading
from typing import Any
from core import app_config

log = logging.getLogger("GmailAssistant")

# Ordered with the fastest reliable pure-HTTP model first (no Chrome/nodriver launch).
FALLBACK_MODELS: list[tuple[str, str | None]] = [
    ("gpt-4", "Yqcloud"),
    ("gpt-4o-mini", "Yqcloud"),
    ("gemini-3.8-flash", None),
    ("gemini-3.5-flash-lite", None),
    ("gemini-3.7-flash", None),
    ("gemini-3.5-flash", None),
    ("gemini-auto", None),
    ("gemini-3.6-flash", None),
    ("mistral-small-3.1-24b", None),
    ("gpt-oss-120b", None),
]

_INVALID_MARKERS = (
    "sign up and repeat",
    "cake credits",
    "bake proof-of-work",
    "paid_model_auth_required",
    "error 40",
    "error 50",
    "unauthorized",
    "rate limit",
    "<!doctype html",
    "<html",
)

_BROWSER_GUARD_APPLIED = False
_GUARD_LOCK = threading.Lock()
_CLIENT_LOCK = threading.Lock()
_cached_client: Any = None
_preferred_model: tuple[str, str | None] | None = None


def _get_client() -> Any:
    """Import and cache g4f.client.Client once with browser launches disabled."""
    global _cached_client
    if _cached_client is not None:
        return _cached_client
    with _CLIENT_LOCK:
        if _cached_client is not None:
            return _cached_client
        from g4f.client import Client

        _disable_browser_launches()
        _cached_client = Client()
        return _cached_client


def warmup_async() -> None:
    """Pre-load the AI client on a background thread so the first click responds quickly."""
    threading.Thread(target=_get_client, daemon=True).start()


def _disable_browser_launches() -> None:
    """Prevent g4f from ever opening Chrome/nodriver windows."""
    global _BROWSER_GUARD_APPLIED
    with _GUARD_LOCK:
        if _BROWSER_GUARD_APPLIED:
            return
        _BROWSER_GUARD_APPLIED = True

        def _blocked(*_args, **_kwargs):
            raise RuntimeError("Browser-based provider disabled")

        try:
            import g4f.requests as g4f_req

            if hasattr(g4f_req, "get_nodriver"):
                setattr(g4f_req, "get_nodriver", _blocked)
            if hasattr(g4f_req, "get_nodriver_session"):
                setattr(g4f_req, "get_nodriver_session", _blocked)
        except Exception:
            pass

        try:
            import g4f.cookies as g4f_cookies

            if hasattr(g4f_cookies, "has_browser"):
                setattr(g4f_cookies, "has_browser", False)
        except Exception:
            pass


def _is_valid_response(text: Any) -> bool:
    if not isinstance(text, str):
        return False
    cleaned = text.strip()
    if len(cleaned) < 12:
        return False
    lower = cleaned.lower()
    return not any(marker in lower for marker in _INVALID_MARKERS)


def _call_single_model(model: str, provider: str | None, messages: list[dict[str, str]], timeout: int) -> Any:
    # Load g4f outside the HTTP request timeout so cold module import never triggers a false timeout.
    client = _get_client()
    result_q: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)

    def worker():
        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "timeout": timeout,
            }
            if provider:
                kwargs["provider"] = provider
            response = client.chat.completions.create(**kwargs)
            result_q.put((True, response.choices[0].message.content))
        except Exception as exc:
            result_q.put((False, exc))

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    try:
        ok, payload = result_q.get(timeout=timeout)
    except queue.Empty as exc:
        raise TimeoutError(f"Timed out after {timeout}s") from exc

    if not ok:
        raise payload
    return payload


def _ask_with_fallback(messages: list[dict[str, str]], timeout: int = 12) -> str | None:
    global _preferred_model
    candidates = list(FALLBACK_MODELS)
    if _preferred_model and _preferred_model in candidates:
        candidates.remove(_preferred_model)
        candidates.insert(0, _preferred_model)

    for model, provider in candidates:
        label = f"{model}@{provider}" if provider else model
        try:
            content = _call_single_model(model, provider, messages, timeout)
            if _is_valid_response(content):
                _preferred_model = (model, provider)
                log.info(f"[AI] Answered via {label}")
                return str(content).strip()
            log.warning(f"[AI] Rejected invalid response from {label}: {str(content)[:80]}")
        except Exception as e:
            log.warning(f"[AI] {label} failed: {e}")
    return None


def _build_spoken_prompt() -> str:
    cfg = app_config.load_config()
    assistant = str(cfg.get("assistant_name") or "J.A.R.V.I.S.").strip()
    user_title = str(cfg.get("user_title") or "Sir").strip()
    return (
        f"You are {assistant}, a professional AI assistant.\n"
        f"Always address the user respectfully as '{user_title}'.\n"
        "Keep responses clear, polite, and natural for Text-to-Speech.\n"
        "Output only the exact spoken text. Do not include markdown, asterisks, emojis, or intro filler."
    )


def summarize_email(sender: str, subject: str, body: str) -> str:
    cfg = app_config.load_config()
    user_title = str(cfg.get("user_title") or "Sir").strip()
    prompt = (
        f"Give a concise 2-3 sentence summary of this email for {user_title}. "
        "Mention who sent it, the main topic, and any action items.\n\n"
        f"From: {sender}\n"
        f"Subject: {subject}\n"
        f"Body:\n{body[:3000]}"
    )
    reply = _ask_with_fallback([
        {"role": "system", "content": _build_spoken_prompt()},
        {"role": "user", "content": prompt},
    ])
    if reply:
        return reply
    return f"{user_title}, you have a new email from {sender} regarding {subject}. I couldn't generate a summary right now."


def detail_email(sender: str, subject: str, body: str) -> str:
    cfg = app_config.load_config()
    user_title = str(cfg.get("user_title") or "Sir").strip()
    prompt = (
        f"Provide a thorough reading and breakdown of this email for {user_title}. "
        "Cover key points, deadlines, action items, and context.\n\n"
        f"From: {sender}\n"
        f"Subject: {subject}\n"
        f"Body:\n{body[:3500]}"
    )
    reply = _ask_with_fallback([
        {"role": "system", "content": _build_spoken_prompt()},
        {"role": "user", "content": prompt},
    ])
    if reply:
        return reply
    return f"{user_title}, you have a new email from {sender} regarding {subject}. Full analysis is unavailable right now."


def generate_reminder() -> str:
    cfg = app_config.load_config()
    user_title = str(cfg.get("user_title") or "Sir").strip()
    prompt = (
        f"Write a short reminder telling {user_title} that an unread email is waiting. "
        "Do NOT mention sender, subject, or content."
    )
    reply = _ask_with_fallback([
        {"role": "system", "content": _build_spoken_prompt()},
        {"role": "user", "content": prompt},
    ])
    if reply:
        return reply
    return f"{user_title}, a new email has arrived and is waiting for your attention."


def summarize_for_reader(sender: str, subject: str, body: str) -> str:
    prompt = (
        "Summarize this email clearly in plain text.\n"
        "Include:\n"
        "- Summary (1-2 sentences)\n"
        "- Key Points / Action Items (bullet points using '-')\n"
        "- Any Deadlines or Requests\n\n"
        f"From: {sender}\n"
        f"Subject: {subject}\n"
        f"Body:\n{body[:4500]}"
    )
    reply = _ask_with_fallback([
        {"role": "system", "content": "You summarize emails accurately and concisely in clean plain text."},
        {"role": "user", "content": prompt},
    ])
    if reply:
        return reply
    return f"Could not generate AI summary right now.\n\nFrom: {sender}\nSubject: {subject}"


def draft_email_with_ai(
    instruction: str,
    tone: str = "Professional",
    reply_context: dict[str, str] | None = None,
    existing_subject: str = "",
    existing_body: str = "",
) -> dict[str, str]:
    context_block = ""
    if reply_context:
        context_block = (
            "\nOriginal email being replied to:\n"
            f"From: {reply_context.get('sender', '')}\n"
            f"Subject: {reply_context.get('subject', '')}\n"
            f"Body:\n{reply_context.get('body', '')[:2500]}\n"
        )
    draft_block = ""
    if existing_body.strip():
        draft_block = f"\nCurrent draft to improve/incorporate:\nSubject: {existing_subject}\nBody:\n{existing_body[:2000]}\n"

    prompt = (
        f"Write an email in a {tone} tone based on this request:\n{instruction}\n"
        f"{context_block}{draft_block}\n"
        "Return ONLY valid JSON with two keys: \"subject\" and \"body\". "
        "Do not wrap in markdown fences."
    )
    reply = _ask_with_fallback([
        {"role": "system", "content": "You are an email writing assistant. Always output valid JSON with keys 'subject' and 'body'."},
        {"role": "user", "content": prompt},
    ])
    if not reply:
        raise RuntimeError("AI writer models are currently unavailable. Please try again.")

    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip(), flags=re.IGNORECASE | re.MULTILINE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    candidate = match.group(0) if match else cleaned
    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict) and ("body" in parsed or "subject" in parsed):
            return {
                "subject": str(parsed.get("subject") or existing_subject).strip(),
                "body": str(parsed.get("body") or "").strip(),
            }
    except Exception:
        pass

    return {
        "subject": existing_subject.strip() or "Follow-up",
        "body": reply.strip(),
    }
