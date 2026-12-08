import logging
from typing import Any
from g4f.client import Client
import config_manager

log = logging.getLogger("GmailAssistant")

# Ordered from fastest/most reliable free models observed in live testing.
FALLBACK_MODELS: list[tuple[str, str | None]] = [
    ("gemini-3.8-flash", None),
    ("gemini-3.7-flash", None),
    ("gpt-4o-mini", "Yqcloud"),
    ("gemini-3.5-flash", None),
    ("gemini-3.5-flash-lite", None),
    ("gemini-auto", None),
    ("gemini-3.6-flash", None),
    ("gemini-3.1-flash-lite", None),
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


def _is_valid_response(text: Any) -> bool:
    if not isinstance(text, str):
        return False
    cleaned = text.strip()
    if len(cleaned) < 12:
        return False
    lower = cleaned.lower()
    return not any(marker in lower for marker in _INVALID_MARKERS)


def _ask_with_fallback(messages: list[dict[str, str]], timeout: int = 20) -> str | None:
    client = Client()
    for model, provider in FALLBACK_MODELS:
        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "timeout": timeout,
            }
            if provider:
                kwargs["provider"] = provider
            response = client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content
            if _is_valid_response(content):
                label = f"{model}@{provider}" if provider else model
                log.info(f"[AI] Answered via {label}")
                return str(content).strip()
            log.warning(f"[AI] Rejected invalid response from {model}: {str(content)[:80]}")
        except Exception as e:
            label = f"{model}@{provider}" if provider else model
            log.warning(f"[AI] {label} failed: {e}")
    return None


def _build_system_prompt():
    cfg = config_manager.load_config()
    assistant = str(cfg.get("assistant_name") or "J.A.R.V.I.S.").strip()
    user_title = str(cfg.get("user_title") or "Sir").strip()
    return (
        f"You are {assistant}, a professional AI assistant.\n"
        f"Always address the user respectfully as '{user_title}'.\n"
        "Keep responses clear, polite, and natural for Text-to-Speech.\n"
        "Output only the exact spoken text. Do not include markdown, asterisks, emojis, or intro filler."
    )


def summarize_email(sender, subject, body):
    cfg = config_manager.load_config()
    user_title = str(cfg.get("user_title") or "Sir").strip()
    prompt = (
        f"Give a concise 2-3 sentence summary of this email for {user_title}. "
        "Mention who sent it, the main topic, and any action items.\n\n"
        f"From: {sender}\n"
        f"Subject: {subject}\n"
        f"Body:\n{body}"
    )
    reply = _ask_with_fallback([
        {"role": "system", "content": _build_system_prompt()},
        {"role": "user", "content": prompt},
    ])
    if reply:
        return reply
    return f"{user_title}, you have a new email from {sender} regarding {subject}. I couldn't generate a summary right now."


def detail_email(sender, subject, body):
    cfg = config_manager.load_config()
    user_title = str(cfg.get("user_title") or "Sir").strip()
    prompt = (
        f"Provide a thorough reading and breakdown of this email for {user_title}. "
        "Cover key points, deadlines, action items, and context.\n\n"
        f"From: {sender}\n"
        f"Subject: {subject}\n"
        f"Body:\n{body}"
    )
    reply = _ask_with_fallback([
        {"role": "system", "content": _build_system_prompt()},
        {"role": "user", "content": prompt},
    ])
    if reply:
        return reply
    return f"{user_title}, you have a new email from {sender} regarding {subject}. Full analysis is unavailable right now."


def generate_reminder():
    cfg = config_manager.load_config()
    user_title = str(cfg.get("user_title") or "Sir").strip()
    prompt = (
        f"Write a short reminder telling {user_title} that an unread email is waiting. "
        "Do NOT mention sender, subject, or content."
    )
    reply = _ask_with_fallback([
        {"role": "system", "content": _build_system_prompt()},
        {"role": "user", "content": prompt},
    ])
    if reply:
        return reply
    return f"{user_title}, a new email has arrived and is waiting for your attention."
