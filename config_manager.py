import json
import os
import sys
from pathlib import Path
from typing import Any

try:
    import winreg
except ImportError:
    winreg = None

APP_NAME = "GmailAssistant"
RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

DEFAULT_CONFIG: dict[str, Any] = {
    "gmail_user": "",
    "gmail_pass": "",
    "imap_server": "imap.gmail.com",
    "voice": "en-IN-PrabhatNeural",
    "user_title": "Sir",
    "assistant_name": "J.A.R.V.I.S.",
    "check_interval_seconds": 30,
    "reminder_interval_minutes": 10,
    "http_port": 50555,
    "start_with_windows": True,
}

VOICE_OPTIONS = [
    "en-IN-PrabhatNeural",
    "en-IN-NeerjaNeural",
    "en-IN-NeerjaExpressiveNeural",
    "en-GB-RyanNeural",
    "en-GB-SoniaNeural",
    "en-US-ChristopherNeural",
    "en-US-AriaNeural",
    "en-US-GuyNeural",
    "en-US-JennyNeural",
    "en-AU-WilliamMultilingualNeural",
    "en-AU-NatashaNeural",
    "en-CA-LiamNeural",
]


def get_data_dir():
    appdata = os.getenv("APPDATA") or str(Path.home())
    data_dir = Path(appdata) / APP_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_config_path():
    return get_data_dir() / "config.json"


def get_log_path():
    return get_data_dir() / "gmail_assistant.log"


def get_resource_path(rel_path):
    candidates = []
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            candidates.append(Path(sys._MEIPASS) / rel_path)
        candidates.append(Path(sys.executable).resolve().parent / rel_path)
    candidates.append(Path(__file__).resolve().parent / rel_path)

    for path in candidates:
        if path.exists():
            return str(path)
    return str(candidates[0])


def load_config() -> dict[str, Any]:
    cfg: dict[str, Any] = dict(DEFAULT_CONFIG)
    cfg_path = get_config_path()
    if cfg_path.exists():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception:
            pass
    return cfg


def save_config(updates):
    cfg = load_config()
    cfg.update(updates)
    get_config_path().write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def get_startup_command():
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else Path(sys.executable)
    script = Path(__file__).resolve().parent / "main_service.py"
    return f'"{runner}" "{script}"'


def is_startup_enabled():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_windows_startup(enabled, command=None):
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                cmd = command or get_startup_command()
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        return False

    # Clean up legacy .bat startup entry if disabling
    if not enabled:
        appdata = os.getenv("APPDATA")
        if appdata:
            old_bat = Path(appdata) / r"Microsoft\Windows\Start Menu\Programs\Startup\GmailAssistant.bat"
            if old_bat.exists():
                try:
                    old_bat.unlink()
                except OSError:
                    pass
    return True
