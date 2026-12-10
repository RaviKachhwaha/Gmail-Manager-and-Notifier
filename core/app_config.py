import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

try:
    import winreg
except ImportError:
    winreg = None

APP_NAME = "GmailAssistant"
AUTHOR_NAME = "Ravi Kachhwaha"
APP_VERSION = "1.0.0"
RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_LNK_NAME = "Gmail Assistant.lnk"
LEGACY_STARTUP_BAT = "GmailAssistant.bat"

DEFAULT_CONFIG: dict[str, Any] = {
    "gmail_user": "",
    "gmail_pass": "",
    "imap_server": "imap.gmail.com",
    "voice": "en-IN-PrabhatNeural",
    "user_title": "Sir",
    "assistant_name": "J.A.R.V.I.S.",
    "theme": "Classic Navy",
    "check_interval_seconds": 30,
    "reminder_interval_minutes": 10,
    "second_reminder_minutes": 5,
    "http_port": 50555,
    "start_with_windows": True,
}

THEME_OPTIONS = [
    "Classic Navy",
    "Warm Orange",
    "Slate Dark",
    "Midnight Orange",
    "Emerald Light",
    "Royal Indigo",
]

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


def get_project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    appdata = os.getenv("APPDATA") or str(Path.home())
    data_dir = Path(appdata) / APP_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_config_path() -> Path:
    return get_data_dir() / "config.json"


def get_log_path() -> Path:
    return get_data_dir() / "gmail_assistant.log"


def get_contacts_path() -> Path:
    local_contacts = get_project_root() / "contacts.csv"
    if local_contacts.exists():
        return local_contacts
    return get_data_dir() / "contacts.csv"


def get_resource_path(rel_path: str) -> str:
    candidates = []
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            candidates.append(Path(sys._MEIPASS) / rel_path)
        candidates.append(Path(sys.executable).resolve().parent / rel_path)
    candidates.append(Path(__file__).resolve().parent.parent / rel_path)

    for path in candidates:
        if path.exists():
            return str(path)
    return str(candidates[0])


_CONFIG_LOCK = threading.RLock()


def load_raw_config() -> dict[str, Any]:
    with _CONFIG_LOCK:
        cfg_path = get_config_path()
        if cfg_path.exists():
            try:
                raw = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return raw
            except Exception:
                pass
        return {}


def load_config() -> dict[str, Any]:
    with _CONFIG_LOCK:
        cfg: dict[str, Any] = dict(DEFAULT_CONFIG)
        cfg.update(load_raw_config())
        return cfg


def save_config(updates: dict[str, Any]) -> dict[str, Any]:
    with _CONFIG_LOCK:
        cfg = load_config()
        cfg.update(updates)
        payload = json.dumps(cfg, indent=2)
        cfg_path = get_config_path()
        tmp_path = cfg_path.with_name(f"config.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            tmp_path.write_text(payload, encoding="utf-8")
            for attempt in range(5):
                try:
                    os.replace(tmp_path, cfg_path)
                    return cfg
                except PermissionError:
                    if attempt < 4:
                        time.sleep(0.03)
                    else:
                        cfg_path.write_text(payload, encoding="utf-8")
                        return cfg
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
        return cfg


def get_windows_startup_dir() -> Path | None:
    appdata = os.getenv("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / r"Microsoft\Windows\Start Menu\Programs\Startup"


def get_startup_target() -> tuple[str, str, str, str]:
    """Return (target_exe, arguments, working_dir, icon_path) for Windows startup."""
    root = get_project_root()
    icon = get_resource_path(os.path.join("assets", "app_icon.ico"))
    if getattr(sys, "frozen", False):
        exe = str(Path(sys.executable).resolve())
        return exe, "", str(Path(exe).parent), icon if os.path.exists(icon) else exe

    # Prefer the bundled build/.venv pythonw if active, else current interpreter's pythonw.exe
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    runner = str(pythonw if pythonw.exists() else Path(sys.executable))
    script = str(root / "app.py")
    return runner, f'"{script}"', str(root), icon if os.path.exists(icon) else runner


def _remove_registry_startup() -> None:
    if winreg is None:
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
    except OSError:
        pass


def _create_shortcut(lnk_path: Path, target_exe: str, args: str, working_dir: str, icon_path: str) -> None:
    def esc(s: str) -> str:
        return s.replace("'", "''")

    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{esc(str(lnk_path))}'); "
        f"$s.TargetPath = '{esc(target_exe)}'; "
        f"$s.Arguments = '{esc(args)}'; "
        f"$s.WorkingDirectory = '{esc(working_dir)}'; "
        f"$s.IconLocation = '{esc(icon_path)}'; "
        "$s.Save()"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=flags, check=False)
    if res.returncode != 0 or not lnk_path.exists():
        raise RuntimeError("Failed to create startup shortcut")


def is_startup_enabled() -> bool:
    startup_dir = get_windows_startup_dir()
    if startup_dir and (startup_dir / STARTUP_LNK_NAME).exists():
        return True
    if winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
                winreg.QueryValueEx(key, APP_NAME)
                return True
        except OSError:
            pass
    return False


def set_windows_startup(enabled: bool, exe_override: str | None = None) -> bool:
    startup_dir = get_windows_startup_dir()
    # Always remove legacy .bat and any registry duplicate so only the clean new entry exists
    _remove_registry_startup()
    if startup_dir:
        for old_name in (LEGACY_STARTUP_BAT, STARTUP_LNK_NAME):
            old_path = startup_dir / old_name
            if old_path.exists():
                try:
                    old_path.unlink()
                except OSError:
                    pass

    if not enabled:
        return True

    if exe_override:
        target_exe = exe_override
        args = ""
        working_dir = str(Path(exe_override).parent)
        icon_path = str(Path(exe_override).parent / "assets" / "app_icon.ico")
        if not os.path.exists(icon_path):
            icon_path = exe_override
    else:
        target_exe, args, working_dir, icon_path = get_startup_target()

    if startup_dir:
        try:
            startup_dir.mkdir(parents=True, exist_ok=True)
            _create_shortcut(startup_dir / STARTUP_LNK_NAME, target_exe, args, working_dir, icon_path)
            return True
        except Exception:
            # Fallback to fresh .bat pointing to app.py / exe if PowerShell shortcut creation fails
            bat_path = startup_dir / LEGACY_STARTUP_BAT
            try:
                line = f'start "" "{target_exe}"' + (f" {args}" if args else "")
                bat_path.write_text(f'@echo off\ncd /d "{working_dir}"\n{line}\n', encoding="utf-8")
                return True
            except OSError:
                pass

    if winreg is not None:
        try:
            cmd = f'"{target_exe}"' + (f" {args}" if args else "")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            return True
        except OSError:
            pass
    return False
