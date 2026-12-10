import mimetypes
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any
import webbrowser

from PIL import Image, ImageTk
try:
    from tkinterweb import HtmlFrame
except ImportError:
    HtmlFrame = None
from core import ai_assistant, app_config, gmail_client, mail_formatter, speech_engine
from ui import theme

TONE_OPTIONS = [
    "Professional",
    "Friendly",
    "Concise",
    "Formal",
    "Apologetic",
    "Follow-up",
]

QUICK_REPLY_PROMPTS = [
    ("Acknowledge", "Briefly acknowledge receipt and thank them."),
    ("Accept", "Politely accept and confirm availability."),
    ("Decline", "Politely decline and explain briefly."),
    ("Ask Details", "Ask clear follow-up questions for missing details."),
]

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico"}
TEXT_EXTS = {".txt", ".csv", ".json", ".log", ".md", ".xml", ".py", ".js", ".ts", ".html", ".htm", ".ini", ".yaml", ".yml", ".css"}


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


class AttachmentPreviewDialog:
    def __init__(self, parent, file_path: Path, display_name: str, on_save_as):
        self.parent = parent
        self.file_path = file_path
        self.display_name = display_name
        self.on_save_as = on_save_as
        self._photo: ImageTk.PhotoImage | None = None

        self.win = tk.Toplevel(parent)
        self.win.title(f"Preview - {display_name}")
        self.win.geometry("760x580")
        self.win.minsize(480, 360)
        self.win.configure(bg=theme.BG_APP)
        theme.configure_ttk_styles(self.win)

        ico = app_config.get_resource_path(os.path.join("assets", "app_icon.ico"))
        if os.path.exists(ico):
            try:
                self.win.iconbitmap(ico)
            except Exception:
                pass

        self._build_ui()

    def _build_ui(self):
        top = tk.Frame(self.win, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1, padx=10, pady=6)
        top.pack(fill="x")
        tk.Label(top, text=self.display_name, bg=theme.BG_CARD, fg=theme.TEXT_PRIMARY, font=theme.FONT_BOLD).pack(side="left")

        tk.Button(
            top,
            text="Save As...",
            bg=theme.ACCENT,
            fg=theme.TEXT_ON_ACCENT,
            relief="flat",
            bd=0,
            font=theme.FONT_XS,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.on_save_as,
        ).pack(side="right")

        tk.Button(
            top,
            text="Open in App",
            bg=theme.BG_SUBTLE,
            fg=theme.TEXT_PRIMARY,
            relief="flat",
            bd=0,
            font=theme.FONT_XS,
            padx=10,
            pady=4,
            cursor="hand2",
            command=lambda: os.startfile(str(self.file_path)),
        ).pack(side="right", padx=(0, 6))

        body = tk.Frame(self.win, bg=theme.BG_APP, padx=10, pady=10)
        body.pack(fill="both", expand=True)

        ext = self.file_path.suffix.lower()
        if ext in IMAGE_EXTS:
            card = tk.Frame(body, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1)
            card.pack(fill="both", expand=True)
            im = Image.open(self.file_path)
            w, h = im.size
            scale = min(710 / max(1, w), 480 / max(1, h), 1.0)
            if scale < 1.0:
                im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
            self._photo = ImageTk.PhotoImage(im)
            lbl = tk.Label(card, image=self._photo, bg=theme.BG_CARD)
            lbl.pack(expand=True)
        else:
            card = tk.Frame(body, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1)
            card.pack(fill="both", expand=True)
            txt = tk.Text(
                card,
                wrap="word",
                bg=theme.BG_CARD,
                fg=theme.TEXT_PRIMARY,
                selectbackground=theme.BG_ACTIVE,
                selectforeground=theme.TEXT_PRIMARY,
                relief="flat",
                font=("Consolas", 9),
                padx=8,
                pady=8,
            )
            sb = theme.ModernScrollbar(card, command=txt.yview, trough_color=theme.BG_CARD)
            txt.configure(yscrollcommand=sb.set)
            txt.bind("<MouseWheel>", lambda e: (txt.yview_scroll(theme.scroll_units_from_delta(e.delta), "units"), "break")[1])
            sb.pack(side="right", fill="y")
            txt.pack(side="left", fill="both", expand=True)
            content = self.file_path.read_text(encoding="utf-8", errors="replace")
            txt.insert("1.0", content[:200000])
            txt.configure(state="disabled")


class ContactsDialog:
    def __init__(self, parent, on_pick=None):
        self.parent = parent
        self.on_pick = on_pick
        self.win = tk.Toplevel(parent)
        self.win.title("Contacts")
        self.win.geometry("410x340")
        self.win.configure(bg=theme.BG_APP)
        theme.configure_ttk_styles(self.win)
        self._set_icon()
        self._build_ui()
        self._load()

    def _set_icon(self):
        ico = app_config.get_resource_path(os.path.join("assets", "app_icon.ico"))
        if os.path.exists(ico):
            try:
                self.win.iconbitmap(ico)
            except Exception:
                pass

    def _build_ui(self):
        frame = tk.Frame(self.win, bg=theme.BG_APP, padx=10, pady=10)
        frame.pack(fill="both", expand=True)

        list_card = tk.Frame(frame, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1)
        list_card.pack(fill="both", expand=True, pady=(0, 8))

        cols = ("Name", "Email")
        self.tree = ttk.Treeview(list_card, columns=cols, show="headings", height=9)
        self.tree.heading("Name", text="Name")
        self.tree.heading("Email", text="Email")
        self.tree.column("Name", width=135)
        self.tree.column("Email", width=215)
        c_sb = theme.ModernScrollbar(list_card, command=self.tree.yview, trough_color=theme.BG_CARD)
        self.tree.configure(yscrollcommand=c_sb.set)
        c_sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda _e: self._pick_selected())

        add_row = tk.Frame(frame, bg=theme.BG_APP)
        add_row.pack(fill="x", pady=(0, 8))
        self.name_var = tk.StringVar()
        self.email_var = tk.StringVar()
        tk.Label(add_row, text="Name:", bg=theme.BG_APP, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).pack(side="left")
        ttk.Entry(add_row, textvariable=self.name_var, width=12, font=theme.FONT_SM).pack(side="left", padx=(3, 6))
        tk.Label(add_row, text="Email:", bg=theme.BG_APP, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).pack(side="left")
        ttk.Entry(add_row, textvariable=self.email_var, width=18, font=theme.FONT_SM).pack(side="left", padx=(3, 6))
        tk.Button(
            add_row,
            text="Add",
            bg=theme.ACCENT,
            fg=theme.TEXT_ON_ACCENT,
            relief="flat",
            bd=0,
            font=theme.FONT_SM,
            padx=8,
            pady=3,
            cursor="hand2",
            command=self._add_contact,
        ).pack(side="left")

        btn_row = tk.Frame(frame, bg=theme.BG_APP)
        btn_row.pack(fill="x")
        if self.on_pick:
            tk.Button(
                btn_row,
                text="Insert Selected",
                bg=theme.ACCENT,
                fg=theme.TEXT_ON_ACCENT,
                relief="flat",
                bd=0,
                font=theme.FONT_SM,
                padx=10,
                pady=4,
                cursor="hand2",
                command=self._pick_selected,
            ).pack(side="left")
        tk.Button(
            btn_row,
            text="Close",
            bg=theme.BG_HOVER,
            fg=theme.TEXT_PRIMARY,
            relief="flat",
            bd=0,
            font=theme.FONT_SM,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.win.destroy,
        ).pack(side="right")

    def _load(self):
        self.tree.delete(*self.tree.get_children())
        for name, addr in sorted(gmail_client.load_contacts().items(), key=lambda x: x[0].lower()):
            self.tree.insert("", "end", values=(name, addr))

    def _add_contact(self):
        name = self.name_var.get().strip()
        addr = self.email_var.get().strip()
        if not name or "@" not in addr:
            messagebox.showwarning("Invalid Contact", "Enter a valid Name and Email.", parent=self.win)
            return
        gmail_client.save_contact(name, addr)
        self.name_var.set("")
        self.email_var.set("")
        self._load()

    def _pick_selected(self):
        if not self.on_pick:
            return
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], "values")
        if len(vals) >= 2:
            self.on_pick(vals[1])
            self.win.destroy()


