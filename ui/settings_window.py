import os
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from core import app_config, gmail_client
from ui import theme


class SettingsWindow:
    def __init__(self, root, callbacks):
        self.root = root
        self.callbacks = callbacks
        self.win: tk.Toplevel | None = None
        self.icons = theme.IconRegistry()
        self.status_var = tk.StringVar(value="")
        self.cred_hint_var = tk.StringVar(value="")
        self.show_pass = False
        self._last_startup_saved: bool | None = None

    def _populate_from_config(self):
        eff_user, eff_pw, _ = gmail_client.get_credentials()
        cfg = app_config.load_config()
        self.gmail_var.set(eff_user or str(cfg.get("gmail_user") or ""))
        self.pass_var.set(eff_pw or str(cfg.get("gmail_pass") or ""))
        self.voice_var.set(str(cfg.get("voice") or "en-IN-PrabhatNeural"))
        self.theme_var.set(str(cfg.get("theme") or "Classic Navy"))
        self.title_var.set(str(cfg.get("user_title") or "Sir"))
        self.check_var.set(str(cfg.get("check_interval_seconds", 30)))
        self.remind_var.set(str(cfg.get("reminder_interval_minutes", 10)))
        self.remind2_var.set(str(cfg.get("second_reminder_minutes", 5)))
        startup_val = app_config.is_startup_enabled() or bool(cfg.get("start_with_windows", True))
        self.startup_var.set(startup_val)
        self._last_startup_saved = startup_val
        self._refresh_cred_hint()

    def _refresh_cred_hint(self):
        has_user = bool(self.gmail_var.get().strip())
        has_pw = bool(self.pass_var.get().strip())
        if has_user and has_pw:
            self.cred_hint_var.set("Saved account loaded (click Show to read App Password, or edit & Save)")
        else:
            self.cred_hint_var.set("Create a 16-char Google App Password")

    def show(self):
        theme.apply_theme()
        self.icons.clear()

        if self.win is not None and self.win.winfo_exists():
            self._populate_from_config()
            get_status = self.callbacks.get("get_status")
            if get_status:
                self.status_var.set(get_status())
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            return

        win = tk.Toplevel(self.root)
        self.win = win
        win.title("Gmail Assistant - Settings")
        win.resizable(False, False)
        win.configure(bg=theme.BG_APP)
        theme.configure_ttk_styles(win)

        ico_path = app_config.get_resource_path(os.path.join("assets", "app_icon.ico"))
        if os.path.exists(ico_path):
            try:
                win.iconbitmap(ico_path)
            except Exception:
                pass

        outer = tk.Frame(win, bg=theme.BG_APP, padx=12, pady=10)
        outer.pack(fill="both", expand=True)

        header = tk.Frame(outer, bg=theme.BG_APP)
        header.pack(fill="x", pady=(0, 8))
        tk.Label(
            header,
            text=f"Settings  -  {app_config.AUTHOR_NAME}",
            bg=theme.BG_APP,
            fg=theme.TEXT_PRIMARY,
            font=theme.FONT_TITLE,
        ).pack(side="left")

        get_status = self.callbacks.get("get_status")
        initial_status = get_status() if get_status else "Running"
        self.status_var.set(initial_status)
        tk.Label(header, textvariable=self.status_var, bg=theme.BG_APP, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="right", pady=(2, 0))

        card = tk.Frame(
            outer,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER,
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        card.pack(fill="x", pady=(0, 8))
        card.columnconfigure(1, weight=1)

        self.gmail_var = tk.StringVar()
        self.pass_var = tk.StringVar()
        self.voice_var = tk.StringVar()
        self.theme_var = tk.StringVar()
        self.title_var = tk.StringVar()
        self.check_var = tk.StringVar()
        self.remind_var = tk.StringVar()
        self.remind2_var = tk.StringVar()
        self.startup_var = tk.BooleanVar(value=True)
        self.show_pass = False
        self._populate_from_config()

        tk.Label(card, text="Gmail Address", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=0, column=0, sticky="w", pady=4, padx=(0, 10))
        gmail_entry = ttk.Entry(card, textvariable=self.gmail_var, width=32, font=theme.FONT_BODY)
        gmail_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=4)
        gmail_entry.bind("<FocusOut>", lambda _e: self._auto_save_quiet())

        tk.Label(card, text="App Password", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=1, column=0, sticky="w", pady=4, padx=(0, 10))
        self.pass_entry = ttk.Entry(card, textvariable=self.pass_var, show="*", width=24, font=theme.FONT_BODY)
        self.pass_entry.grid(row=1, column=1, sticky="ew", pady=4)
        self.pass_entry.bind("<FocusOut>", lambda _e: self._auto_save_quiet())
        self.toggle_btn = tk.Button(
            card,
            text="Show",
            bg=theme.BG_SUBTLE,
            fg=theme.TEXT_PRIMARY,
            activebackground=theme.BG_HOVER,
            relief="flat",
            bd=0,
            font=theme.FONT_XS,
            padx=8,
            pady=3,
            cursor="hand2",
            command=self._toggle_password,
        )
        self.toggle_btn.grid(row=1, column=2, sticky="e", padx=(6, 0), pady=4)

        help_lbl = tk.Label(
            card,
            textvariable=self.cred_hint_var,
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            cursor="hand2",
            font=(theme.FONT_FAMILY, 8, "underline"),
        )
        help_lbl.grid(row=2, column=1, columnspan=2, sticky="w", pady=(0, 4))
        help_lbl.bind("<Button-1>", lambda _e: webbrowser.open("https://myaccount.google.com/apppasswords"))

        tk.Label(card, text="Voice", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=3, column=0, sticky="w", pady=4, padx=(0, 10))
        voice_combo = ttk.Combobox(card, textvariable=self.voice_var, values=app_config.VOICE_OPTIONS, font=theme.FONT_SM)
        voice_combo.grid(row=3, column=1, columnspan=2, sticky="ew", pady=4)
        voice_combo.bind("<<ComboboxSelected>>", lambda _e: self._auto_save_quiet("Voice saved"))

        tk.Label(card, text="Theme", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=4, column=0, sticky="w", pady=4, padx=(0, 10))
        theme_combo = ttk.Combobox(card, textvariable=self.theme_var, values=app_config.THEME_OPTIONS, state="readonly", font=theme.FONT_SM)
        theme_combo.grid(row=4, column=1, columnspan=2, sticky="ew", pady=4)
        theme_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_theme_selected())

        tk.Label(card, text="Address Me As", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=5, column=0, sticky="w", pady=4, padx=(0, 10))
        title_entry = ttk.Entry(card, textvariable=self.title_var, font=theme.FONT_BODY)
        title_entry.grid(row=5, column=1, columnspan=2, sticky="ew", pady=4)
        title_entry.bind("<FocusOut>", lambda _e: self._auto_save_quiet())

        tk.Label(card, text="Check Every (sec)", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=6, column=0, sticky="w", pady=4, padx=(0, 10))
        chk_entry = ttk.Entry(card, textvariable=self.check_var, width=10, font=theme.FONT_BODY)
        chk_entry.grid(row=6, column=1, sticky="w", pady=4)
        chk_entry.bind("<FocusOut>", lambda _e: self._auto_save_quiet())

        tk.Label(card, text="Reminders (min)", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=7, column=0, sticky="w", pady=4, padx=(0, 10))
        rem_row = tk.Frame(card, bg=theme.BG_CARD)
        rem_row.grid(row=7, column=1, columnspan=2, sticky="ew", pady=4)
        tk.Label(rem_row, text="2nd after:", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="left", padx=(0, 4))
        rem_entry = ttk.Entry(rem_row, textvariable=self.remind_var, width=5, font=theme.FONT_BODY)
        rem_entry.pack(side="left", padx=(0, 10))
        rem_entry.bind("<FocusOut>", lambda _e: self._auto_save_quiet())
        tk.Label(rem_row, text="3rd + Speak after:", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="left", padx=(0, 4))
        rem2_entry = ttk.Entry(rem_row, textvariable=self.remind2_var, width=5, font=theme.FONT_BODY)
        rem2_entry.pack(side="left")
        rem2_entry.bind("<FocusOut>", lambda _e: self._auto_save_quiet())

        tk.Checkbutton(
            card,
            text="Start automatically when Windows boots",
            variable=self.startup_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_PRIMARY,
            activebackground=theme.BG_CARD,
            activeforeground=theme.TEXT_PRIMARY,
            selectcolor=theme.BG_SUBTLE,
            font=theme.FONT_SM,
            command=lambda: self._persist_settings(apply_startup=True, status_text="Startup setting saved", strict=False),
        ).grid(row=8, column=0, columnspan=3, sticky="w", pady=(6, 0))

        # Compact icon action bar + save button
        bottom_row = tk.Frame(outer, bg=theme.BG_APP)
        bottom_row.pack(fill="x")

        b_chk, _ = theme.make_icon_button(bottom_row, self.icons, "refresh", "Check Inbox Now", self._on_check_now, bg_normal=theme.BG_CARD)
        b_chk.pack(side="left", padx=(0, 4))
        b_alr, _ = theme.make_icon_button(bottom_row, self.icons, "unread", "Send Test Notification", self._on_test_alert, bg_normal=theme.BG_CARD)
        b_alr.pack(side="left", padx=(0, 4))
        b_voc, _ = theme.make_icon_button(bottom_row, self.icons, "speak", "Test Selected Voice", self._on_test_voice, bg_normal=theme.BG_CARD)
        b_voc.pack(side="left", padx=(0, 4))
        b_mgr, _ = theme.make_icon_button(bottom_row, self.icons, "inbox", "Open Gmail Manager", self._on_open_manager, bg_normal=theme.BG_CARD)
        b_mgr.pack(side="left")

        tk.Button(
            bottom_row,
            text="Save & Apply",
            bg=theme.ACCENT,
            fg=theme.TEXT_ON_ACCENT,
            activebackground=theme.ACCENT_HOVER,
            activeforeground=theme.TEXT_ON_ACCENT,
            relief="flat",
            bd=0,
            font=theme.FONT_BOLD,
            padx=14,
            pady=5,
            cursor="hand2",
            command=self._on_save,
        ).pack(side="right")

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
        self._persist_settings(apply_startup=(self.startup_var.get() != self._last_startup_saved), status_text="", strict=False)
        if self.win is not None and self.win.winfo_exists():
            self.win.destroy()
        self.win = None

    def _toggle_password(self):
        self.show_pass = not self.show_pass
        self.pass_entry.configure(show="" if self.show_pass else "*")
        self.toggle_btn.configure(text="Hide" if self.show_pass else "Show")

    def _auto_save_quiet(self, status_text: str = "Settings saved"):
        self._persist_settings(apply_startup=False, status_text=status_text, strict=False)

    def _persist_settings(self, apply_startup: bool = False, status_text: str = "Settings saved", strict: bool = True) -> bool:
        if self.win is None or not self.win.winfo_exists():
            return False
        prev_cfg = app_config.load_config()
        try:
            check_sec = max(10, int(self.check_var.get().strip()))
            remind_min = max(1, int(self.remind_var.get().strip()))
            remind2_min = max(1, int(self.remind2_var.get().strip()))
        except ValueError:
            if strict:
                messagebox.showerror("Invalid Number", "Check and reminder intervals must be whole numbers.", parent=self.win)
                return False
            check_sec = max(10, int(prev_cfg.get("check_interval_seconds", 30)))
            remind_min = max(1, int(prev_cfg.get("reminder_interval_minutes", 10)))
            remind2_min = max(1, int(prev_cfg.get("second_reminder_minutes", 5)))

        gmail = self.gmail_var.get().strip()
        app_pw = self.pass_var.get().strip()
        voice = self.voice_var.get().strip() or "en-IN-PrabhatNeural"
        chosen_theme = self.theme_var.get().strip() or "Classic Navy"
        user_title = self.title_var.get().strip() or "Sir"
        startup = self.startup_var.get()

        app_config.save_config({
            "gmail_user": gmail,
            "gmail_pass": app_pw,
            "credentials_configured": True,
            "voice": voice,
            "theme": chosen_theme,
            "user_title": user_title,
            "check_interval_seconds": check_sec,
            "reminder_interval_minutes": remind_min,
            "second_reminder_minutes": remind2_min,
            "start_with_windows": startup,
        })
        if apply_startup:
            app_config.set_windows_startup(startup)
            self._last_startup_saved = startup

        self._refresh_cred_hint()
        on_saved = self.callbacks.get("on_saved")
        if on_saved:
            on_saved()
        if status_text:
            self.status_var.set(status_text)
        return True

    def _on_theme_selected(self):
        chosen = self.theme_var.get().strip() or "Classic Navy"
        self._persist_settings(apply_startup=False, status_text=f"Theme: {chosen}", strict=False)
        theme.apply_theme(chosen)
        on_theme_changed = self.callbacks.get("on_theme_changed")
        if on_theme_changed:
            on_theme_changed()
        if self.win is not None and self.win.winfo_exists():
            x, y = self.win.winfo_x(), self.win.winfo_y()
            self.win.destroy()
            self.win = None
            self.show()
            if self.win is not None and self.win.winfo_exists():
                self.win.geometry(f"+{x}+{y}")
                self.status_var.set(f"Theme: {chosen}")

    def _on_save(self):
        self._persist_settings(apply_startup=True, status_text="Settings saved", strict=True)

    def _on_check_now(self):
        self._persist_settings(apply_startup=False, status_text="", strict=False)
        cb = self.callbacks.get("check_now")
        if cb:
            cb()
            self.status_var.set("Checking inbox...")

    def _on_test_alert(self):
        self._persist_settings(apply_startup=False, status_text="", strict=False)
        cb = self.callbacks.get("test_alert")
        if cb:
            threading.Thread(target=cb, daemon=True).start()

    def _on_test_voice(self):
        self._persist_settings(apply_startup=False, status_text="", strict=False)
        cb = self.callbacks.get("test_voice")
        if cb:
            selected_voice = self.voice_var.get().strip() or "en-IN-PrabhatNeural"
            user_title = self.title_var.get().strip() or "Sir"
            self.status_var.set(f"Testing {selected_voice}...")
            threading.Thread(target=cb, args=(selected_voice, user_title), daemon=True).start()

    def _on_open_manager(self):
        self._persist_settings(apply_startup=False, status_text="", strict=False)
        cb = self.callbacks.get("open_manager")
        if cb:
            cb()
