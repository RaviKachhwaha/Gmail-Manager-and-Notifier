import ctypes
import logging
import os
import queue
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import tkinter as tk
from PIL import Image, ImageDraw
import pystray

from core import ai_assistant, app_config, gmail_client, notifications, speech_engine
from ui import theme
from ui.mail_window import GmailManagerWindow
from ui.settings_window import SettingsWindow

LOG_FILE = str(app_config.get_log_path())
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("GmailAssistant")

CHECK_INTERVAL_SECONDS = 30
HTTP_PORT = 50555

email_state = {}
app_state = {
    "paused": False,
    "last_error": "",
    "last_check": "Never",
}

_ui_queue: queue.Queue[str] = queue.Queue()
_wake_event = threading.Event()
_stop_event = threading.Event()
_tray_icon: pystray.Icon | None = None
_mutex_handle = None


def _acquire_single_instance() -> bool:
    global _mutex_handle
    kernel32 = ctypes.windll.kernel32
    _mutex_handle = kernel32.CreateMutexW(None, False, "GmailAssistant_SingleInstance_Mutex")
    return kernel32.GetLastError() != 183


def _notify_running_instance() -> None:
    cfg = app_config.load_config()
    port = int(cfg.get("http_port") or HTTP_PORT)
    endpoint = "/open-manager" if gmail_client.is_configured() else "/open-settings"
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}{endpoint}", timeout=2).read()
    except Exception:
        pass


def _load_tray_image() -> Image.Image:
    logo_path = app_config.get_resource_path(os.path.join("assets", "app_icon.png"))
    if os.path.exists(logo_path):
        return Image.open(logo_path).convert("RGBA")

    img = Image.new("RGBA", (64, 64), (29, 78, 216, 255))
    draw = ImageDraw.Draw(img)
    draw.text((22, 18), "M", fill=(255, 255, 255, 255))
    return img


def process_show(uid: str) -> None:
    state = email_state.get(uid)
    if not state:
        log.warning(f"Email UID {uid} not found in state for summarization.")
        return
    state["alert_count"] = 3
    email = state["mail"]
    summary = ai_assistant.summarize_email(email["sender"], email["subject"], email["body"] or "")
    speech_engine.speak(summary)


def process_details(uid: str) -> None:
    state = email_state.get(uid)
    if not state:
        log.warning(f"Email UID {uid} not found in state for details.")
        return
    state["alert_count"] = 3
    email = state["mail"]
    details = ai_assistant.detail_email(email["sender"], email["subject"], email["body"] or "")
    speech_engine.speak(details)


def trigger_tts_reminder(mail: dict | None = None) -> None:
    if mail:
        spoken_text = ai_assistant.summarize_email(
            mail.get("sender", ""),
            mail.get("subject", ""),
            mail.get("body") or "",
        )
    else:
        spoken_text = ai_assistant.generate_reminder()
    speech_engine.speak(spoken_text)


class ActionHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        uid = qs.get("uid", [None])[0]

        if parsed.path in ("/open-settings", "/open-manager"):
            self.send_response(200)
            self.send_header("Content-type", "text/plain")
            self.end_headers()
            self.wfile.write(b"OK")
            _ui_queue.put("open_settings" if parsed.path == "/open-settings" else "open_manager")
            return

        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        self.wfile.write(
            b"<html><head><title>Action</title></head>"
            b"<body><script>window.close();</script></body></html>"
        )

        if uid:
            if parsed.path == "/show":
                threading.Thread(target=process_show, args=(uid,), daemon=True).start()
            elif parsed.path == "/detail":
                threading.Thread(target=process_details, args=(uid,), daemon=True).start()


def run_http_server() -> None:
    cfg = app_config.load_config()
    port = int(cfg.get("http_port") or HTTP_PORT)
    try:
        httpd = HTTPServer(("127.0.0.1", port), ActionHandler)
        log.info(f"Action HTTP server listening on 127.0.0.1:{port}")
        httpd.serve_forever()
    except Exception as e:
        log.error(f"HTTP server error: {e}")