class ComposeWindow:
    def __init__(
        self,
        parent,
        icons: theme.IconRegistry,
        to_addr: str = "",
        cc_addr: str = "",
        subject: str = "",
        body: str = "",
        reply_context: dict[str, str] | None = None,
        reply_to_msg_id: str | None = None,
        on_sent=None,
    ):
        self.parent = parent
        self.icons = icons
        self.reply_context = reply_context
        self.reply_to_msg_id = reply_to_msg_id
        self.on_sent = on_sent
        self.attachments: list[str] = []

        self.win = tk.Toplevel(parent)
        self.win.title("New Message")
        self.win.geometry("640x530")
        self.win.minsize(540, 440)
        self.win.configure(bg=theme.BG_APP)
        theme.configure_ttk_styles(self.win)

        ico = app_config.get_resource_path(os.path.join("assets", "app_icon.ico"))
        if os.path.exists(ico):
            try:
                self.win.iconbitmap(ico)
            except Exception:
                pass

        self.to_var = tk.StringVar(value=to_addr)
        self.cc_var = tk.StringVar(value=cc_addr)
        self.bcc_var = tk.StringVar(value="")
        self.subj_var = tk.StringVar(value=subject)
        self.ai_prompt_var = tk.StringVar(value="")
        self.tone_var = tk.StringVar(value="Professional")
        self.status_var = tk.StringVar(value="Ctrl+Enter to send")

        self._build_ui()
        if body:
            self.body_text.insert("1.0", body)

        self.win.bind("<Control-Return>", lambda _e: self._send_mail())

    def _build_ui(self):
        outer = tk.Frame(self.win, bg=theme.BG_APP, padx=10, pady=8)
        outer.pack(fill="both", expand=True)

        sender_email, _, _ = gmail_client.get_credentials()
        hdr_card = tk.Frame(outer, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1, padx=8, pady=6)
        hdr_card.pack(fill="x", pady=(0, 6))
        hdr_card.columnconfigure(1, weight=1)

        tk.Label(hdr_card, text="From", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)
        tk.Label(hdr_card, text=sender_email or "(Not configured)", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=0, column=1, sticky="w", pady=2)

        tk.Label(hdr_card, text="To", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=1, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Entry(hdr_card, textvariable=self.to_var, font=theme.FONT_BODY).grid(row=1, column=1, sticky="ew", pady=2)
        btn_to, _ = theme.make_icon_button(hdr_card, self.icons, "contacts", "Pick Contact for To", lambda: self._pick_contact(self.to_var))
        btn_to.grid(row=1, column=2, padx=(4, 0), pady=2)

        tk.Label(hdr_card, text="CC", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=2, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Entry(hdr_card, textvariable=self.cc_var, font=theme.FONT_BODY).grid(row=2, column=1, sticky="ew", pady=2)
        btn_cc, _ = theme.make_icon_button(hdr_card, self.icons, "contacts", "Pick Contact for CC", lambda: self._pick_contact(self.cc_var))
        btn_cc.grid(row=2, column=2, padx=(4, 0), pady=2)

        tk.Label(hdr_card, text="BCC", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=3, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Entry(hdr_card, textvariable=self.bcc_var, font=theme.FONT_BODY).grid(row=3, column=1, sticky="ew", pady=2)
        btn_bcc, _ = theme.make_icon_button(hdr_card, self.icons, "contacts", "Pick Contact for BCC", lambda: self._pick_contact(self.bcc_var))
        btn_bcc.grid(row=3, column=2, padx=(4, 0), pady=2)

        tk.Label(hdr_card, text="Subject", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_SM).grid(row=4, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Entry(hdr_card, textvariable=self.subj_var, font=theme.FONT_BODY).grid(row=4, column=1, columnspan=2, sticky="ew", pady=2)

        ai_card = tk.Frame(outer, bg=theme.BG_SUBTLE, highlightbackground=theme.BORDER, highlightthickness=1, padx=8, pady=5)
        ai_card.pack(fill="x", pady=(0, 6))

        ai_bar = tk.Frame(ai_card, bg=theme.BG_SUBTLE)
        ai_bar.pack(fill="x")
        tk.Label(ai_bar, text="AI Assist:", bg=theme.BG_SUBTLE, fg=theme.ACCENT, font=theme.FONT_BOLD).pack(side="left", padx=(0, 6))
        ai_entry = ttk.Entry(ai_bar, textvariable=self.ai_prompt_var, font=theme.FONT_SM)
        ai_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ai_entry.bind("<Return>", lambda _e: self._generate_with_ai())
        ttk.Combobox(ai_bar, textvariable=self.tone_var, values=TONE_OPTIONS, width=11, state="readonly", font=theme.FONT_SM).pack(side="left", padx=(0, 6))
        self.ai_btn, _ = theme.make_icon_button(ai_bar, self.icons, "ai_write", "Generate / Rewrite Email with AI", self._generate_with_ai, primary=True)
        self.ai_btn.pack(side="left")

        if self.reply_context:
            quick_row = tk.Frame(ai_card, bg=theme.BG_SUBTLE)
            quick_row.pack(fill="x", pady=(4, 0))
            tk.Label(quick_row, text="Quick:", bg=theme.BG_SUBTLE, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="left", padx=(0, 4))
            for label, prompt_txt in QUICK_REPLY_PROMPTS:
                tk.Button(
                    quick_row,
                    text=label,
                    bg=theme.BG_CARD,
                    fg=theme.TEXT_PRIMARY,
                    activebackground=theme.BG_HOVER,
                    relief="flat",
                    bd=0,
                    highlightbackground=theme.BORDER,
                    highlightthickness=1,
                    font=theme.FONT_XS,
                    padx=6,
                    pady=2,
                    cursor="hand2",
                    command=lambda p=prompt_txt: self._quick_ai_reply(p),
                ).pack(side="left", padx=(0, 4))

        att_outer = tk.Frame(outer, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1, padx=6, pady=4)
        att_outer.pack(fill="x", pady=(0, 6))
        att_btn, _ = theme.make_icon_button(att_outer, self.icons, "attach", "Attach Files", self._add_attachments)
        att_btn.pack(side="left", padx=(0, 6))
        self.att_chips = tk.Frame(att_outer, bg=theme.BG_CARD)
        self.att_chips.pack(side="left", fill="x", expand=True)
        self._refresh_attachment_chips()

        body_card = tk.Frame(outer, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1)
        body_card.pack(fill="both", expand=True, pady=(0, 6))
        self.body_text = tk.Text(
            body_card,
            wrap="word",
            bg=theme.BG_CARD,
            fg=theme.TEXT_PRIMARY,
            insertbackground=theme.TEXT_PRIMARY,
            selectbackground=theme.BG_ACTIVE,
            selectforeground=theme.TEXT_PRIMARY,
            relief="flat",
            font=theme.FONT_BODY,
            padx=8,
            pady=8,
        )
        sb = theme.ModernScrollbar(body_card, command=self.body_text.yview, trough_color=theme.BG_CARD)
        self.body_text.configure(yscrollcommand=sb.set)
        self.body_text.bind("<MouseWheel>", lambda e: (self.body_text.yview_scroll(theme.scroll_units_from_delta(e.delta), "units"), "break")[1])
        sb.pack(side="right", fill="y")
        self.body_text.pack(side="left", fill="both", expand=True)

        footer = tk.Frame(outer, bg=theme.BG_APP)
        footer.pack(fill="x")
        tk.Label(footer, textvariable=self.status_var, bg=theme.BG_APP, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="left")

        discard_btn, _ = theme.make_icon_button(footer, self.icons, "clear", "Discard Draft", self.win.destroy, bg_normal=theme.BG_APP)
        discard_btn.pack(side="right", padx=(4, 0))
        self.draft_btn, _ = theme.make_icon_button(footer, self.icons, "draft", "Save to Gmail Drafts", self._save_draft, bg_normal=theme.BG_APP)
        self.draft_btn.pack(side="right", padx=(4, 0))
        self.send_btn, _ = theme.make_icon_button(footer, self.icons, "send", "Send Email (Ctrl+Enter)", self._send_mail, primary=True)
        self.send_btn.pack(side="right")

    def _pick_contact(self, target_var: tk.StringVar):
        def on_pick(addr: str):
            existing = target_var.get().strip()
            target_var.set(f"{existing}, {addr}" if existing else addr)

        ContactsDialog(self.win, on_pick=on_pick)

    def _add_attachments(self):
        paths = filedialog.askopenfilenames(parent=self.win, title="Select Files to Attach")
        if not paths:
            return
        for p in paths:
            if p not in self.attachments:
                self.attachments.append(p)
        self._refresh_attachment_chips()

    def _remove_attachment(self, path: str):
        if path in self.attachments:
            self.attachments.remove(path)
        self._refresh_attachment_chips()

    def _refresh_attachment_chips(self):
        for w in self.att_chips.winfo_children():
            w.destroy()
        if not self.attachments:
            tk.Label(self.att_chips, text="No attachments", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="left")
            return
        for p in self.attachments:
            path_obj = Path(p)
            sz = _format_size(path_obj.stat().st_size) if path_obj.exists() else "?"
            chip = tk.Button(
                self.att_chips,
                text=f"{path_obj.name} ({sz}) x",
                bg=theme.BG_SUBTLE,
                fg=theme.TEXT_PRIMARY,
                activebackground=theme.BG_HOVER,
                relief="flat",
                bd=0,
                font=theme.FONT_XS,
                padx=6,
                pady=2,
                cursor="hand2",
                command=lambda fp=p: self._remove_attachment(fp),
            )
            chip.pack(side="left", padx=2)
            theme.HoverTooltip(chip, f"Click to remove {path_obj.name}")

    def _quick_ai_reply(self, prompt_txt: str):
        self.ai_prompt_var.set(prompt_txt)
        self._generate_with_ai()

    def _generate_with_ai(self):
        instruction = self.ai_prompt_var.get().strip()
        if not instruction:
            messagebox.showinfo("AI Assist", "Type what you want the email to say first.", parent=self.win)
            return

        tone = self.tone_var.get().strip() or "Professional"
        existing_subj = self.subj_var.get().strip()
        existing_body = self.body_text.get("1.0", "end").strip()

        self.ai_btn.configure(state="disabled")
        self.status_var.set("Drafting with AI...")

        def worker():
            try:
                res = ai_assistant.draft_email_with_ai(
                    instruction=instruction,
                    tone=tone,
                    reply_context=self.reply_context,
                    existing_subject=existing_subj,
                    existing_body=existing_body,
                )
                self._dispatch_ui(lambda r=res: self._apply_ai_draft(r))
            except Exception as exc:
                err_msg = str(exc)
                self._dispatch_ui(lambda m=err_msg: self._on_ai_error(m))

        threading.Thread(target=worker, daemon=True).start()

    def _dispatch_ui(self, fn):
        try:
            self.parent.after(0, fn)
        except Exception:
            pass

    def _on_ai_error(self, err_msg: str):
        if not self.win.winfo_exists():
            return
        self.ai_btn.configure(state="normal")
        self.status_var.set("AI generation failed")
        messagebox.showerror("AI Error", err_msg, parent=self.win)

    def _apply_ai_draft(self, res: dict[str, str]):
        if not self.win.winfo_exists():
            return
        self.ai_btn.configure(state="normal")
        if res.get("subject") and (not self.subj_var.get().strip() or self.reply_context is None):
            self.subj_var.set(res["subject"])
        self.body_text.delete("1.0", "end")
        self.body_text.insert("1.0", res.get("body", ""))
        self.status_var.set("AI draft ready")

    def _send_mail(self):
        to_val = self.to_var.get().strip()
        cc_val = self.cc_var.get().strip()
        bcc_val = self.bcc_var.get().strip()
        if not (to_val or cc_val or bcc_val):
            messagebox.showwarning("Missing Recipient", "Enter at least one recipient in To, CC, or BCC.", parent=self.win)
            return

        subj = self.subj_var.get().strip()
        body = self.body_text.get("1.0", "end").rstrip()
        atts = list(self.attachments)

        self.send_btn.configure(state="disabled")
        self.draft_btn.configure(state="disabled")
        self.status_var.set("Sending...")

        def worker():
            try:
                gmail_client.send_email(
                    to_addrs=to_val,
                    cc_addrs=cc_val,
                    bcc_addrs=bcc_val,
                    subject=subj,
                    body=body,
                    attachments=atts,
                    reply_to_msg_id=self.reply_to_msg_id,
                )
                self._dispatch_ui(self._on_send_success)
            except Exception as exc:
                err_msg = str(exc)
                self._dispatch_ui(lambda m=err_msg: self._on_send_error(m))

        threading.Thread(target=worker, daemon=True).start()

    def _on_send_error(self, err_msg: str):
        if not self.win.winfo_exists():
            return
        self.send_btn.configure(state="normal")
        self.draft_btn.configure(state="normal")
        self.status_var.set("Send failed")
        messagebox.showerror("Send Error", err_msg, parent=self.win)

    def _on_send_success(self):
        if self.on_sent:
            self.on_sent()
        if self.win.winfo_exists():
            messagebox.showinfo("Sent", "Email sent successfully.", parent=self.win)
            self.win.destroy()

    def _save_draft(self):
        to_val = self.to_var.get().strip()
        cc_val = self.cc_var.get().strip()
        bcc_val = self.bcc_var.get().strip()
        subj = self.subj_var.get().strip()
        body = self.body_text.get("1.0", "end").rstrip()
        atts = list(self.attachments)

        self.draft_btn.configure(state="disabled")
        self.status_var.set("Saving draft...")

        def worker():
            try:
                gmail_client.save_draft(
                    to_addrs=to_val,
                    cc_addrs=cc_val,
                    bcc_addrs=bcc_val,
                    subject=subj,
                    body=body,
                    attachments=atts,
                )
                self._dispatch_ui(self._on_draft_saved)
            except Exception as exc:
                err_msg = str(exc)
                self._dispatch_ui(lambda m=err_msg: self._on_draft_error(m))

        threading.Thread(target=worker, daemon=True).start()

    def _on_draft_saved(self):
        if not self.win.winfo_exists():
            return
        self.draft_btn.configure(state="normal")
        self.status_var.set("Draft saved")

    def _on_draft_error(self, err_msg: str):
        if not self.win.winfo_exists():
            return
        self.draft_btn.configure(state="normal")
        self.status_var.set("Draft failed")
        messagebox.showerror("Draft Error", err_msg, parent=self.win)


class GmailManagerWindow:
    PAGE_SIZE = 40

    def __init__(self, root, on_open_settings=None):
        self.root = root
        self.on_open_settings = on_open_settings
        self.win: tk.Toplevel | None = None
        self.icons = theme.IconRegistry()

        self.current_folder = "Primary"
        self.current_filter = "All"
        self.current_limit = self.PAGE_SIZE
        self.custom_labels: list[str] = []
        self.emails: list[dict[str, Any]] = []
        self.email_by_uid: dict[str, dict[str, Any]] = {}
        self.selected_email: dict[str, Any] | None = None
        self.last_ai_summary = ""
        self.folder_buttons: dict[str, tk.Button] = {}
        self.filter_buttons: dict[str, tk.Button] = {}
        self._body_images: list[Any] = []
        self._render_token = 0
        self._last_body_width = 0
        self._resize_after_id: str | None = None
        self._auto_zoom = False
        self._zoom_level = 1.0
        self._base_content_w: float | None = None
        self._zoom_after_id: str | None = None
        self._zoom_recheck_id: str | None = None
        self._body_sb: theme.ModernScrollbar | None = None
        self._body_hsb: theme.ModernScrollbar | None = None
        self.zoom_btn: tk.Button | None = None
        self.sb_canvas: tk.Canvas | None = None
        self.tree: ttk.Treeview | None = None

    def show(self):
        theme.apply_theme()
        self.icons.clear()

        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            return

        win = tk.Toplevel(self.root)
        self.win = win
        win.title(f"Gmail Manager  -  {app_config.AUTHOR_NAME}")
        win.geometry("940x590")
        win.minsize(760, 480)
        win.configure(bg=theme.BG_APP)

        ico = app_config.get_resource_path(os.path.join("assets", "app_icon.ico"))
        if os.path.exists(ico):
            try:
                win.iconbitmap(ico)
            except Exception:
                pass

        self._init_ttk_styles(win)
        self._build_ui(win)
        self._bind_shortcuts(win)
        win.protocol("WM_DELETE_WINDOW", self.hide)

        self.custom_labels = gmail_client.get_cached_custom_labels()
        self._render_sidebar()
        self.refresh_labels()
        self.load_folder()

    def refresh_theme(self):
        theme.apply_theme()
        self.icons.clear()
        if self.win is None or not self.win.winfo_exists():
            return

        saved_search = self.search_var.get() if hasattr(self, "search_var") else ""
        saved_selected = self.selected_email
        saved_summary = self.last_ai_summary

        for child in self.win.winfo_children():
            child.destroy()

        self.win.configure(bg=theme.BG_APP)
        self._init_ttk_styles(self.win)
        self._build_ui(self.win)
        self.search_var.set(saved_search)
        self._render_sidebar()
        self._render_filtered_list()

        if saved_selected and saved_selected.get("uid") in self.email_by_uid and self.tree is not None:
            uid = saved_selected["uid"]
            if uid in self.tree.get_children():
                self.tree.selection_set(uid)
                self.tree.see(uid)
                self._on_select_email()
                if saved_summary:
                    self._show_ai_summary(saved_summary)

    def hide(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.destroy()
        self.win = None

    def open_compose(self):
        self.show()
        if self.win:
            ComposeWindow(self.win, self.icons, on_sent=lambda: self.load_folder(force_sync=True))

    def _init_ttk_styles(self, win):
        theme.configure_ttk_styles(win)

    def _bind_shortcuts(self, win):
        win.bind("<Control-n>", lambda _e: self.open_compose())
        win.bind("<Control-f>", lambda _e: self.search_entry.focus_set())
        win.bind("<F5>", lambda _e: self._refresh_all())
        win.bind("<Control-plus>", lambda _e: self._adjust_zoom(0.1))
        win.bind("<Control-equal>", lambda _e: self._adjust_zoom(0.1))
        win.bind("<Control-minus>", lambda _e: self._adjust_zoom(-0.1))
        win.bind("<Control-0>", lambda _e: self._reset_auto_zoom())
        win.bind("<MouseWheel>", self._on_window_mousewheel)
        win.bind("<Shift-MouseWheel>", lambda e: self._on_window_mousewheel(e, force_horizontal=True))

    def _build_ui(self, win):
        top = tk.Frame(win, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1, padx=8, pady=5)
        top.pack(fill="x")

        logo_png = app_config.get_resource_path(os.path.join("assets", "app_icon.png"))
        if os.path.exists(logo_png):
            try:
                self._hdr_logo = tk.PhotoImage(file=logo_png, master=win).subsample(11, 11)
                logo_lbl = tk.Label(top, image=self._hdr_logo, bg=theme.BG_CARD)
                logo_lbl.pack(side="left", padx=(0, 6))
            except Exception:
                pass

        tk.Label(top, text="Gmail Manager", bg=theme.BG_CARD, fg=theme.TEXT_PRIMARY, font=theme.FONT_TITLE).pack(side="left", padx=(0, 10))

        compose_btn, _ = theme.make_icon_button(top, self.icons, "compose", "Compose New Email (Ctrl+N)", self.open_compose, primary=True)
        compose_btn.pack(side="left", padx=(0, 10))

        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(top, textvariable=self.search_var, width=32, font=theme.FONT_SM)
        self.search_entry.pack(side="left", padx=(0, 4))
        self.search_entry.bind("<Return>", lambda _e: self.load_folder(force_sync=True))
        theme.HoverTooltip(self.search_entry, "Search mail (e.g. from:alex, is:unread)")

        btn_search, _ = theme.make_icon_button(top, self.icons, "search", "Search Mail", lambda: self.load_folder(force_sync=True))
        btn_search.pack(side="left", padx=1)
        btn_clear, _ = theme.make_icon_button(top, self.icons, "clear", "Clear Search", self._clear_search)
        btn_clear.pack(side="left", padx=1)
        btn_refresh, _ = theme.make_icon_button(top, self.icons, "refresh", "Check for New Mail (F5)", self._refresh_all)
        btn_refresh.pack(side="left", padx=(4, 0))

        self.status_var = tk.StringVar(value="Ready")
        btn_settings, _ = theme.make_icon_button(top, self.icons, "settings", "Settings", self._open_settings)
        btn_settings.pack(side="right", padx=(2, 0))
        btn_contacts, _ = theme.make_icon_button(top, self.icons, "contacts", "Contacts", lambda: ContactsDialog(win))
        btn_contacts.pack(side="right", padx=(2, 0))
        tk.Label(top, textvariable=self.status_var, bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="right", padx=(0, 10))

        body = tk.Frame(win, bg=theme.BG_APP, padx=8, pady=8)
        body.pack(fill="both", expand=True)

        sidebar_outer = tk.Frame(body, bg=theme.BG_SIDEBAR, highlightbackground=theme.BORDER, highlightthickness=1, width=152)
        sidebar_outer.pack(side="left", fill="y", padx=(0, 8))
        sidebar_outer.pack_propagate(False)

        self.sb_canvas = tk.Canvas(sidebar_outer, bg=theme.BG_SIDEBAR, highlightthickness=0, bd=0)
        sb_scroll = theme.ModernScrollbar(
            sidebar_outer,
            orient="vertical",
            command=self.sb_canvas.yview,
            trough_color=theme.BG_SIDEBAR,
        )
        self.sb_inner = tk.Frame(self.sb_canvas, bg=theme.BG_SIDEBAR, padx=6, pady=6)
        self.sb_canvas.bind("<MouseWheel>", self._on_window_mousewheel)
        self.sb_inner.bind("<MouseWheel>", self._on_window_mousewheel)
        self.sb_inner.bind("<Configure>", lambda _e: self.sb_canvas.configure(scrollregion=self.sb_canvas.bbox("all")))
        self.sb_win_id = self.sb_canvas.create_window((0, 0), window=self.sb_inner, anchor="nw")
        self.sb_canvas.bind("<Configure>", lambda e: self.sb_canvas.itemconfigure(self.sb_win_id, width=e.width))
        self.sb_canvas.configure(yscrollcommand=sb_scroll.set)

        self.sb_canvas.pack(side="left", fill="both", expand=True)
        sb_scroll.pack(side="right", fill="y")

        acct_email, _, _ = gmail_client.get_credentials()
        self.acct_lbl = tk.Label(
            sidebar_outer,
            text=acct_email or "Not signed in",
            bg=theme.BG_SIDEBAR,
            fg=theme.TEXT_SECONDARY,
            font=theme.FONT_XS,
            wraplength=134,
            anchor="w",
            padx=6,
            pady=4,
        )
        self.acct_lbl.pack(side="bottom", fill="x")

        paned = ttk.PanedWindow(body, orient="horizontal")
        paned.pack(side="left", fill="both", expand=True)

        left_pane = tk.Frame(paned, bg=theme.BG_APP)
        paned.add(left_pane, weight=1)

        toolbar_card = tk.Frame(left_pane, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1, padx=4, pady=3)
        toolbar_card.pack(fill="x", pady=(0, 6))

        act_row = tk.Frame(toolbar_card, bg=theme.BG_CARD)
        act_row.pack(fill="x")

        b_sel, _ = theme.make_icon_button(act_row, self.icons, "select_all", "Select All / None", self._toggle_select_all)
        b_sel.pack(side="left", padx=1)
        b_read, _ = theme.make_icon_button(act_row, self.icons, "read", "Mark as Read", lambda: self._bulk_read(True))
        b_read.pack(side="left", padx=1)
        b_unread, _ = theme.make_icon_button(act_row, self.icons, "unread", "Mark as Unread", lambda: self._bulk_read(False))
        b_unread.pack(side="left", padx=1)
        b_star, _ = theme.make_icon_button(act_row, self.icons, "star", "Toggle Star", self._toggle_star)
        b_star.pack(side="left", padx=1)
        b_arch, _ = theme.make_icon_button(act_row, self.icons, "archive", "Archive", self._archive_selected)
        b_arch.pack(side="left", padx=1)
        self.label_btn, _ = theme.make_icon_button(act_row, self.icons, "label", "Apply or Move to Label", self._open_label_menu)
        self.label_btn.pack(side="left", padx=1)
        b_spam, _ = theme.make_icon_button(act_row, self.icons, "spam", "Report Spam", self._spam_selected)
        b_spam.pack(side="left", padx=1)
        self.delete_btn, self.delete_tip = theme.make_icon_button(act_row, self.icons, "delete", "Move to Trash", self._delete_selected)
        self.delete_btn.pack(side="left", padx=1)
        b_inbox, _ = theme.make_icon_button(act_row, self.icons, "inbox", "Move to Inbox", self._move_to_inbox)
        b_inbox.pack(side="left", padx=1)

        for flt in ("All", "Unread", "Starred", "Files"):
            is_act = flt == self.current_filter
            fb = tk.Button(
                act_row,
                text=flt,
                bg=theme.BG_ACTIVE if is_act else theme.BG_SUBTLE,
                fg=theme.ACCENT if is_act else theme.TEXT_SECONDARY,
                activebackground=theme.BG_HOVER,
                relief="flat",
                bd=0,
                font=(theme.FONT_FAMILY, 8, "bold") if is_act else theme.FONT_XS,
                padx=6,
                pady=3,
                cursor="hand2",
                command=lambda x=flt: self._set_filter(x),
            )
            fb.pack(side="right", padx=1)
            self.filter_buttons[flt] = fb

        list_card = tk.Frame(left_pane, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1)
        list_card.pack(fill="both", expand=True)

        cols = ("star", "unread", "sender", "subject", "att", "date")
        self.tree = ttk.Treeview(list_card, columns=cols, show="headings", selectmode="extended")
        self.tree.heading("star", text="★")
        self.tree.heading("unread", text="")
        self.tree.heading("sender", text="From")
        self.tree.heading("subject", text="Subject")
        self.tree.heading("att", text="File")
        self.tree.heading("date", text="Date")

        self.tree.column("star", width=28, anchor="center", stretch=False)
        self.tree.column("unread", width=20, anchor="center", stretch=False)
        self.tree.column("sender", width=125)
        self.tree.column("subject", width=185)
        self.tree.column("att", width=34, anchor="center", stretch=False)
        self.tree.column("date", width=96, stretch=False)

        self.tree.tag_configure("unread", foreground=theme.TEXT_PRIMARY, font=(theme.FONT_FAMILY, 8, "bold"))
        self.tree.tag_configure("read", foreground=theme.TEXT_SECONDARY, font=theme.FONT_XS)

        tree_sb = theme.ModernScrollbar(list_card, command=self.tree.yview, trough_color=theme.BG_CARD)
        self.tree.configure(yscrollcommand=tree_sb.set)
        tree_sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select_email)
        self.tree.bind("<MouseWheel>", self._on_window_mousewheel)
        self.tree.bind("<Delete>", lambda _e: self._delete_selected())
        self.tree.bind("<Button-3>", self._on_tree_right_click)

        self.row_menu = tk.Menu(win, tearoff=0, bg=theme.BG_CARD, fg=theme.TEXT_PRIMARY, activebackground=theme.BG_ACTIVE)
        self.row_menu.add_command(label="Reply", command=lambda: self._reply(False))
        self.row_menu.add_command(label="Reply All", command=lambda: self._reply(True))
        self.row_menu.add_command(label="Forward", command=self._forward)
        self.row_menu.add_separator()
        self.row_menu.add_command(label="AI Summary", command=self._summarize_selected)
        self.row_menu.add_command(label="Read Aloud", command=self._speak_selected)
        self.row_menu.add_separator()
        self.row_menu.add_command(label="Mark Read", command=lambda: self._bulk_read(True))
        self.row_menu.add_command(label="Mark Unread", command=lambda: self._bulk_read(False))
        self.row_menu.add_command(label="Toggle Star", command=self._toggle_star)
        self.row_menu.add_command(label="Archive", command=self._archive_selected)
        self.row_menu.add_command(label="Delete", command=self._delete_selected)

        list_footer = tk.Frame(left_pane, bg=theme.BG_APP, pady=4)
        list_footer.pack(fill="x")
        tk.Label(list_footer, text="Ctrl+N Compose  |  Ctrl+F Search  |  F5 Refresh", bg=theme.BG_APP, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="left")
        self.load_more_btn = tk.Button(
            list_footer,
            text="Load More (+40)",
            bg=theme.BG_CARD,
            fg=theme.TEXT_PRIMARY,
            activebackground=theme.BG_HOVER,
            relief="flat",
            bd=0,
            highlightbackground=theme.BORDER,
            highlightthickness=1,
            font=theme.FONT_XS,
            padx=8,
            pady=2,
            cursor="hand2",
            command=self._load_more,
        )
        self.load_more_btn.pack(side="right")

        right_pane = tk.Frame(paned, bg=theme.BG_CARD, highlightbackground=theme.BORDER, highlightthickness=1, padx=12, pady=10)
        paned.add(right_pane, weight=2)

        self.subj_lbl = tk.Label(
            right_pane,
            text="Select a message to read",
            bg=theme.BG_CARD,
            fg=theme.TEXT_PRIMARY,
            font=theme.FONT_SUBJ,
            anchor="w",
            justify="left",
            wraplength=480,
        )
        self.subj_lbl.pack(anchor="w", fill="x")
        self.meta_lbl = tk.Label(
            right_pane,
            text="",
            bg=theme.BG_CARD,
            fg=theme.TEXT_SECONDARY,
            font=theme.FONT_XS,
            anchor="w",
            justify="left",
            wraplength=480,
        )
        self.meta_lbl.pack(anchor="w", fill="x", pady=(2, 6))

        def _on_right_resize(event):
            wrap_w = max(280, event.width - 28)
            self.subj_lbl.configure(wraplength=wrap_w)
            self.meta_lbl.configure(wraplength=wrap_w)

        right_pane.bind("<Configure>", _on_right_resize)

        read_actions = tk.Frame(right_pane, bg=theme.BG_SUBTLE, padx=4, pady=3)
        read_actions.pack(fill="x", pady=(0, 6))

        b_rep, _ = theme.make_icon_button(read_actions, self.icons, "reply", "Reply", lambda: self._reply(False), bg_normal=theme.BG_SUBTLE)
        b_rep.pack(side="left", padx=1)
        b_repa, _ = theme.make_icon_button(read_actions, self.icons, "reply_all", "Reply All", lambda: self._reply(True), bg_normal=theme.BG_SUBTLE)
        b_repa.pack(side="left", padx=1)
        b_fwd, _ = theme.make_icon_button(read_actions, self.icons, "forward", "Forward", self._forward, bg_normal=theme.BG_SUBTLE)
        b_fwd.pack(side="left", padx=(1, 8))

        self.ai_sum_btn, _ = theme.make_icon_button(read_actions, self.icons, "ai_summary", "Generate AI Summary", self._summarize_selected, bg_normal=theme.BG_SUBTLE)
        self.ai_sum_btn.pack(side="left", padx=1)
        b_spk, _ = theme.make_icon_button(read_actions, self.icons, "speak", "Read Aloud", self._speak_selected, bg_normal=theme.BG_SUBTLE)
        b_spk.pack(side="left", padx=1)

        self.html_btn, _ = theme.make_icon_button(read_actions, self.icons, "html", "Open Original HTML in Browser", self._view_html_in_browser, bg_normal=theme.BG_SUBTLE)
        self.html_btn.pack(side="right", padx=1)

        if HtmlFrame is not None:
            zoom_bar = tk.Frame(read_actions, bg=theme.BG_SUBTLE)
            zoom_bar.pack(side="right", padx=(0, 8))
            btn_z_in = tk.Button(
                zoom_bar,
                text="+",
                bg=theme.BG_CARD,
                fg=theme.TEXT_PRIMARY,
                activebackground=theme.BG_HOVER,
                relief="flat",
                bd=0,
                font=theme.FONT_XS,
                padx=6,
                pady=2,
                cursor="hand2",
                command=lambda: self._adjust_zoom(0.1),
            )
            btn_z_in.pack(side="right", padx=(2, 0))
            theme.HoverTooltip(btn_z_in, "Zoom In (Ctrl++)")

            self.zoom_btn = tk.Button(
                zoom_bar,
                text="Fit",
                bg=theme.BG_CARD,
                fg=theme.TEXT_SECONDARY,
                activebackground=theme.BG_HOVER,
                relief="flat",
                bd=0,
                font=theme.FONT_XS,
                padx=6,
                pady=2,
                cursor="hand2",
                command=self._reset_auto_zoom,
            )
            self.zoom_btn.pack(side="right", padx=(2, 0))
            theme.HoverTooltip(self.zoom_btn, "Auto-fit mail to viewer width (Ctrl+0)")

            btn_z_out = tk.Button(
                zoom_bar,
                text="-",
                bg=theme.BG_CARD,
                fg=theme.TEXT_PRIMARY,
                activebackground=theme.BG_HOVER,
                relief="flat",
                bd=0,
                font=theme.FONT_XS,
                padx=6,
                pady=2,
                cursor="hand2",
                command=lambda: self._adjust_zoom(-0.1),
            )
            btn_z_out.pack(side="right")
            theme.HoverTooltip(btn_z_out, "Zoom Out (Ctrl+-)")

        self.att_frame = tk.Frame(right_pane, bg=theme.BG_CARD)
        self.att_frame.pack(fill="x", pady=(0, 4))

        self.ai_box_frame = tk.Frame(right_pane, bg=theme.BG_SUBTLE, highlightbackground=theme.BORDER, highlightthickness=1, padx=8, pady=6)
        ai_hdr = tk.Frame(self.ai_box_frame, bg=theme.BG_SUBTLE)
        ai_hdr.pack(fill="x", pady=(0, 3))
        tk.Label(ai_hdr, text="AI Summary", bg=theme.BG_SUBTLE, fg=theme.ACCENT, font=theme.FONT_BOLD).pack(side="left")
        b_ai_close, _ = theme.make_icon_button(ai_hdr, self.icons, "clear", "Close Summary", lambda: self.ai_box_frame.pack_forget(), bg_normal=theme.BG_SUBTLE)
        b_ai_close.pack(side="right")
        b_ai_spk, _ = theme.make_icon_button(ai_hdr, self.icons, "speak", "Speak Summary", self._speak_ai_only, bg_normal=theme.BG_SUBTLE)
        b_ai_spk.pack(side="right", padx=2)

        self.ai_text = tk.Text(
            self.ai_box_frame,
            height=5,
            wrap="word",
            bg=theme.BG_SUBTLE,
            fg=theme.TEXT_PRIMARY,
            selectbackground=theme.BG_ACTIVE,
            selectforeground=theme.TEXT_PRIMARY,
            relief="flat",
            font=theme.FONT_SM,
            padx=2,
            pady=2,
        )
        self.ai_text.pack(fill="x")

        self.body_wrap = tk.Frame(right_pane, bg=theme.BG_CARD)
        self.body_wrap.pack(fill="both", expand=True)
        self.body_html = None
        self.body_view = None
        self._body_hsb = None

        if HtmlFrame is not None:
            self.body_html = HtmlFrame(
                self.body_wrap,
                messages_enabled=False,
                vertical_scrollbar=False,
                horizontal_scrollbar=False,
                on_link_click=lambda url: webbrowser.open(url),
                request_func=mail_formatter.fetch_html_resource,
                javascript_enabled=False,
                stylesheets_enabled=True,
                images_enabled=True,
                caches_enabled=True,
                dark_theme_enabled=False,
                image_inversion_enabled=False,
                ignore_invalid_images=True,
                crash_prevention_enabled=True,
                request_timeout=8,
                zoom=1.0,
                fontscale=0.95,
                selected_text_highlight_color=theme.BG_ACTIVE,
                selected_text_color=theme.TEXT_PRIMARY,
            )
            try:
                self.body_html.html.configure(background=theme.BG_CARD)
            except Exception:
                pass
            body_hsb = theme.ModernScrollbar(
                self.body_wrap,
                command=self.body_html.html.xview,
                orient="horizontal",
                trough_color=theme.BG_CARD,
            )
            body_sb = theme.ModernScrollbar(
                self.body_wrap,
                command=self.body_html.html.yview,
                trough_color=theme.BG_CARD,
            )
            self._body_sb = body_sb
            self._body_hsb = body_hsb
            self.body_html.html.configure(yscrollcommand=body_sb.set, xscrollcommand=body_hsb.set)

            self.body_html.html.bind("<MouseWheel>", self._on_window_mousewheel)
            self.body_html.bind("<MouseWheel>", self._on_window_mousewheel)
            self.body_html.html.bind("<Shift-MouseWheel>", lambda e: self._on_window_mousewheel(e, force_horizontal=True))
            self.body_html.bind("<Shift-MouseWheel>", lambda e: self._on_window_mousewheel(e, force_horizontal=True))
            self.body_wrap.bind("<Configure>", self._on_html_container_resize)
            body_hsb.pack(side="bottom", fill="x")
            body_sb.pack(side="right", fill="y")
            self.body_html.pack(side="left", fill="both", expand=True)
        else:
            self.body_view = tk.Text(
                self.body_wrap,
                wrap="word",
                bg=theme.BG_CARD,
                fg=theme.TEXT_PRIMARY,
                selectbackground=theme.BG_ACTIVE,
                selectforeground=theme.TEXT_PRIMARY,
                relief="flat",
                font=theme.FONT_BODY,
                padx=12,
                pady=8,
                spacing1=1,
                spacing2=2,
                spacing3=2,
            )
            body_sb = theme.ModernScrollbar(self.body_wrap, command=self.body_view.yview, trough_color=theme.BG_CARD)
            self._body_sb = body_sb
            self.body_view.configure(yscrollcommand=body_sb.set)
            body_sb.pack(side="right", fill="y")
            self.body_view.pack(side="left", fill="both", expand=True)
            self.body_view.configure(state="disabled")
            self.body_view.bind("<MouseWheel>", self._on_window_mousewheel)
            self.body_view.bind("<Configure>", self._on_body_resize)

    def _render_sidebar(self):
        for w in self.sb_inner.winfo_children():
            w.destroy()
        self.folder_buttons.clear()

        def add_section(title: str):
            tk.Label(
                self.sb_inner,
                text=title,
                bg=theme.BG_SIDEBAR,
                fg=theme.TEXT_SECONDARY,
                font=(theme.FONT_FAMILY, 7, "bold"),
                anchor="w",
                padx=4,
                pady=4,
            ).pack(fill="x", pady=(4, 1))

        def add_item(label: str):
            active = label == self.current_folder
            btn = tk.Button(
                self.sb_inner,
                text=label,
                bg=theme.BG_ACTIVE if active else theme.BG_SIDEBAR,
                fg=theme.ACCENT if active else theme.TEXT_PRIMARY,
                activebackground=theme.BG_HOVER,
                relief="flat",
                bd=0,
                anchor="w",
                font=(theme.FONT_FAMILY, 8, "bold") if active else theme.FONT_SM,
                padx=8,
                pady=4,
                cursor="hand2",
                command=lambda f=label: self._switch_folder(f),
            )
            btn.pack(fill="x", pady=1)
            btn.bind("<Enter>", lambda _e, b=btn, f=label: b.configure(bg=theme.BG_HOVER) if f != self.current_folder else None, add="+")
            btn.bind("<Leave>", lambda _e, b=btn, f=label: b.configure(bg=theme.BG_ACTIVE if f == self.current_folder else theme.BG_SIDEBAR), add="+")
            btn.bind("<MouseWheel>", self._on_window_mousewheel, add="+")
            self.folder_buttons[label] = btn

        add_section("CATEGORIES")
        for f in gmail_client.FOLDER_LIST[:4]:
            add_item(f)

        add_section("MAILBOXES")
        for f in gmail_client.FOLDER_LIST[4:]:
            add_item(f)

        if self.custom_labels:
            add_section("LABELS")
            for lbl in self.custom_labels:
                add_item(lbl)

    def _open_settings(self):
        if self.on_open_settings:
            self.on_open_settings()

    def _clear_search(self):
        self.search_var.set("")
        self.current_limit = self.PAGE_SIZE
        self.load_folder(force_sync=False)

    def _refresh_all(self):
        self.refresh_labels()
        self.load_folder(force_sync=True)

    def _run_on_ui(self, fn) -> None:
        try:
            self.root.after(0, fn)
        except Exception:
            pass

    def refresh_labels(self):
        if not gmail_client.is_configured():
            return

        def worker():
            try:
                labels = gmail_client.list_custom_labels()
                self._run_on_ui(lambda ls=labels: self._apply_custom_labels(ls))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _apply_custom_labels(self, labels: list[str]):
        if not self.win or not self.win.winfo_exists():
            return
        if labels != self.custom_labels:
            self.custom_labels = labels
            self._render_sidebar()

    def _switch_folder(self, folder_name: str):
        self.current_folder = folder_name
        self.current_limit = self.PAGE_SIZE
        for name, btn in self.folder_buttons.items():
            active = name == folder_name
            btn.configure(
                bg=theme.BG_ACTIVE if active else theme.BG_SIDEBAR,
                fg=theme.ACCENT if active else theme.TEXT_PRIMARY,
                font=(theme.FONT_FAMILY, 8, "bold") if active else theme.FONT_SM,
            )
        self.delete_tip.set_text("Delete Forever" if folder_name in ("Trash", "Spam") else "Move to Trash")
        self.load_folder(force_sync=False)

    def _set_filter(self, flt: str):
        self.current_filter = flt
        for name, btn in self.filter_buttons.items():
            act = name == flt
            btn.configure(
                bg=theme.BG_ACTIVE if act else theme.BG_SUBTLE,
                fg=theme.ACCENT if act else theme.TEXT_SECONDARY,
                font=(theme.FONT_FAMILY, 8, "bold") if act else theme.FONT_XS,
            )
        self._render_filtered_list()

    def _toggle_select_all(self):
        tree = self.tree
        if tree is None:
            return
        all_ids = tree.get_children()
        if not all_ids:
            return
        if len(tree.selection()) == len(all_ids):
            tree.selection_remove(*all_ids)
        else:
            tree.selection_set(all_ids)

    def _load_more(self):
        self.current_limit += self.PAGE_SIZE
        self.load_folder(force_sync=True)

    def refresh_folder(self):
        self.load_folder(force_sync=True)

    def load_folder(self, force_sync: bool = False):
        if not self.win or not self.win.winfo_exists():
            return
        acct_email, _, _ = gmail_client.get_credentials()
        self.acct_lbl.configure(text=acct_email or "Not signed in")
        if not gmail_client.is_configured():
            self.status_var.set("Configure account in Settings")
            return

        folder = self.current_folder
        query = self.search_var.get().strip()
        limit = self.current_limit

        # 1. Show locally cached messages immediately without waiting on network
        cached = gmail_client.get_cached_folder_emails(folder_label=folder, search_query=query, limit=limit)
        if cached:
            self._populate_list(folder, cached, status_suffix="checking new...")
        else:
            self.status_var.set(f"Loading {folder}...")

        # 2. Delta-sync in background: only downloads new UIDs not yet cached
        def worker():
            try:
                items, new_cnt = gmail_client.sync_folder_emails(
                    folder_label=folder,
                    search_query=query,
                    limit=limit,
                )
                suffix = f"+{new_cnt} new" if new_cnt > 0 else "synced"

                def apply_sync():
                    if self.win and self.win.winfo_exists() and self.current_folder == folder and self.search_var.get().strip() == query:
                        self._populate_list(folder, items, status_suffix=suffix)

                self._run_on_ui(apply_sync)
            except Exception as exc:
                err_msg = str(exc)
                self._run_on_ui(lambda m=err_msg: self._on_load_error(m, had_cache=bool(cached)))

        if force_sync or not cached or not query:
            threading.Thread(target=worker, daemon=True).start()

    def _on_load_error(self, err_msg: str, had_cache: bool):
        if not self.win or not self.win.winfo_exists():
            return
        self.status_var.set("Offline / sync failed")
        if not had_cache:
            messagebox.showerror("Gmail Error", err_msg, parent=self.win)

    def _populate_list(self, folder: str, items: list[dict[str, Any]], status_suffix: str = ""):
        tree = self.tree
        if not self.win or not self.win.winfo_exists() or tree is None:
            return
        prev_sel = tree.selection()
        self.emails = items
        self.email_by_uid = {m["uid"]: m for m in items}
        self._render_filtered_list()
        if prev_sel:
            keep = [u for u in prev_sel if tree.exists(u)]
            if keep:
                tree.selection_set(keep)
        unread_cnt = sum(1 for m in items if not m["is_read"])
        extra = f" • {status_suffix}" if status_suffix else ""
        self.status_var.set(f"{folder}: {len(items)} ({unread_cnt} unread){extra}")

    def _render_filtered_list(self):
        tree = self.tree
        if tree is None:
            return
        tree.delete(*tree.get_children())
        flt = self.current_filter
        for mail in self.emails:
            if flt == "Unread" and mail["is_read"]:
                continue
            if flt == "Starred" and not mail["is_starred"]:
                continue
            if flt == "Files" and not mail["attachments"]:
                continue

            star = "★" if mail["is_starred"] else "☆"
            unread_dot = "" if mail["is_read"] else "●"
            att_mark = f"{len(mail['attachments'])}" if mail["attachments"] else ""
            tag = "read" if mail["is_read"] else "unread"
            tree.insert(
                "",
                "end",
                iid=mail["uid"],
                values=(star, unread_dot, mail["sender"][:36], mail["subject"][:70], att_mark, mail["date"]),
                tags=(tag,),
            )

    def _on_tree_right_click(self, event):
        tree = self.tree
        if tree is None:
            return
        row_id = tree.identify_row(event.y)
        if row_id:
            if row_id not in tree.selection():
                tree.selection_set(row_id)
            self.row_menu.tk_popup(event.x_root, event.y_root)

    def _open_label_menu(self):
        uids = self._get_selected_uids()
        win = self.win
        if win is None:
            return
        if not uids:
            messagebox.showinfo("Labels", "Select one or more emails first.", parent=win)
            return
        if not self.custom_labels:
            messagebox.showinfo("Labels", "No custom Gmail labels found in your account.", parent=win)
            return

        menu = tk.Menu(self.win, tearoff=0, bg=theme.BG_CARD, fg=theme.TEXT_PRIMARY, activebackground=theme.BG_ACTIVE)
        copy_sub = tk.Menu(menu, tearoff=0, bg=theme.BG_CARD, fg=theme.TEXT_PRIMARY, activebackground=theme.BG_ACTIVE)
        move_sub = tk.Menu(menu, tearoff=0, bg=theme.BG_CARD, fg=theme.TEXT_PRIMARY, activebackground=theme.BG_ACTIVE)
        for lbl in self.custom_labels:
            copy_sub.add_command(label=lbl, command=lambda t=lbl: self._apply_label_action(t, move=False))
            move_sub.add_command(label=lbl, command=lambda t=lbl: self._apply_label_action(t, move=True))
        menu.add_cascade(label="Add Label (Keep here)", menu=copy_sub)
        menu.add_cascade(label="Move to Label", menu=move_sub)

        x = self.label_btn.winfo_rootx()
        y = self.label_btn.winfo_rooty() + self.label_btn.winfo_height()
        menu.tk_popup(x, y)

    def _apply_label_action(self, target_label: str, move: bool):
        self._run_bulk_action(
            f"{'Moving' if move else 'Labeling'} -> {target_label}...",
            lambda folder, uids: gmail_client.apply_label(folder, uids, target_label, move=move),
            reload_after=move,
        )

    def _get_selected_uids(self) -> list[str]:
        if self.tree is None:
            return []
        return list(self.tree.selection())

    def _on_select_email(self, _event=None):
        sel = self._get_selected_uids()
        if not sel:
            return
        mail = self.email_by_uid.get(sel[0])
        if not mail:
            return
        self.selected_email = mail
        self.last_ai_summary = ""
        self.ai_box_frame.pack_forget()
        self._render_token += 1

        self.subj_lbl.configure(text=mail["subject"])
        meta = f"From: {mail['sender']}  |  {mail['date']}"
        if mail.get("to"):
            meta += f"\nTo: {mail['to']}"
        if mail.get("cc"):
            meta += f"  |  CC: {mail['cc']}"
        self.meta_lbl.configure(text=meta)

        self.html_btn.configure(state="normal" if mail.get("html") else "disabled")

        for w in self.att_frame.winfo_children():
            w.destroy()
        if mail["attachments"]:
            tk.Label(self.att_frame, text="Files:", bg=theme.BG_CARD, fg=theme.TEXT_SECONDARY, font=theme.FONT_XS).pack(side="left", padx=(0, 4))
            for att in mail["attachments"]:
                chip_box = tk.Frame(self.att_frame, bg=theme.BG_SUBTLE, highlightbackground=theme.BORDER, highlightthickness=1)
                chip_box.pack(side="left", padx=2, pady=1)

                lbl = f"{att['filename']} ({_format_size(att['size'])})"
                open_b = tk.Button(
                    chip_box,
                    text=lbl,
                    bg=theme.BG_SUBTLE,
                    fg=theme.TEXT_PRIMARY,
                    activebackground=theme.BG_HOVER,
                    relief="flat",
                    bd=0,
                    font=theme.FONT_XS,
                    padx=6,
                    pady=2,
                    cursor="hand2",
                    command=lambda u=mail["uid"], f=mail["folder"], a=att: self._open_attachment(f, u, a),
                )
                open_b.pack(side="left")
                theme.HoverTooltip(open_b, f"Click to open {att['filename']}")

                save_b = tk.Button(
                    chip_box,
                    text="↓",
                    bg=theme.BG_SUBTLE,
                    fg=theme.ACCENT,
                    activebackground=theme.BG_HOVER,
                    relief="flat",
                    bd=0,
                    font=(theme.FONT_FAMILY, 8, "bold"),
                    padx=4,
                    pady=2,
                    cursor="hand2",
                    command=lambda u=mail["uid"], f=mail["folder"], a=att: self._download_attachment(f, u, a),
                )
                save_b.pack(side="left")
                theme.HoverTooltip(save_b, f"Save {att['filename']} to folder")

        self._render_body_view(mail)

        if not mail["is_read"] and self.tree is not None:
            mail["is_read"] = True
            self.tree.item(mail["uid"], values=(
                "★" if mail["is_starred"] else "☆",
                "",
                mail["sender"][:36],
                mail["subject"][:70],
                f"{len(mail['attachments'])}" if mail["attachments"] else "",
                mail["date"],
            ), tags=("read",))
            threading.Thread(
                target=gmail_client.set_read_status,
                args=(mail["folder"], [mail["uid"]], True),
                daemon=True,
            ).start()

    def _is_descendant(self, widget: tk.Misc | None, ancestor: tk.Misc | None) -> bool:
        cur = widget
        while cur is not None:
            if cur is ancestor:
                return True
            cur = getattr(cur, "master", None)
        return False

    def _on_window_mousewheel(self, event, force_horizontal: bool = False):
        if not self.win or not self.win.winfo_exists():
            return
        units = theme.scroll_units_from_delta(getattr(event, "delta", 0))
        if not units:
            return
        is_shift = force_horizontal or bool(getattr(event, "state", 0) & 0x0001)
        try:
            target = self.win.winfo_containing(event.x_root, event.y_root)
        except Exception:
            target = event.widget

        if self.body_html is not None and self._is_descendant(target, self.body_wrap):
            try:
                if is_shift:
                    self.body_html.html.xview_scroll(units, "units")
                else:
                    self.body_html.html.yview_scroll(units, "units")
            except Exception:
                pass
            return "break"
        if self.body_view is not None and self._is_descendant(target, self.body_wrap):
            try:
                if is_shift:
                    self.body_view.xview_scroll(units, "units")
                else:
                    self.body_view.yview_scroll(units, "units")
            except Exception:
                pass
            return "break"
        if self.tree is not None and self._is_descendant(target, self.tree.master):
            try:
                self.tree.yview_scroll(units, "units")
            except Exception:
                pass
            return "break"
        if self.sb_canvas is not None and self._is_descendant(target, self.sb_canvas.master):
            try:
                self.sb_canvas.yview_scroll(units, "units")
            except Exception:
                pass
            return "break"

    def _update_zoom_label(self):
        if self.zoom_btn is not None and self.zoom_btn.winfo_exists():
            pct = round(self._zoom_level * 100)
            self.zoom_btn.configure(text=f"Fit {pct}%" if self._auto_zoom else f"{pct}%")

    def _sync_html_scrollbars(self):
        if self.body_html is None:
            return
        try:
            if self._body_sb is not None:
                self._body_sb.set(*self.body_html.html.yview())
            if self._body_hsb is not None:
                self._body_hsb.set(*self.body_html.html.xview())
        except Exception:
            pass

    def _apply_html_zoom(self, zoom_val: float):
        if self.body_html is None or not self.body_html.winfo_exists():
            return
        z = round(max(0.42, min(1.6, zoom_val)), 2)
        self._zoom_level = z
        try:
            if abs(float(self.body_html.cget("zoom") or 1.0) - z) >= 0.015:
                self.body_html.configure(zoom=z)
            self._sync_html_scrollbars()
        except Exception:
            pass
        self._update_zoom_label()

    def _adjust_zoom(self, delta: float):
        if self.body_html is None:
            return
        self._auto_zoom = False
        self._apply_html_zoom(self._zoom_level + delta)

    def _reset_auto_zoom(self):
        self._auto_zoom = True
        self._base_content_w = None
        if self.body_html is not None and self.body_html.winfo_exists():
            try:
                self.body_html.configure(zoom=1.0)
            except Exception:
                pass
            self._fit_html_zoom()

    def _fit_html_zoom(self):
        self._zoom_after_id = None
        if self.body_html is None or not self.win or not self.win.winfo_exists():
            return
        if not self._auto_zoom:
            return
        pane_w = self.body_html.winfo_width()
        if pane_w <= 120 and self.body_wrap is not None:
            pane_w = self.body_wrap.winfo_width() - 12
        if pane_w <= 120:
            return
        try:
            bbox = self.body_html.html.bbox()
            if bbox and len(bbox) == 4:
                cur_z = float(self.body_html.cget("zoom") or 1.0)
                measured_w = max(1.0, (float(bbox[2]) - float(bbox[0])) / max(0.25, cur_z))
                if self._base_content_w is None or measured_w > self._base_content_w + 8:
                    self._base_content_w = measured_w
        except Exception:
            pass

        if self._base_content_w and self._base_content_w > pane_w:
            fit_z = max(0.45, min(1.0, ((pane_w - 6) / self._base_content_w) * 0.98))
        else:
            fit_z = 1.0
        self._apply_html_zoom(fit_z)

    def _on_html_container_resize(self, _event=None):
        if self.body_html is None or not self._auto_zoom or not self.selected_email:
            return
        if self._zoom_after_id is not None:
            try:
                self.body_html.after_cancel(self._zoom_after_id)
            except Exception:
                pass
        self._zoom_after_id = self.body_html.after(120, self._fit_html_zoom)

    def _render_body_view(self, mail: dict[str, Any]):
        if not self.win or not self.win.winfo_exists():
            return
        if self.body_html is not None:
            self._base_content_w = None
            if self._zoom_after_id is not None:
                try:
                    self.body_html.after_cancel(self._zoom_after_id)
                except Exception:
                    pass
                self._zoom_after_id = None
            if self._zoom_recheck_id is not None:
                try:
                    self.body_html.after_cancel(self._zoom_recheck_id)
                except Exception:
                    pass
                self._zoom_recheck_id = None

            if self._auto_zoom:
                try:
                    self.body_html.configure(zoom=1.0)
                    self._zoom_level = 1.0
                except Exception:
                    pass

            html_doc = mail_formatter.prepare_html_document(mail)
            self.body_html.load_html(html_doc)
            try:
                self.body_html.html.yview_moveto(0.0)
                self.body_html.html.xview_moveto(0.0)
                self._sync_html_scrollbars()
            except Exception:
                pass
            self._update_zoom_label()
            self._zoom_after_id = self.body_html.after(120, self._sync_html_scrollbars)
            self._zoom_recheck_id = self.body_html.after(800, self._sync_html_scrollbars)
            return
        if self.body_view is not None:
            w = self.body_view.winfo_width()
            viewport_w = max(340, w - 36) if w > 160 else 440
            self._last_body_width = w
            mail_formatter.render_email_body(
                self.body_view,
                mail,
                self._body_images,
                self._render_token,
                lambda: self._render_token,
                viewport_width=viewport_w,
                on_image_open=self._open_inline_image_preview,
            )

    def _on_body_resize(self, event):
        if self.body_view is None or not self.selected_email or event.width <= 160:
            return
        if self._last_body_width and abs(event.width - self._last_body_width) < 40:
            return
        if self._resize_after_id is not None:
            try:
                self.body_view.after_cancel(self._resize_after_id)
            except Exception:
                pass
        self._resize_after_id = self.body_view.after(180, self._rerender_current_on_resize)

    def _rerender_current_on_resize(self):
        self._resize_after_id = None
        if self.selected_email and self.win and self.win.winfo_exists():
            self._render_token += 1
            self._render_body_view(self.selected_email)

    def _open_inline_image_preview(self, img_path: Path, title: str):
        if not self.win or not self.win.winfo_exists() or not img_path.exists():
            return
        AttachmentPreviewDialog(
            self.win,
            img_path,
            title,
            on_save_as=lambda p=img_path, t=title: self._save_local_image(p, t),
        )

    def _save_local_image(self, src_path: Path, title: str):
        if not self.win or not src_path.exists():
            return
        ext = src_path.suffix or ".png"
        base = re.sub(r'[<>:"/\\|?*]+', "_", title).strip() or "image"
        if not Path(base).suffix:
            base = f"{base}{ext}"
        save_to = filedialog.asksaveasfilename(
            parent=self.win,
            initialfile=base,
            defaultextension=ext,
            filetypes=[(f"{ext.upper().lstrip('.')} file", f"*{ext}"), ("All files", "*.*")],
            title="Save Image",
        )
        if not save_to:
            return
        dest = Path(save_to)
        if not dest.suffix:
            dest = dest.with_suffix(ext)
        shutil.copy2(src_path, dest)
        messagebox.showinfo("Saved", f"Image saved to:\n{dest}", parent=self.win)

    def _view_html_in_browser(self):
        if not self.selected_email or not self.selected_email.get("html"):
            return
        raw_html = self.selected_email["html"]
        cids = self.selected_email.get("inline_cids") or {}
        for cid, local_path in cids.items():
            if os.path.exists(local_path):
                uri = Path(local_path).as_uri()
                raw_html = re.sub(rf"cid:{re.escape(cid)}", uri, raw_html, flags=re.IGNORECASE)

        fd, path = tempfile.mkstemp(suffix=".html", prefix="gmail_preview_")
        os.close(fd)
        Path(path).write_text(raw_html, encoding="utf-8", errors="replace")
        webbrowser.open(Path(path).as_uri())

    def _open_attachment(self, folder: str, uid: str, att: dict[str, Any]):
        if not self.win:
            return
        self.status_var.set(f"Opening {att['filename']}...")

        def worker():
            try:
                cached_path = gmail_client.fetch_attachment_to_cache(
                    folder,
                    uid,
                    att["index"],
                    att["filename"],
                    att.get("content_type", ""),
                )
                self._run_on_ui(lambda p=cached_path, a=att: self._present_attachment(folder, uid, a, p))
            except Exception as exc:
                err_msg = str(exc)
                self._run_on_ui(lambda m=err_msg: self.win and self.win.winfo_exists() and messagebox.showerror("Open Error", m, parent=self.win))

        threading.Thread(target=worker, daemon=True).start()

    def _present_attachment(self, folder: str, uid: str, att: dict[str, Any], cached_path: Path):
        if not self.win or not self.win.winfo_exists():
            return
        self.status_var.set(f"Opened {cached_path.name}")
        ext = cached_path.suffix.lower()
        if ext in IMAGE_EXTS or ext in TEXT_EXTS:
            AttachmentPreviewDialog(
                self.win,
                cached_path,
                cached_path.name,
                on_save_as=lambda: self._download_attachment(folder, uid, att),
            )
        else:
            os.startfile(str(cached_path))

    def _download_attachment(self, folder: str, uid: str, att: dict[str, Any]):
        if not self.win:
            return
        fname = att["filename"]
        ext = Path(fname).suffix
        if not ext and att.get("content_type"):
            ext = mimetypes.guess_extension(att["content_type"].split(";")[0].strip()) or ""
            if ext == ".jpe":
                ext = ".jpg"

        filetypes = [(f"{ext.upper().lstrip('.')} file", f"*{ext}"), ("All files", "*.*")] if ext else [("All files", "*.*")]
        save_to = filedialog.asksaveasfilename(
            parent=self.win,
            initialfile=fname,
            defaultextension=ext or None,
            filetypes=filetypes,
            title="Save Attachment",
        )
        if not save_to:
            return

        if ext and not Path(save_to).suffix:
            save_to = f"{save_to}{ext}"

        self.status_var.set(f"Saving {fname}...")

        def worker():
            try:
                dest = gmail_client.download_attachment(
                    folder,
                    uid,
                    att["index"],
                    save_to,
                    filename=fname,
                    content_type=att.get("content_type", ""),
                )
                self._run_on_ui(
                    lambda d=dest: self.win and self.win.winfo_exists() and (
                        self.status_var.set(f"Saved {d.name}"),
                        messagebox.showinfo("Saved", f"Attachment saved to:\n{d}", parent=self.win),
                    )
                )
            except Exception as exc:
                err_msg = str(exc)
                self._run_on_ui(lambda m=err_msg: self.win and self.win.winfo_exists() and messagebox.showerror("Download Error", m, parent=self.win))

        threading.Thread(target=worker, daemon=True).start()

    def _run_bulk_action(self, status_msg: str, fn, reload_after: bool = True):
        uids = self._get_selected_uids()
        if not uids:
            return
        folder = self.current_folder
        self.status_var.set(status_msg)

        def worker():
            try:
                fn(folder, uids)
                if reload_after:
                    self._run_on_ui(lambda: self.load_folder(force_sync=False))
                else:
                    self._run_on_ui(lambda: self.win and self.win.winfo_exists() and self.status_var.set("Updated"))
            except Exception as exc:
                err_msg = str(exc)
                self._run_on_ui(lambda m=err_msg: self.win and self.win.winfo_exists() and messagebox.showerror("Action Error", m, parent=self.win))

        threading.Thread(target=worker, daemon=True).start()

    def _bulk_read(self, read: bool):
        self._run_bulk_action(
            "Updating read status...",
            lambda folder, uids: gmail_client.set_read_status(folder, uids, read=read),
        )

    def _toggle_star(self):
        uids = self._get_selected_uids()
        if not uids:
            return
        first = self.email_by_uid.get(uids[0])
        target_star = not (first["is_starred"] if first else False)
        self._run_bulk_action(
            "Updating star...",
            lambda folder, u: gmail_client.set_star_status(folder, u, starred=target_star),
        )

    def _archive_selected(self):
        self._run_bulk_action("Archiving...", gmail_client.archive_emails)

    def _spam_selected(self):
        self._run_bulk_action("Moving to Spam...", gmail_client.move_to_spam)

    def _delete_selected(self):
        uids = self._get_selected_uids()
        if not uids:
            return
        if self.current_folder in ("Trash", "Spam") and self.win:
            if not messagebox.askyesno("Permanent Delete", f"Permanently delete {len(uids)} message(s)?", parent=self.win):
                return
        self._run_bulk_action("Deleting...", gmail_client.move_to_trash)

    def _move_to_inbox(self):
        self._run_bulk_action("Moving to Inbox...", gmail_client.move_to_inbox)

    def _reply(self, reply_all: bool = False):
        if not self.selected_email or not self.win:
            return
        m = self.selected_email
        to_addr = m.get("reply_to") or m.get("sender", "")
        cc_addr = ""
        if reply_all:
            me, _, _ = gmail_client.get_credentials()
            extras = [x.strip() for x in f"{m.get('to','')},{m.get('cc','')}".split(",") if x.strip() and me.lower() not in x.lower()]
            cc_addr = ", ".join(dict.fromkeys(extras))
        subj = m["subject"] if m["subject"].lower().startswith("re:") else f"Re: {m['subject']}"
        quoted = f"\n\n--- On {m['date']}, {m['sender']} wrote:\n{m['body']}"
        ComposeWindow(
            self.win,
            self.icons,
            to_addr=to_addr,
            cc_addr=cc_addr,
            subject=subj,
            body=quoted,
            reply_context={"sender": m["sender"], "subject": m["subject"], "body": m["body"]},
            reply_to_msg_id=m.get("message_id") or None,
            on_sent=lambda: self.load_folder(force_sync=True),
        )

    def _forward(self):
        if not self.selected_email or not self.win:
            return
        m = self.selected_email
        subj = m["subject"] if m["subject"].lower().startswith("fwd:") else f"Fwd: {m['subject']}"
        fwd_body = (
            f"\n\n---------- Forwarded message ---------\n"
            f"From: {m['sender']}\n"
            f"Date: {m['date']}\n"
            f"Subject: {m['subject']}\n\n"
            f"{m['body']}"
        )
        ComposeWindow(
            self.win,
            self.icons,
            subject=subj,
            body=fwd_body,
            reply_context={"sender": m["sender"], "subject": m["subject"], "body": m["body"]},
            on_sent=lambda: self.load_folder(force_sync=True),
        )

    def _summarize_selected(self):
        if not self.selected_email or not self.win:
            return
        m = self.selected_email
        self.ai_sum_btn.configure(state="disabled")
        self.status_var.set("Generating AI summary...")

        def worker():
            summary = ai_assistant.summarize_for_reader(m["sender"], m["subject"], m["body"])
            self._run_on_ui(lambda s=summary: self._show_ai_summary(s))

        threading.Thread(target=worker, daemon=True).start()

    def _show_ai_summary(self, summary: str):
        if not self.win or not self.win.winfo_exists():
            return
        self.ai_sum_btn.configure(state="normal")
        self.last_ai_summary = summary
        self.ai_box_frame.pack(fill="x", before=self.body_wrap, pady=(0, 6))
        self.ai_text.configure(state="normal")
        self.ai_text.delete("1.0", "end")
        self.ai_text.insert("1.0", summary)
        self.ai_text.configure(state="disabled")
        self.status_var.set("AI summary ready")

    def _speak_ai_only(self):
        if self.last_ai_summary.strip():
            self.status_var.set("Speaking summary...")
            threading.Thread(target=speech_engine.speak, args=(self.last_ai_summary,), daemon=True).start()

    def _speak_selected(self):
        if not self.selected_email:
            return
        m = self.selected_email
        text = self.last_ai_summary.strip() or f"Email from {m['sender']}. Subject: {m['subject']}. {m['body'][:600]}"
        self.status_var.set("Speaking...")
        threading.Thread(target=speech_engine.speak, args=(text,), daemon=True).start()
