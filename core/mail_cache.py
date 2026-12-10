import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any
from core import app_config

_DB_LOCK = threading.RLock()
_INITIALIZED_DBS: set[Path] = set()


def _get_cache_dir() -> Path:
    d = app_config.get_data_dir() / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get_db_path() -> Path:
    return _get_cache_dir() / "mail_cache.db"


def _connect_raw(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db(db_path: Path | None = None) -> None:
    target = db_path or _get_db_path()
    with _DB_LOCK:
        if target in _INITIALIZED_DBS and target.exists():
            return
        with _connect_raw(target) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS emails (
                    account TEXT NOT NULL,
                    folder TEXT NOT NULL,
                    uid TEXT NOT NULL,
                    uid_num INTEGER NOT NULL DEFAULT 0,
                    sender TEXT NOT NULL DEFAULT '',
                    to_addr TEXT NOT NULL DEFAULT '',
                    cc_addr TEXT NOT NULL DEFAULT '',
                    reply_to TEXT NOT NULL DEFAULT '',
                    subject TEXT NOT NULL DEFAULT '',
                    body TEXT NOT NULL DEFAULT '',
                    html TEXT NOT NULL DEFAULT '',
                    date_str TEXT NOT NULL DEFAULT '',
                    is_read INTEGER NOT NULL DEFAULT 0,
                    is_starred INTEGER NOT NULL DEFAULT 0,
                    attachments_json TEXT NOT NULL DEFAULT '[]',
                    inline_cids_json TEXT NOT NULL DEFAULT '{}',
                    message_id TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY (account, folder, uid)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS labels_cache (
                    account TEXT PRIMARY KEY,
                    labels_json TEXT NOT NULL DEFAULT '[]',
                    updated_at REAL NOT NULL DEFAULT 0
                )
                """
            )
        _INITIALIZED_DBS.add(target)


def _connect() -> sqlite3.Connection:
    db_path = _get_db_path()
    if db_path not in _INITIALIZED_DBS or not db_path.exists():
        _init_db(db_path)
    return _connect_raw(db_path)


def _uid_int(uid: str) -> int:
    try:
        return int(uid)
    except ValueError:
        return 0


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "uid": row["uid"],
        "folder": row["folder"],
        "sender": row["sender"],
        "to": row["to_addr"],
        "cc": row["cc_addr"],
        "reply_to": row["reply_to"],
        "subject": row["subject"],
        "body": row["body"],
        "html": row["html"],
        "date": row["date_str"],
        "is_read": bool(row["is_read"]),
        "is_starred": bool(row["is_starred"]),
        "attachments": json.loads(row["attachments_json"] or "[]"),
        "inline_cids": json.loads(row["inline_cids_json"] or "{}"),
        "message_id": row["message_id"],
    }


def get_cached_emails(account: str, folder: str, limit: int = 200, search_query: str = "") -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            if search_query.strip():
                q = f"%{search_query.strip()}%"
                rows = conn.execute(
                    """
                    SELECT * FROM emails
                    WHERE account = ? AND folder = ?
                      AND (sender LIKE ? OR subject LIKE ? OR body LIKE ?)
                    ORDER BY uid_num DESC
                    LIMIT ?
                    """,
                    (account, folder, q, q, q, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM emails
                    WHERE account = ? AND folder = ?
                    ORDER BY uid_num DESC
                    LIMIT ?
                    """,
                    (account, folder, limit),
                ).fetchall()
            return [_row_to_dict(r) for r in rows]


def get_cached_uids(account: str, folder: str) -> set[str]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT uid FROM emails WHERE account = ? AND folder = ?",
                (account, folder),
            ).fetchall()
            return {r["uid"] for r in rows}


