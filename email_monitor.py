import html
import re
from imap_tools import MailBox, MailMessageFlags
import config_manager

GMAIL_USER = "your_email@gmail.com"
GMAIL_PASS = "xxxx xxxx xxxx xxxx"
IMAP_SERVER = "imap.gmail.com"


_PLACEHOLDER_USERS = {"", "your_email@gmail.com", "yourname@gmail.com"}
_PLACEHOLDER_PASSES = {"", "xxxx xxxx xxxx xxxx", "your_app_password"}


def get_credentials():
    cfg = config_manager.load_config()
    user = str(cfg.get("gmail_user") or "").strip()
    pw = str(cfg.get("gmail_pass") or "").strip()
    server = str(cfg.get("imap_server") or IMAP_SERVER).strip()

    if not user and GMAIL_USER not in _PLACEHOLDER_USERS:
        user = GMAIL_USER
    if not pw and GMAIL_PASS not in _PLACEHOLDER_PASSES:
        pw = GMAIL_PASS
    return user, pw, server


def is_configured():
    user, pw, _ = get_credentials()
    return bool(user and pw)


def _strip_html(raw_html):
    if not raw_html:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def get_unread_emails():
    user, pw, server = get_credentials()
    if not user or not pw:
        return []

    try:
        with MailBox(server).login(user, pw) as mailbox:
            emails = []
            for msg in mailbox.fetch(
                'UNSEEN X-GM-RAW "category:primary"',
                limit=50,
                reverse=True,
                mark_seen=False,
            ):
                body = msg.text if msg.text else _strip_html(msg.html)
                emails.append({
                    "uid": msg.uid,
                    "sender": msg.from_,
                    "subject": msg.subject or "(No Subject)",
                    "body": body or "(Empty body)",
                    "date": str(msg.date),
                })
            return emails
    except Exception as e:
        print(f"[EmailMonitor] Error fetching emails: {e}")
        raise


def mark_as_seen(uid):
    user, pw, server = get_credentials()
    if not user or not pw:
        return
    try:
        with MailBox(server).login(user, pw) as mailbox:
            mailbox.flag(str(uid), MailMessageFlags.SEEN, True)
    except Exception as e:
        print(f"[EmailMonitor] Error marking email {uid} as seen: {e}")


if __name__ == "__main__":
    emails = get_unread_emails()
    for e in emails:
        print(f"From: {e['sender']} | Subject: {e['subject']}")
    print(f"Total unread: {len(emails)}")
