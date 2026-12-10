import csv
from email.message import EmailMessage
import html
import mimetypes
from pathlib import Path
import re
import shutil
import smtplib
import threading
from typing import Any
from imap_tools import AND, MailBox, MailMessageFlags
from core import app_config, mail_cache

_CRED_SEED_LOCK = threading.Lock()

GMAIL_USER = "your_email@gmail.com"
GMAIL_PASS = "xxxx xxxx xxxx xxxx"
IMAP_SERVER = "imap.gmail.com"
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

_PLACEHOLDER_USERS = {"", "your_email@gmail.com", "yourname@gmail.com"}
_PLACEHOLDER_PASSES = {"", "xxxx xxxx xxxx xxxx", "your_app_password"}

FOLDER_LIST = [
    "Primary",
    "Promotions",
    "Social",
    "Updates",
    "Inbox (All)",
    "Starred",
    "Sent",
    "Drafts",
    "All Mail",
    "Spam",
    "Trash",
]

_DEFAULT_GMAIL_FOLDERS = {
    "Primary": "INBOX",
    "Promotions": "INBOX",
    "Social": "INBOX",
    "Updates": "INBOX",
    "Inbox (All)": "INBOX",
    "Starred": "[Gmail]/Starred",
    "Sent": "[Gmail]/Sent Mail",
    "Drafts": "[Gmail]/Drafts",
    "All Mail": "[Gmail]/All Mail",
    "Spam": "[Gmail]/Spam",
    "Trash": "[Gmail]/Trash",
}

_SPECIAL_USE_FLAG_MAP = {
    "Starred": "\\Flagged",
    "Sent": "\\Sent",
    "Drafts": "\\Drafts",
    "All Mail": "\\All",
    "Spam": "\\Junk",
    "Trash": "\\Trash",
}

_CATEGORY_RAW = {
    "Primary": "category:primary",
    "Promotions": "category:promotions",
    "Social": "category:social",
    "Updates": "category:updates",
}


def get_credentials() -> tuple[str, str, str]:
    with _CRED_SEED_LOCK:
        raw = app_config.load_raw_config()
        cfg = app_config.load_config()
        user = str(cfg.get("gmail_user") or "").strip()
        pw = str(cfg.get("gmail_pass") or "").strip()
        server = str(cfg.get("imap_server") or IMAP_SERVER).strip()

        configured_flag = bool(raw.get("credentials_configured"))
        if not configured_flag:
            changed = False
            if not user and GMAIL_USER not in _PLACEHOLDER_USERS:
                user = GMAIL_USER
                changed = True
            if not pw and GMAIL_PASS not in _PLACEHOLDER_PASSES:
                pw = GMAIL_PASS
                changed = True
            if changed:
                app_config.save_config({
                    "gmail_user": user,
                    "gmail_pass": pw,
                    "imap_server": server or IMAP_SERVER,
                    "credentials_configured": True,
                })
        return user, pw, server


def is_configured() -> bool:
    user, pw, _ = get_credentials()
    return bool(user and pw)


