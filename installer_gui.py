import json
import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser
import winreg
import zipfile
from pathlib import Path

APP_NAME = "GmailAssistant"
DISPLAY_NAME = "Gmail Assistant"
APP_VERSION = "1.0.0"
AUTHOR_NAME = "Ravi Kachhwaha"

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"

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

TERMS_TEXT = (
    "1. This software is provided free \"as is\" by Ravi Kachhwaha without warranty of any kind.\n"
    "2. Your Gmail address and App Password are stored locally on your PC and never sent to the author.\n"
    "3. Email summaries and voice playback use third-party AI and speech services whose uptime may vary.\n"
    "4. You are solely responsible for your Google account security and any actions or emails sent.\n"
    "5. Never share your App Password or personal contacts file with others or upload them publicly.\n"
    "6. You can modify settings anytime from the taskbar tray icon or uninstall via Windows Settings."
)


def resource_path(rel_path):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel_path


def get_default_install_dir():
    local = os.getenv("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return str(Path(local) / APP_NAME)


def get_data_dir():
    appdata = os.getenv("APPDATA") or str(Path.home())
    d = Path(appdata) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def stop_running_app():
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        ["taskkill", "/F", "/IM", "GmailAssistant.exe"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        check=False,
    )


def create_shortcut(lnk_path, target_exe, working_dir, icon_path, args=""):
    lnk_path = str(lnk_path)
    Path(lnk_path).parent.mkdir(parents=True, exist_ok=True)

    def esc(s):
        return str(s).replace("'", "''")

    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{esc(lnk_path)}'); "
        f"$s.TargetPath = '{esc(target_exe)}'; "
        f"$s.WorkingDirectory = '{esc(working_dir)}'; "
        f"$s.IconLocation = '{esc(icon_path)}'; "
        f"$s.Arguments = '{esc(args)}'; "
        "$s.Save()"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=flags, check=False)


def get_desktop_dir():
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as k:
            val, _ = winreg.QueryValueEx(k, "Desktop")
            return Path(os.path.expandvars(val))
    except OSError:
        return Path.home() / "Desktop"


def get_start_menu_dir():
    appdata = os.getenv("APPDATA") or str(Path.home())
    return Path(appdata) / r"Microsoft\Windows\Start Menu\Programs\Gmail Assistant"


def set_startup(enabled, exe_path):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{exe_path}"')
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        pass


def register_uninstall(install_dir, uninstaller_exe, icon_path):
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, DISPLAY_NAME)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, AUTHOR_NAME)
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
            winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(icon_path))
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstaller_exe}" --uninstall')
            winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    except OSError:
        pass


def run_uninstall():
    root = tk.Tk()
    root.withdraw()
    if not messagebox.askyesno(
        "Uninstall Gmail Assistant",
        "Remove Gmail Assistant from this computer?",
    ):
        return

    stop_running_app()
    set_startup(False, "")

    desktop_lnk = get_desktop_dir() / "Gmail Assistant.lnk"
    if desktop_lnk.exists():
        try:
            desktop_lnk.unlink()
        except OSError:
            pass

    sm_dir = get_start_menu_dir()
    if sm_dir.exists():
        shutil.rmtree(sm_dir, ignore_errors=True)

    install_dir = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            install_dir, _ = winreg.QueryValueEx(key, "InstallLocation")
    except OSError:
        pass

    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass

    if install_dir and Path(install_dir).exists():
        # Delete install folder asynchronously after this process exits
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        cmd = f'timeout /t 2 /nobreak >nul & rmdir /s /q "{install_dir}"'
        subprocess.Popen(["cmd", "/c", cmd], creationflags=flags)

    messagebox.showinfo("Uninstalled", "Gmail Assistant has been removed.")


class InstallerApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f"{DISPLAY_NAME} Setup")
        self.root.resizable(False, False)
        self.root.configure(bg="#0F172A")

        ico = resource_path(os.path.join("assets", "logo.ico"))
        if ico.exists():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

        self.show_pass = False
        self._build_ui()
        self._center()

    def _center(self):
        self.root.update_idletasks()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() - w) // 2
        y = (self.root.winfo_screenheight() - h) // 2
        self.root.geometry(f"+{x}+{y}")

    def _build_ui(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("Bg.TFrame", background="#0F172A")
        style.configure("Panel.TFrame", background="#1E293B")
        style.configure("Title.TLabel", background="#0F172A", foreground="#38BDF8", font=("Segoe UI", 15, "bold"))
        style.configure("Sub.TLabel", background="#0F172A", foreground="#94A3B8", font=("Segoe UI", 9))
        style.configure("Field.TLabel", background="#1E293B", foreground="#E2E8F0", font=("Segoe UI", 9))
        style.configure("Dark.TCheckbutton", background="#1E293B", foreground="#E2E8F0", font=("Segoe UI", 9))
        style.map("Dark.TCheckbutton", background=[("active", "#1E293B")])
        style.configure("Primary.TButton", background="#0284C7", foreground="#FFFFFF", font=("Segoe UI", 10, "bold"), padding=(16, 7))
        style.map("Primary.TButton", background=[("active", "#0369A1")])
        style.configure("Btn.TButton", background="#334155", foreground="#F8FAFC", font=("Segoe UI", 9), padding=(10, 5))
        style.map("Btn.TButton", background=[("active", "#475569")])

        main = ttk.Frame(self.root, style="Bg.TFrame", padding=18)
        main.pack(fill="both", expand=True)

        # Header with Sci-Fi M logo
        hdr = ttk.Frame(main, style="Bg.TFrame")
        hdr.pack(fill="x", pady=(0, 12))

        logo_png = resource_path(os.path.join("assets", "logo.png"))
        if logo_png.exists():
            try:
                self._logo_img = tk.PhotoImage(file=str(logo_png)).subsample(4, 4)
                tk.Label(hdr, image=self._logo_img, bg="#0F172A").pack(side="left", padx=(0, 12))
            except Exception:
                pass

        title_box = ttk.Frame(hdr, style="Bg.TFrame")
        title_box.pack(side="left", fill="x")
        ttk.Label(title_box, text=f"{DISPLAY_NAME} v{APP_VERSION}  |  By {AUTHOR_NAME}", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            title_box,
            text="All defaults are preset. You can edit anything now or later from the taskbar tray icon.",
            style="Sub.TLabel",
        ).pack(anchor="w")

        # Preset config panel
        panel = ttk.Frame(main, style="Panel.TFrame", padding=14)
        panel.pack(fill="x", pady=(0, 12))
        panel.columnconfigure(1, weight=1)

        self.dir_var = tk.StringVar(value=get_default_install_dir())
        self.gmail_var = tk.StringVar(value="")
        self.pass_var = tk.StringVar(value="")
        self.voice_var = tk.StringVar(value="en-IN-PrabhatNeural")
        self.title_var = tk.StringVar(value="Sir")
        self.check_var = tk.StringVar(value="30")
        self.remind_var = tk.StringVar(value="10")

        self.startup_var = tk.BooleanVar(value=True)
        self.desktop_var = tk.BooleanVar(value=True)
        self.startmenu_var = tk.BooleanVar(value=True)
        self.launch_var = tk.BooleanVar(value=True)

        # Install location
        ttk.Label(panel, text="Install Folder", style="Field.TLabel").grid(row=0, column=0, sticky="w", pady=5, padx=(0, 10))
        ttk.Entry(panel, textvariable=self.dir_var, width=34, font=("Segoe UI", 9)).grid(row=0, column=1, sticky="ew", pady=5)
        ttk.Button(panel, text="Browse", style="Btn.TButton", command=self._browse_dir).grid(row=0, column=2, padx=(6, 0), pady=5)

        # Gmail
        ttk.Label(panel, text="Gmail Address", style="Field.TLabel").grid(row=1, column=0, sticky="w", pady=5, padx=(0, 10))
        ttk.Entry(panel, textvariable=self.gmail_var, font=("Segoe UI", 9)).grid(row=1, column=1, columnspan=2, sticky="ew", pady=5)

        # App password
        ttk.Label(panel, text="App Password", style="Field.TLabel").grid(row=2, column=0, sticky="w", pady=5, padx=(0, 10))
        self.pass_entry = ttk.Entry(panel, textvariable=self.pass_var, show="*", font=("Segoe UI", 9))
        self.pass_entry.grid(row=2, column=1, sticky="ew", pady=5)
        self.show_btn = ttk.Button(panel, text="Show", style="Btn.TButton", width=7, command=self._toggle_pw)
        self.show_btn.grid(row=2, column=2, padx=(6, 0), pady=5)

        pw_link = tk.Label(
            panel,
            text="Leave blank to set later from tray, or click here to generate a Google App Password",
            bg="#1E293B",
            fg="#38BDF8",
            cursor="hand2",
            font=("Segoe UI", 8, "underline"),
        )
        pw_link.grid(row=3, column=1, columnspan=2, sticky="w", pady=(0, 6))
        pw_link.bind("<Button-1>", lambda _e: webbrowser.open("https://myaccount.google.com/apppasswords"))

        # Voice + Address As
        ttk.Label(panel, text="Preset Voice", style="Field.TLabel").grid(row=4, column=0, sticky="w", pady=5, padx=(0, 10))
        ttk.Combobox(panel, textvariable=self.voice_var, values=VOICE_OPTIONS, font=("Segoe UI", 9)).grid(row=4, column=1, columnspan=2, sticky="ew", pady=5)

        ttk.Label(panel, text="Address Me As", style="Field.TLabel").grid(row=5, column=0, sticky="w", pady=5, padx=(0, 10))
        ttk.Entry(panel, textvariable=self.title_var, font=("Segoe UI", 9)).grid(row=5, column=1, columnspan=2, sticky="ew", pady=5)

        # Intervals
        row_int = ttk.Frame(panel, style="Panel.TFrame")
        row_int.grid(row=6, column=0, columnspan=3, sticky="ew", pady=5)
        ttk.Label(row_int, text="Check every (sec):", style="Field.TLabel").pack(side="left")
        ttk.Entry(row_int, textvariable=self.check_var, width=6, font=("Segoe UI", 9)).pack(side="left", padx=(6, 18))
        ttk.Label(row_int, text="Remind after (min):", style="Field.TLabel").pack(side="left")
        ttk.Entry(row_int, textvariable=self.remind_var, width=6, font=("Segoe UI", 9)).pack(side="left", padx=(6, 0))

        # Checkboxes
        checks = ttk.Frame(panel, style="Panel.TFrame")
        checks.grid(row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Checkbutton(checks, text="Start automatically with Windows", variable=self.startup_var, style="Dark.TCheckbutton").grid(row=0, column=0, sticky="w", padx=(0, 16))
        ttk.Checkbutton(checks, text="Create Desktop shortcut", variable=self.desktop_var, style="Dark.TCheckbutton").grid(row=0, column=1, sticky="w")
        ttk.Checkbutton(checks, text="Create Start Menu shortcut", variable=self.startmenu_var, style="Dark.TCheckbutton").grid(row=1, column=0, sticky="w", padx=(0, 16), pady=(4, 0))
        ttk.Checkbutton(checks, text="Launch after install", variable=self.launch_var, style="Dark.TCheckbutton").grid(row=1, column=1, sticky="w", pady=(4, 0))

        # Terms & Conditions
        terms_frame = ttk.Frame(main, style="Panel.TFrame", padding=10)
        terms_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(terms_frame, text="Terms & Conditions", style="Field.TLabel").pack(anchor="w", pady=(0, 4))

        terms_box = tk.Text(
            terms_frame,
            height=6,
            width=66,
            wrap="word",
            bg="#0F172A",
            fg="#CBD5E1",
            relief="flat",
            font=("Segoe UI", 8),
            padx=8,
            pady=6,
        )
        terms_box.insert("1.0", TERMS_TEXT)
        terms_box.configure(state="disabled")
        terms_box.pack(fill="x")

        self.agree_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            terms_frame,
            text="I have read and accept the Terms & Conditions",
            variable=self.agree_var,
            style="Dark.TCheckbutton",
        ).pack(anchor="w", pady=(6, 0))

        # Progress & install button
        self.status_var = tk.StringVar(value="Ready to install")
        self.progress = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(0, 8))

        footer = ttk.Frame(main, style="Bg.TFrame")
        footer.pack(fill="x")
        ttk.Label(footer, textvariable=self.status_var, style="Sub.TLabel").pack(side="left")
        self.install_btn = ttk.Button(footer, text="Install Now", style="Primary.TButton", command=self._start_install)
        self.install_btn.pack(side="right")

    def _browse_dir(self):
        chosen = filedialog.askdirectory(initialdir=self.dir_var.get())
        if chosen:
            self.dir_var.set(chosen)

    def _toggle_pw(self):
        self.show_pass = not self.show_pass
        self.pass_entry.configure(show="" if self.show_pass else "*")
        self.show_btn.configure(text="Hide" if self.show_pass else "Show")

    def _start_install(self):
        if not self.agree_var.get():
            messagebox.showinfo("Terms & Conditions", "Please accept the Terms & Conditions to continue.")
            return
        try:
            check_sec = max(10, int(self.check_var.get().strip()))
            remind_min = max(1, int(self.remind_var.get().strip()))
        except ValueError:
            messagebox.showerror("Invalid Input", "Check interval and reminder interval must be numbers.")
            return

        install_dir = Path(self.dir_var.get().strip())
        if not str(install_dir):
            messagebox.showerror("Invalid Folder", "Please select an installation folder.")
            return

        self.install_btn.configure(state="disabled")
        cfg = {
            "gmail_user": self.gmail_var.get().strip(),
            "gmail_pass": self.pass_var.get().strip(),
            "imap_server": "imap.gmail.com",
            "voice": self.voice_var.get().strip() or "en-IN-PrabhatNeural",
            "user_title": self.title_var.get().strip() or "Sir",
            "assistant_name": "J.A.R.V.I.S.",
            "check_interval_seconds": check_sec,
            "reminder_interval_minutes": remind_min,
            "http_port": 50555,
            "start_with_windows": bool(self.startup_var.get()),
        }
        opts = {
            "startup": bool(self.startup_var.get()),
            "desktop": bool(self.desktop_var.get()),
            "startmenu": bool(self.startmenu_var.get()),
            "launch": bool(self.launch_var.get()),
        }
        threading.Thread(target=self._do_install, args=(install_dir, cfg, opts), daemon=True).start()

    def _set_progress(self, pct, text):
        self.root.after(0, lambda: (self.progress.configure(value=pct), self.status_var.set(text)))

    def _do_install(self, install_dir, cfg, opts):
        try:
            self._set_progress(10, "Stopping existing instance...")
            stop_running_app()

            payload = resource_path("payload.lzma")
            if not payload.exists():
                raise FileNotFoundError("Embedded payload.lzma is missing from the installer.")

            self._set_progress(25, "Extracting files...")
            install_dir.mkdir(parents=True, exist_ok=True)

            with zipfile.ZipFile(payload, "r") as zf:
                members = zf.infolist()
                total = max(1, len(members))
                for idx, member in enumerate(members, 1):
                    zf.extract(member, install_dir)
                    if idx % 10 == 0 or idx == total:
                        pct = 25 + int(50 * (idx / total))
                        self._set_progress(pct, f"Extracting ({idx}/{total})...")

            self._set_progress(80, "Saving preset settings...")
            (get_data_dir() / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")

            exe_path = install_dir / "GmailAssistant.exe"
            icon_path = install_dir / "assets" / "logo.ico"
            if not icon_path.exists():
                icon_path = exe_path

            # Copy this installer as Uninstall.exe inside install_dir when running frozen
            uninstaller_exe = install_dir / "Uninstall.exe"
            if getattr(sys, "frozen", False):
                try:
                    shutil.copy2(sys.executable, uninstaller_exe)
                except OSError:
                    uninstaller_exe = Path(sys.executable)

            self._set_progress(88, "Creating shortcuts...")
            set_startup(opts["startup"], exe_path)
            register_uninstall(install_dir, uninstaller_exe, icon_path)

            if opts["desktop"]:
                create_shortcut(
                    get_desktop_dir() / "Gmail Assistant.lnk",
                    exe_path,
                    install_dir,
                    icon_path,
                )

            if opts["startmenu"]:
                sm_dir = get_start_menu_dir()
                create_shortcut(sm_dir / "Gmail Assistant.lnk", exe_path, install_dir, icon_path)
                create_shortcut(
                    sm_dir / "Uninstall Gmail Assistant.lnk",
                    uninstaller_exe,
                    install_dir,
                    icon_path,
                    args="--uninstall",
                )

            if opts["launch"] and exe_path.exists():
                self._set_progress(95, "Launching tray assistant...")
                flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                subprocess.Popen([str(exe_path)], cwd=str(install_dir), creationflags=flags)

            self._set_progress(100, "Installed! Check the M icon in your taskbar tray.")
            self.root.after(0, self._on_done)
        except Exception as e:
            self.root.after(0, lambda: (
                self.install_btn.configure(state="normal"),
                self.status_var.set("Install failed"),
                messagebox.showerror("Install Error", str(e)),
            ))

    def _on_done(self):
        self.install_btn.configure(text="Finish", state="normal", command=self.root.destroy)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if "--uninstall" in sys.argv:
        run_uninstall()
    else:
        InstallerApp().run()