def trigger_alert(uid: str, mail: dict, attempt: int) -> None:
    cfg = app_config.load_config()
    port = int(cfg.get("http_port") or HTTP_PORT)
    if attempt == 1:
        title = "New Mail"
    elif attempt == 2:
        title = "Reminder (2/3): New Mail"
    else:
        title = "Final Reminder (3/3): New Mail"
    message = f"From: {mail['sender']}\nSubject: {mail['subject']}"
    url_show = f"http://127.0.0.1:{port}/show?uid={uid}"
    url_detail = f"http://127.0.0.1:{port}/detail?uid={uid}"
    notifications.show_alert(message, title, url_show=url_show, url_detail=url_detail)


def _update_tray_tooltip() -> None:
    if _tray_icon is None:
        return
    if not gmail_client.is_configured():
        _tray_icon.title = "Gmail Assistant - Setup required"
    elif app_state["paused"]:
        _tray_icon.title = "Gmail Assistant - Paused"
    elif app_state["last_error"]:
        _tray_icon.title = "Gmail Assistant - Connection issue"
    else:
        _tray_icon.title = "Gmail Assistant - Active"


def check_emails_once() -> None:
    if app_state["paused"] or not gmail_client.is_configured():
        return

    cfg = app_config.load_config()
    first_remind_sec = max(60, int(cfg.get("reminder_interval_minutes") or 10) * 60)
    second_remind_sec = max(60, int(cfg.get("second_reminder_minutes") or 5) * 60)

    unread = gmail_client.get_unread_emails()
    app_state["last_error"] = ""
    app_state["last_check"] = time.strftime("%H:%M:%S")
    current_uids = {mail["uid"]: mail for mail in unread}

    for uid in list(email_state.keys()):
        if uid not in current_uids:
            del email_state[uid]

    now = time.time()
    for uid, mail in current_uids.items():
        if uid not in email_state:
            log.info(f"New mail (1/3): uid={uid} from={mail['sender']} subj={mail['subject']}")
            email_state[uid] = {
                "mail": mail,
                "alert_count": 1,
                "last_alert_time": now,
            }
            trigger_alert(uid, mail, attempt=1)
        else:
            state = email_state[uid]
            elapsed = now - state["last_alert_time"]
            if state["alert_count"] == 1 and elapsed >= first_remind_sec:
                log.info(f"Reminder (2/3): uid={uid} from={mail['sender']}")
                state["alert_count"] = 2
                state["last_alert_time"] = now
                trigger_alert(uid, mail, attempt=2)
            elif state["alert_count"] == 2 and elapsed >= second_remind_sec:
                log.info(f"Final reminder + voice (3/3): uid={uid} from={mail['sender']}")
                state["alert_count"] = 3
                state["last_alert_time"] = now
                trigger_alert(uid, mail, attempt=3)
                threading.Thread(target=trigger_tts_reminder, args=(mail,), daemon=True).start()


def check_emails_loop() -> None:
    log.info("Email monitoring thread started.")
    last_error_alert_time = 0.0

    while not _stop_event.is_set():
        cfg = app_config.load_config()
        interval = max(10, int(cfg.get("check_interval_seconds") or CHECK_INTERVAL_SECONDS))

        try:
            check_emails_once()
        except Exception as e:
            err_msg = str(e)
            app_state["last_error"] = err_msg
            log.error(f"Email check error: {err_msg}")
            if time.time() - last_error_alert_time > 300:
                last_error_alert_time = time.time()
                try:
                    notifications.show_alert(f"Could not check Gmail: {err_msg}", "Gmail Assistant Error")
                except Exception:
                    pass

        _update_tray_tooltip()
        _wake_event.wait(timeout=interval)
        _wake_event.clear()


def _get_status_text() -> str:
    if not gmail_client.is_configured():
        return "Setup needed"
    if app_state["paused"]:
        return "Paused"
    if app_state["last_error"]:
        return "Connection error"
    return f"Active (last check: {app_state['last_check']})"