def upsert_emails(account: str, folder: str, items: list[dict[str, Any]]) -> None:
    if not items:
        return
    now = time.time()
    with _DB_LOCK:
        with _connect() as conn:
            conn.executemany(
                """
                INSERT INTO emails (
                    account, folder, uid, uid_num, sender, to_addr, cc_addr, reply_to,
                    subject, body, html, date_str, is_read, is_starred,
                    attachments_json, inline_cids_json, message_id, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account, folder, uid) DO UPDATE SET
                    sender = excluded.sender,
                    to_addr = excluded.to_addr,
                    cc_addr = excluded.cc_addr,
                    reply_to = excluded.reply_to,
                    subject = excluded.subject,
                    body = excluded.body,
                    html = excluded.html,
                    date_str = excluded.date_str,
                    is_read = excluded.is_read,
                    is_starred = excluded.is_starred,
                    attachments_json = excluded.attachments_json,
                    inline_cids_json = excluded.inline_cids_json,
                    message_id = excluded.message_id,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        account,
                        folder,
                        str(m["uid"]),
                        _uid_int(str(m["uid"])),
                        m.get("sender", ""),
                        m.get("to", ""),
                        m.get("cc", ""),
                        m.get("reply_to", ""),
                        m.get("subject", ""),
                        m.get("body", ""),
                        m.get("html", ""),
                        m.get("date", ""),
                        1 if m.get("is_read") else 0,
                        1 if m.get("is_starred") else 0,
                        json.dumps(m.get("attachments", [])),
                        json.dumps(m.get("inline_cids", {})),
                        m.get("message_id", ""),
                        now,
                    )
                    for m in items
                ],
            )


def sync_folder_flags(account: str, folder: str, server_uids: set[str], unseen_uids: set[str], starred_uids: set[str]) -> None:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT uid, is_read, is_starred FROM emails WHERE account = ? AND folder = ?",
                (account, folder),
            ).fetchall()

            to_delete = [r["uid"] for r in rows if r["uid"] not in server_uids]
            if to_delete:
                conn.executemany(
                    "DELETE FROM emails WHERE account = ? AND folder = ? AND uid = ?",
                    [(account, folder, u) for u in to_delete],
                )

            updates = []
            for r in rows:
                uid = r["uid"]
                if uid not in server_uids:
                    continue
                new_read = 0 if uid in unseen_uids else 1
                new_star = 1 if uid in starred_uids else 0
                if new_read != r["is_read"] or new_star != r["is_starred"]:
                    updates.append((new_read, new_star, account, folder, uid))
            if updates:
                conn.executemany(
                    "UPDATE emails SET is_read = ?, is_starred = ? WHERE account = ? AND folder = ? AND uid = ?",
                    updates,
                )


def update_flags_local(
    account: str,
    folder: str,
    uids: list[str],
    is_read: bool | None = None,
    is_starred: bool | None = None,
) -> None:
    if not uids:
        return
    with _DB_LOCK:
        with _connect() as conn:
            if is_read is not None:
                conn.executemany(
                    "UPDATE emails SET is_read = ? WHERE account = ? AND folder = ? AND uid = ?",
                    [(1 if is_read else 0, account, folder, u) for u in uids],
                )
            if is_starred is not None:
                conn.executemany(
                    "UPDATE emails SET is_starred = ? WHERE account = ? AND folder = ? AND uid = ?",
                    [(1 if is_starred else 0, account, folder, u) for u in uids],
                )


def remove_uids_local(account: str, folder: str, uids: list[str]) -> None:
    if not uids:
        return
    with _DB_LOCK:
        with _connect() as conn:
            conn.executemany(
                "DELETE FROM emails WHERE account = ? AND folder = ? AND uid = ?",
                [(account, folder, u) for u in uids],
            )


def get_cached_labels(account: str) -> list[str]:
    with _DB_LOCK:
        with _connect() as conn:
            row = conn.execute(
                "SELECT labels_json FROM labels_cache WHERE account = ?",
                (account,),
            ).fetchone()
            if not row:
                return []
            return json.loads(row["labels_json"] or "[]")


def save_cached_labels(account: str, labels: list[str]) -> None:
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO labels_cache (account, labels_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(account) DO UPDATE SET
                    labels_json = excluded.labels_json,
                    updated_at = excluded.updated_at
                """,
                (account, json.dumps(labels), time.time()),
            )


def _safe_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip()
    return cleaned or "file"


def save_inline_asset(account: str, uid: str, key: str, payload: bytes, ext: str = "") -> str:
    acct_hash = hashlib.sha1(account.encode("utf-8")).hexdigest()[:10]
    folder = _get_cache_dir() / "inline" / acct_hash / _safe_name(uid)
    folder.mkdir(parents=True, exist_ok=True)
    key_hash = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
    suffix = ext if ext.startswith(".") else (f".{ext}" if ext else "")
    dest = folder / f"{key_hash}{suffix}"
    if not dest.exists():
        dest.write_bytes(payload)
    return str(dest)


def get_cached_attachment_path(account: str, uid: str, att_index: int, filename: str) -> Path:
    acct_hash = hashlib.sha1(account.encode("utf-8")).hexdigest()[:10]
    folder = _get_cache_dir() / "files" / acct_hash / _safe_name(uid)
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{att_index}_{_safe_name(filename)}"


def get_cached_remote_image(url: str) -> Path | None:
    img_dir = _get_cache_dir() / "remote_images"
    img_dir.mkdir(parents=True, exist_ok=True)
    url_hash = hashlib.sha1(url.encode("utf-8")).hexdigest()[:20]
    for p in img_dir.glob(f"{url_hash}.*"):
        if p.is_file():
            return p
    return None


def save_cached_remote_image(url: str, payload: bytes, ext: str = ".png") -> Path:
    img_dir = _get_cache_dir() / "remote_images"
    img_dir.mkdir(parents=True, exist_ok=True)
    url_hash = hashlib.sha1(url.encode("utf-8")).hexdigest()[:20]
    suffix = ext if ext.startswith(".") else f".{ext}"
    dest = img_dir / f"{url_hash}{suffix}"
    dest.write_bytes(payload)
    return dest
