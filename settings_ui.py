import os
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

import config_manager


class SettingsWindow:
    def __init__(self, root, callbacks):
        self.root = root
        self.callbacks = callbacks
        self.win = None
        self.status_var = tk.StringVar(value="")
        self.show_pass = False

    def show(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            return

        cfg = config_manager.load_config()
        win = tk.Toplevel(self.root)
        self.win = win
        win.title("Gmail Assistant - Settings")
        win.resizable(False, False)
        win.configure(bg="#111827")

        ico_path = config_manager.get_resource_path(os.path.join("assets", "logo.ico"))
        if os.path.exists(ico_path):
            try:
                win.iconbitmap(ico_path)
            except Exception:
                pass

        style = ttk.Style(win)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("Dark.TFrame", background="#111827")
        style.configure("Card.TFrame", background="#1B2436")
        style.configure("Dark.TLabel", background="#111827", foreground="#E5E7EB", font=("Segoe UI", 10))
        style.configure("Card.TLabel", background="#1B2436", foreground="#E5E7EB", font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background="#111827", foreground="#9CA3AF", font=("Segoe UI", 9))
        style.configure("Title.TLabel", background="#111827", foreground="#38BDF8", font=("Segoe UI", 14, "bold"))
        style.configure("Dark.TCheckbutton", background="#1B2436", foreground="#E5E7EB", font=("Segoe UI", 10))
        style.map("Dark.TCheckbutton", background=[("active", "#1B2436")])
        style.configure("Accent.TButton", background="#0284C7", foreground="#FFFFFF", font=("Segoe UI", 10, "bold"), padding=(12, 6))
        style.map("Accent.TButton", background=[("active", "#0369A1")])
        style.configure("Normal.TButton", background="#374151", foreground="#F3F4F6", font=("Segoe UI", 9), padding=(10, 5))
        style.map("Normal.TButton", background=[("active", "#4B5563")])

        outer = ttk.Frame(win, style="Dark.TFrame", padding=16)
        outer.pack(fill="both", expand=True)

        # Header
        header = ttk.Frame(outer, style="Dark.TFrame")
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="Gmail Assistant  |  by Ravi Kachhwaha", style="Title.TLabel").pack(side="left")

        get_status = self.callbacks.get("get_status")
        initial_status = get_status() if get_status else "Running"
        self.status_var.set(initial_status)
        ttk.Label(header, textvariable=self.status_var, style="Muted.TLabel").pack(side="right", pady=(4, 0))

        # Main settings card
        card = ttk.Frame(outer, style="Card.TFrame", padding=14)
        card.pack(fill="x", pady=(0, 12))
        card.columnconfigure(1, weight=1)

        self.gmail_var = tk.StringVar(value=cfg.get("gmail_user", ""))
        self.pass_var = tk.StringVar(value=cfg.get("gmail_pass", ""))
        self.voice_var = tk.StringVar(value=cfg.get("voice", "en-IN-PrabhatNeural"))
        self.title_var = tk.StringVar(value=cfg.get("user_title", "Sir"))
        self.check_var = tk.StringVar(value=str(cfg.get("check_interval_seconds", 30)))
        self.remind_var = tk.StringVar(value=str(cfg.get("reminder_interval_minutes", 10)))
        self.startup_var = tk.BooleanVar(value=config_manager.is_startup_enabled() or bool(cfg.get("start_with_windows", True)))

        # Gmail Address
        ttk.Label(card, text="Gmail Address", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=6, padx=(0, 12))
        gmail_entry = ttk.Entry(card, textvariable=self.gmail_var, width=36, font=("Segoe UI", 10))
        gmail_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=6)

        # App Password
        ttk.Label(card, text="App Password", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=6, padx=(0, 12))
        self.pass_entry = ttk.Entry(card, textvariable=self.pass_var, show="*", width=28, font=("Segoe UI", 10))
        self.pass_entry.grid(row=1, column=1, sticky="ew", pady=6)
        self.toggle_btn = ttk.Button(card, text="Show", style="Normal.TButton", width=6, command=self._toggle_password)
        self.toggle_btn.grid(row=1, column=2, sticky="e", padx=(6, 0), pady=6)

        help_lbl = tk.Label(
            card,
            text="Need a 16-char Google App Password? Open Google Account Security",
            bg="#1B2436",
            fg="#38BDF8",
            cursor="hand2",
            font=("Segoe UI", 8, "underline"),
        )
        help_lbl.grid(row=2, column=1, columnspan=2, sticky="w", pady=(0, 6))
        help_lbl.bind("<Button-1>", lambda _e: webbrowser.open("https://myaccount.google.com/apppasswords"))

        # Voice
        ttk.Label(card, text="Voice", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=6, padx=(0, 12))
        voice_combo = ttk.Combobox(card, textvariable=self.voice_var, values=config_manager.VOICE_OPTIONS, font=("Segoe UI", 10))
        voice_combo.grid(row=3, column=1, columnspan=2, sticky="ew", pady=6)
        voice_combo.bind("<<ComboboxSelected>>", lambda _e: self.status_var.set("Voice changed (click Test or Save)"))

        # Address user as
        ttk.Label(card, text="Address Me As", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=6, padx=(0, 12))
        ttk.Entry(card, textvariable=self.title_var, font=("Segoe UI", 10)).grid(row=4, column=1, columnspan=2, sticky="ew", pady=6)

        # Intervals row
        ttk.Label(card, text="Check Every (sec)", style="Card.TLabel").grid(row=5, column=0, sticky="w", pady=6, padx=(0, 12))
        ttk.Entry(card, textvariable=self.check_var, width=12, font=("Segoe UI", 10)).grid(row=5, column=1, sticky="w", pady=6)

        ttk.Label(card, text="Remind After (min)", style="Card.TLabel").grid(row=6, column=0, sticky="w", pady=6, padx=(0, 12))
        ttk.Entry(card, textvariable=self.remind_var, width=12, font=("Segoe UI", 10)).grid(row=6, column=1, sticky="w", pady=6)

        # Startup checkbox
        ttk.Checkbutton(
            card,
            text="Start automatically when Windows boots",
            variable=self.startup_var,
            style="Dark.TCheckbutton",
        ).grid(row=7, column=0, columnspan=3, sticky="w", pady=(10, 2))

        # Action row 1: quick tests
        tools_row = ttk.Frame(outer, style="Dark.TFrame")
        tools_row.pack(fill="x", pady=(0, 10))
        ttk.Button(tools_row, text="Check Inbox Now", style="Normal.TButton", command=self._on_check_now).pack(side="left", padx=(0, 6))
        ttk.Button(tools_row, text="Test Alert", style="Normal.TButton", command=self._on_test_alert).pack(side="left", padx=(0, 6))
        ttk.Button(tools_row, text="Test Voice", style="Normal.TButton", command=self._on_test_voice).pack(side="left")

        # Bottom save/close row
        bottom_row = ttk.Frame(outer, style="Dark.TFrame")
        bottom_row.pack(fill="x")
        ttk.Label(bottom_row, text="Closing this window keeps the app in the taskbar tray.", style="Muted.TLabel").pack(side="left")
        ttk.Button(bottom_row, text="Save & Apply", style="Accent.TButton", command=self._on_save).pack(side="right")

        win.protocol("WM_DELETE_WINDOW", self.hide)
        win.update_idletasks()
        w = win.winfo_width()
        h = win.winfo_height()
        x = (win.winfo_screenwidth() - w) // 2
        y = (win.winfo_screenheight() - h) // 2
        win.geometry(f"+{x}+{y}")

        win.lift()
        win.attributes("-topmost", True)
        win.after(150, lambda: win.winfo_exists() and win.attributes("-topmost", False))
        win.focus_force()

    def hide(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.destroy()
        self.win = None

    def _toggle_password(self):
        self.show_pass = not self.show_pass
        self.pass_entry.configure(show="" if self.show_pass else "*")
        self.toggle_btn.configure(text="Hide" if self.show_pass else "Show")

    def _on_save(self):
        try:
            check_sec = max(10, int(self.check_var.get().strip()))
            remind_min = max(1, int(self.remind_var.get().strip()))
        except ValueError:
            messagebox.showerror("Invalid Number", "Check interval and reminder interval must be whole numbers.", parent=self.win)
            return

        gmail = self.gmail_var.get().strip()
        app_pw = self.pass_var.get().strip()
        voice = self.voice_var.get().strip() or "en-IN-PrabhatNeural"
        user_title = self.title_var.get().strip() or "Sir"
        startup = bool(self.startup_var.get())

        config_manager.save_config({
            "gmail_user": gmail,
            "gmail_pass": app_pw,
            "voice": voice,
            "user_title": user_title,
            "check_interval_seconds": check_sec,
            "reminder_interval_minutes": remind_min,
            "start_with_windows": startup,
        })
        config_manager.set_windows_startup(startup)

        on_saved = self.callbacks.get("on_saved")
        if on_saved:
            on_saved()

        self.status_var.set("Settings saved")

    def _on_check_now(self):
        cb = self.callbacks.get("check_now")
        if cb:
            cb()
            self.status_var.set("Checking inbox...")

    def _on_test_alert(self):
        cb = self.callbacks.get("test_alert")
        if cb:
            threading.Thread(target=cb, daemon=True).start()

    def _on_test_voice(self):
        cb = self.callbacks.get("test_voice")
        if cb:
            selected_voice = self.voice_var.get().strip() or "en-IN-PrabhatNeural"
            user_title = self.title_var.get().strip() or "Sir"
            self.status_var.set(f"Testing {selected_voice}...")
            threading.Thread(target=cb, args=(selected_voice, user_title), daemon=True).start()