def _run_tray() -> None:
    global _tray_icon

    def on_default_click(icon, item):
        _ui_queue.put("open_manager" if gmail_client.is_configured() else "open_settings")

    def on_compose(icon, item):
        _ui_queue.put("open_compose")

    def on_open_settings(icon, item):
        _ui_queue.put("open_settings")

    def on_check_now(icon, item):
        _wake_event.set()

    def on_toggle_pause(icon, item):
        app_state["paused"] = not app_state["paused"]
        _update_tray_tooltip()
        if not app_state["paused"]:
            _wake_event.set()

    def on_open_log(icon, item):
        if os.path.exists(LOG_FILE):
            os.startfile(LOG_FILE)

    def on_quit(icon, item):
        _stop_event.set()
        _wake_event.set()
        icon.stop()
        _ui_queue.put("quit")

    menu = pystray.Menu(
        pystray.MenuItem("Open Gmail Manager", on_default_click, default=True),
        pystray.MenuItem("Compose New Mail", on_compose),
        pystray.MenuItem("Settings", on_open_settings),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Check Inbox Now", on_check_now),
        pystray.MenuItem(
            lambda _item: "Resume Monitoring" if app_state["paused"] else "Pause Monitoring",
            on_toggle_pause,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Open Log File", on_open_log),
        pystray.MenuItem("Exit", on_quit),
    )

    _tray_icon = pystray.Icon(
        "GmailAssistant",
        _load_tray_image(),
        "Gmail Assistant",
        menu=menu,
    )
    _update_tray_tooltip()
    _tray_icon.run()


def main() -> None:
    if not _acquire_single_instance():
        _notify_running_instance()
        sys.exit(0)

    log.info("Gmail Assistant starting up.")
    threading.Thread(target=run_http_server, daemon=True).start()
    threading.Thread(target=check_emails_loop, daemon=True).start()
    threading.Thread(target=_run_tray, daemon=True).start()

    root = tk.Tk()
    root.withdraw()
    theme.apply_theme()
    # Defer heavy g4f import until UI mainloop is running cleanly
    root.after(1500, ai_assistant.warmup_async)

    def test_alert():
        notifications.show_alert("This is a sample notification from Gmail Assistant.", "Gmail Assistant Test")

    def test_voice(selected_voice=None, user_title=None):
        cfg = app_config.load_config()
        title = (user_title or str(cfg.get("user_title") or "Sir")).strip()
        voice = (selected_voice or str(cfg.get("voice") or "en-IN-PrabhatNeural")).strip()
        speech_engine.speak(f"{title}, Gmail Assistant voice test is working with this voice.", voice=voice)

    mail_win = GmailManagerWindow(
        root,
        on_open_settings=lambda: _ui_queue.put("open_settings"),
    )

    settings_win = SettingsWindow(
        root,
        callbacks={
            "get_status": _get_status_text,
            "on_saved": lambda: (_update_tray_tooltip(), _wake_event.set()),
            "on_theme_changed": mail_win.refresh_theme,
            "check_now": lambda: _wake_event.set(),
            "test_alert": test_alert,
            "test_voice": test_voice,
            "open_manager": lambda: _ui_queue.put("open_manager"),
        },
    )

    if not gmail_client.is_configured():
        _ui_queue.put("open_settings")

    def poll_ui_queue():
        try:
            while True:
                action = _ui_queue.get_nowait()
                if action == "open_settings":
                    settings_win.show()
                elif action == "open_manager":
                    mail_win.show()
                elif action == "open_compose":
                    mail_win.open_compose()
                elif action == "quit":
                    root.quit()
                    return
        except queue.Empty:
            pass
        if not _stop_event.is_set():
            root.after(150, poll_ui_queue)

    root.after(150, poll_ui_queue)
    root.mainloop()


if __name__ == "__main__":
    main()