def _strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = re.sub(r"<style[^>]*>.*?</style>", " ", raw_html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<script[^>]*>.*?</script>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</p>|</div>|</tr>|</li>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _resolve_imap_folder(mailbox: MailBox, folder_label: str) -> str:
    special_flag = _SPECIAL_USE_FLAG_MAP.get(folder_label)
    if special_flag:
        try:
            for info in mailbox.folder.list():
                if special_flag in (info.flags or ()):
                    return info.name
        except Exception:
            pass
    if folder_label in _DEFAULT_GMAIL_FOLDERS:
        return _DEFAULT_GMAIL_FOLDERS[folder_label]
    return folder_label


def get_cached_custom_labels() -> list[str]:
    user, _, _ = get_credentials()
    if not user:
        return []
    return mail_cache.get_cached_labels(user)


def list_custom_labels() -> list[str]:
    user, pw, server = get_credentials()
    if not user or not pw:
        return []
    labels: list[str] = []
    with MailBox(server).login(user, pw) as mailbox:
        for info in mailbox.folder.list():
            flags = {f.lower() for f in (info.flags or ())}
            name = info.name
            if "\\noselect" in flags:
                continue
            if name.upper() == "INBOX" or name.startswith("[Gmail]"):
                continue
            labels.append(name)
    sorted_labels = sorted(labels, key=str.lower)
    mail_cache.save_cached_labels(user, sorted_labels)
    return sorted_labels


def _build_criteria(folder_label: str, search_query: str = "") -> str:
    cat = _CATEGORY_RAW.get(folder_label)
    q = search_query.strip().replace('"', "")
    if cat and q:
        return f'X-GM-RAW "{cat} {q}"'
    if cat:
        return f'X-GM-RAW "{cat}"'
    if q:
        return f'X-GM-RAW "{q}"'
    return "ALL"


def _normalize_filename(filename: str, content_type: str, idx: int) -> str:
    name = (filename or "").strip()
    ext = Path(name).suffix if name else ""
    if not ext and content_type:
        guessed = mimetypes.guess_extension(content_type.split(";")[0].strip()) or ""
        if guessed == ".jpe":
            guessed = ".jpg"
        ext = guessed
    if not name:
        return f"attachment_{idx + 1}{ext}"
    if ext and not Path(name).suffix:
        return f"{name}{ext}"
    return name


def _parse_message(account: str, folder_label: str, msg: Any) -> dict[str, Any]:
    body = msg.text if msg.text else _strip_html(msg.html)
    atts: list[dict[str, Any]] = []
    inline_cids: dict[str, str] = {}

    for idx, att in enumerate(msg.attachments):
        ctype = (att.content_type or "application/octet-stream").lower()
        fname = _normalize_filename(att.filename or "", ctype, idx)
        cid = (att.content_id or "").strip("<> ").strip()
        disp = (att.content_disposition or "").lower()

        # Save inline images locally so formatted body displays them in place
        if cid or (disp == "inline" and ctype.startswith("image/")):
            ext = Path(fname).suffix or mimetypes.guess_extension(ctype) or ".png"
            key = cid or fname or f"inline_{idx}"
            saved_path = mail_cache.save_inline_asset(account, str(msg.uid), key, att.payload, ext=ext)
            if cid:
                inline_cids[cid] = saved_path
                inline_cids[cid.lower()] = saved_path
            if fname:
                inline_cids[fname] = saved_path

        # Only hide pure inline cid images if they have no regular attachment disposition, or keep downloadable files
        if disp != "inline" or not cid:
            atts.append({
                "index": idx,
                "filename": fname,
                "size": att.size,
                "content_type": ctype,
            })

    msg_id_hdr = msg.headers.get("message-id", ())
    msg_id = msg_id_hdr[0] if msg_id_hdr else ""
    return {
        "uid": str(msg.uid),
        "folder": folder_label,
        "sender": msg.from_ or "",
        "to": ", ".join(msg.to or ()),
        "cc": ", ".join(msg.cc or ()),
        "reply_to": ", ".join(msg.reply_to or ()),
        "subject": msg.subject or "(No Subject)",
        "body": body or "(Empty body)",
        "html": msg.html or "",
        "date": msg.date.strftime("%Y-%m-%d %H:%M") if msg.date else "",
        "is_read": MailMessageFlags.SEEN in msg.flags,
        "is_starred": MailMessageFlags.FLAGGED in msg.flags,
        "attachments": atts,
        "inline_cids": inline_cids,
        "message_id": msg_id,
    }


def get_unread_emails() -> list[dict[str, Any]]:
    user, pw, server = get_credentials()
    if not user or not pw:
        return []

    with MailBox(server).login(user, pw) as mailbox:
        emails = []
        for msg in mailbox.fetch(
            'UNSEEN X-GM-RAW "category:primary"',
            limit=50,
            reverse=True,
            mark_seen=False,
            bulk=20,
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


def get_cached_folder_emails(folder_label: str = "Primary", search_query: str = "", limit: int = 40) -> list[dict[str, Any]]:
    user, _, _ = get_credentials()
    if not user:
        return []
    return mail_cache.get_cached_emails(user, folder_label, limit=limit, search_query=search_query)


def sync_folder_emails(
    folder_label: str = "Primary",
    search_query: str = "",
    limit: int = 40,
) -> tuple[list[dict[str, Any]], int]:
    """Delta-sync folder with Gmail IMAP. Only fetches UIDs not already in local cache."""
    user, pw, server = get_credentials()
    if not user or not pw:
        raise RuntimeError("Gmail credentials are not configured.")

    with MailBox(server).login(user, pw) as mailbox:
        imap_folder = _resolve_imap_folder(mailbox, folder_label)
        mailbox.folder.set(imap_folder)

        if search_query.strip():
            criteria = _build_criteria(folder_label, search_query)
            try:
                msgs = list(mailbox.fetch(criteria, limit=limit, reverse=True, mark_seen=False, bulk=20))
            except Exception:
                q = search_query.strip()
                msgs = list(mailbox.fetch(AND(text=q), limit=limit, reverse=True, mark_seen=False, bulk=20))
            parsed = [_parse_message(user, folder_label, msg) for msg in msgs]
            mail_cache.upsert_emails(user, folder_label, parsed)
            return parsed, len(parsed)

        criteria = _build_criteria(folder_label)
        try:
            all_uids = mailbox.uids(criteria)
        except Exception:
            all_uids = mailbox.uids("ALL")

        target_uids = list(reversed(all_uids))[:limit]
        cached_uids = mail_cache.get_cached_uids(user, folder_label)
        missing_uids = [u for u in target_uids if u not in cached_uids]

        if missing_uids:
            # Fetch only new / missing messages in chunks
            new_items: list[dict[str, Any]] = []
            for start in range(0, len(missing_uids), 25):
                batch = missing_uids[start:start + 25]
                for msg in mailbox.fetch(AND(uid=batch), reverse=True, mark_seen=False, bulk=20):
                    new_items.append(_parse_message(user, folder_label, msg))
            mail_cache.upsert_emails(user, folder_label, new_items)

        try:
            unseen_uids = set(mailbox.uids("UNSEEN"))
            starred_uids = set(mailbox.uids("FLAGGED"))
            mail_cache.sync_folder_flags(user, folder_label, set(all_uids), unseen_uids, starred_uids)
        except Exception:
            pass

        return mail_cache.get_cached_emails(user, folder_label, limit=limit), len(missing_uids)


def fetch_emails(
    folder_label: str = "Primary",
    search_query: str = "",
    limit: int = 40,
    offset: int = 0,
) -> list[dict[str, Any]]:
    items, _ = sync_folder_emails(folder_label=folder_label, search_query=search_query, limit=limit + offset)
    return items[offset:offset + limit] if offset else items


def fetch_attachment_to_cache(
    folder_label: str,
    uid: str,
    att_index: int,
    filename: str,
    content_type: str = "",
) -> Path:
    user, pw, server = get_credentials()
    if not user or not pw:
        raise RuntimeError("Gmail credentials are not configured.")

    norm_name = _normalize_filename(filename, content_type, att_index)
    cached_path = mail_cache.get_cached_attachment_path(user, uid, att_index, norm_name)
    if cached_path.exists() and cached_path.stat().st_size > 0:
        return cached_path

    with MailBox(server).login(user, pw) as mailbox:
        mailbox.folder.set(_resolve_imap_folder(mailbox, folder_label))
        for msg in mailbox.fetch(AND(uid=uid), mark_seen=False):
            if 0 <= att_index < len(msg.attachments):
                cached_path.write_bytes(msg.attachments[att_index].payload)
                return cached_path
    raise FileNotFoundError("Attachment could not be found on server.")


def download_attachment(
    folder_label: str,
    uid: str,
    att_index: int,
    save_path: str,
    filename: str = "",
    content_type: str = "",
) -> Path:
    cached = fetch_attachment_to_cache(folder_label, uid, att_index, filename or Path(save_path).name, content_type)
    dest = Path(save_path)
    if not dest.suffix and cached.suffix:
        dest = dest.with_suffix(cached.suffix)
    shutil.copy2(cached, dest)
    return dest


def set_read_status(folder_label: str, uids: list[str], read: bool = True) -> None:
    if not uids:
        return
    user, pw, server = get_credentials()
    mail_cache.update_flags_local(user, folder_label, uids, is_read=read)
    with MailBox(server).login(user, pw) as mailbox:
        mailbox.folder.set(_resolve_imap_folder(mailbox, folder_label))
        mailbox.flag(uids, MailMessageFlags.SEEN, read)


def set_star_status(folder_label: str, uids: list[str], starred: bool = True) -> None:
    if not uids:
        return
    user, pw, server = get_credentials()
    mail_cache.update_flags_local(user, folder_label, uids, is_starred=starred)
    with MailBox(server).login(user, pw) as mailbox:
        mailbox.folder.set(_resolve_imap_folder(mailbox, folder_label))
        mailbox.flag(uids, MailMessageFlags.FLAGGED, starred)


def archive_emails(folder_label: str, uids: list[str]) -> None:
    if not uids:
        return
    user, pw, server = get_credentials()
    mail_cache.remove_uids_local(user, folder_label, uids)
    with MailBox(server).login(user, pw) as mailbox:
        mailbox.folder.set(_resolve_imap_folder(mailbox, folder_label))
        all_mail = _resolve_imap_folder(mailbox, "All Mail")
        mailbox.move(uids, all_mail)


def move_to_spam(folder_label: str, uids: list[str]) -> None:
    if not uids:
        return
    user, pw, server = get_credentials()
    mail_cache.remove_uids_local(user, folder_label, uids)
    with MailBox(server).login(user, pw) as mailbox:
        mailbox.folder.set(_resolve_imap_folder(mailbox, folder_label))
        spam_folder = _resolve_imap_folder(mailbox, "Spam")
        mailbox.move(uids, spam_folder)


def move_to_trash(folder_label: str, uids: list[str]) -> None:
    if not uids:
        return
    user, pw, server = get_credentials()
    mail_cache.remove_uids_local(user, folder_label, uids)
    with MailBox(server).login(user, pw) as mailbox:
        mailbox.folder.set(_resolve_imap_folder(mailbox, folder_label))
        if folder_label in ("Trash", "Spam"):
            mailbox.delete(uids)
        else:
            trash_folder = _resolve_imap_folder(mailbox, "Trash")
            mailbox.move(uids, trash_folder)


def move_to_inbox(folder_label: str, uids: list[str]) -> None:
    if not uids:
        return
    user, pw, server = get_credentials()
    mail_cache.remove_uids_local(user, folder_label, uids)
    with MailBox(server).login(user, pw) as mailbox:
        mailbox.folder.set(_resolve_imap_folder(mailbox, folder_label))
        mailbox.move(uids, "INBOX")


def apply_label(folder_label: str, uids: list[str], target_label: str, move: bool = False) -> None:
    if not uids or not target_label:
        return
    user, pw, server = get_credentials()
    if move:
        mail_cache.remove_uids_local(user, folder_label, uids)
    with MailBox(server).login(user, pw) as mailbox:
        mailbox.folder.set(_resolve_imap_folder(mailbox, folder_label))
        if move:
            mailbox.move(uids, target_label)
        else:
            mailbox.copy(uids, target_label)


def mark_as_seen(uid: str) -> None:
    try:
        set_read_status("Primary", [uid], read=True)
    except Exception as e:
        print(f"[EmailMonitor] Error marking email {uid} as seen: {e}")


def _parse_addresses(raw: str | list[str] | None) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        items = raw
    else:
        items = re.split(r"[;,]", raw)
    return [addr.strip() for addr in items if addr and addr.strip()]


def _build_email_message(
    sender: str,
    to_list: list[str],
    cc_list: list[str],
    subject: str,
    body: str,
    attachments: list[str] | None = None,
    reply_to_msg_id: str | None = None,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    if to_list:
        msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg["Subject"] = subject or "(No Subject)"
    if reply_to_msg_id:
        msg["In-Reply-To"] = reply_to_msg_id
        msg["References"] = reply_to_msg_id
    msg.set_content(body or "")

    for file_str in attachments or []:
        p = Path(file_str)
        if not p.is_file():
            continue
        ctype, encoding = mimetypes.guess_type(str(p))
        if ctype is None or encoding is not None:
            ctype = "application/octet-stream"
        maintype, subtype = ctype.split("/", 1)
        msg.add_attachment(
            p.read_bytes(),
            maintype=maintype,
            subtype=subtype,
            filename=p.name,
        )
    return msg


def send_email(
    to_addrs: str | list[str],
    cc_addrs: str | list[str] | None = None,
    bcc_addrs: str | list[str] | None = None,
    subject: str = "",
    body: str = "",
    attachments: list[str] | None = None,
    reply_to_msg_id: str | None = None,
) -> None:
    user, pw, _ = get_credentials()
    if not user or not pw:
        raise RuntimeError("Gmail credentials are not configured.")

    to_list = _parse_addresses(to_addrs)
    cc_list = _parse_addresses(cc_addrs)
    bcc_list = _parse_addresses(bcc_addrs)
    all_rcpts = to_list + cc_list + bcc_list
    if not all_rcpts:
        raise ValueError("Please enter at least one recipient (To, CC, or BCC).")

    msg = _build_email_message(
        sender=user,
        to_list=to_list,
        cc_list=cc_list,
        subject=subject,
        body=body,
        attachments=attachments,
        reply_to_msg_id=reply_to_msg_id,
    )

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=30) as server:
        server.starttls()
        server.login(user, pw)
        server.send_message(msg, from_addr=user, to_addrs=all_rcpts)


def save_draft(
    to_addrs: str | list[str] = "",
    cc_addrs: str | list[str] | None = None,
    bcc_addrs: str | list[str] | None = None,
    subject: str = "",
    body: str = "",
    attachments: list[str] | None = None,
) -> None:
    user, pw, server = get_credentials()
    if not user or not pw:
        raise RuntimeError("Gmail credentials are not configured.")

    to_list = _parse_addresses(to_addrs)
    cc_list = _parse_addresses(cc_addrs)
    bcc_list = _parse_addresses(bcc_addrs)
    msg = _build_email_message(
        sender=user,
        to_list=to_list,
        cc_list=cc_list,
        subject=subject,
        body=body,
        attachments=attachments,
    )
    if bcc_list:
        msg["Bcc"] = ", ".join(bcc_list)

    with MailBox(server).login(user, pw) as mailbox:
        drafts_folder = _resolve_imap_folder(mailbox, "Drafts")
        mailbox.append(msg.as_bytes(), folder=drafts_folder, flag_set=[MailMessageFlags.DRAFT])


def load_contacts() -> dict[str, str]:
    path = app_config.get_contacts_path()
    contacts: dict[str, str] = {}
    if not path.exists():
        return contacts
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        if "Name" not in headers or "Email" not in headers:
            return contacts
        for row in reader:
            name = (row.get("Name") or "").strip()
            email_addr = (row.get("Email") or "").strip()
            if name and email_addr:
                contacts[name] = email_addr
    return contacts


def save_contact(name: str, email_addr: str) -> None:
    contacts = load_contacts()
    contacts[name.strip()] = email_addr.strip()
    path = app_config.get_contacts_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Name", "Email"])
        for k, v in sorted(contacts.items(), key=lambda x: x[0].lower()):
            writer.writerow([k, v])
