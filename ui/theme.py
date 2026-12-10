import os
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from core import app_config

THEMES: dict[str, dict[str, object]] = {
    "Classic Navy": {
        "IS_DARK": False,
        "BG_APP": "#F4F6F9",
        "BG_SIDEBAR": "#EAEFF5",
        "BG_CARD": "#FFFFFF",
        "BG_HOVER": "#E2E8F0",
        "BG_ACTIVE": "#DCE6F2",
        "BG_SUBTLE": "#F0F4F8",
        "BORDER": "#D5DCE4",
        "ACCENT": "#1F4E79",
        "ACCENT_HOVER": "#173A5B",
        "TEXT_PRIMARY": "#1F2328",
        "TEXT_SECONDARY": "#59636E",
        "TEXT_ON_ACCENT": "#FFFFFF",
        "TOOLTIP_BG": "#1F2328",
        "TOOLTIP_FG": "#FFFFFF",
        "LINK_COLOR": "#1F4E79",
        "DANGER_COLOR": "#991B1B",
        "CODE_BG": "#F0F4F8",
        "CODE_FG": "#1E293B",
        "CTA_BG": "#E6EEF7",
        "SCROLL_TROUGH": "#FFFFFF",
        "SCROLL_THUMB": "#CBD5E1",
        "SCROLL_THUMB_HOVER": "#94A3B8",
    },
    "Warm Orange": {
        "IS_DARK": False,
        "BG_APP": "#FAF6F2",
        "BG_SIDEBAR": "#F3ECE4",
        "BG_CARD": "#FFFFFF",
        "BG_HOVER": "#EFE4D8",
        "BG_ACTIVE": "#F6DFCE",
        "BG_SUBTLE": "#F7F1EB",
        "BORDER": "#E2D5C8",
        "ACCENT": "#C2590A",
        "ACCENT_HOVER": "#9E4606",
        "TEXT_PRIMARY": "#231F1C",
        "TEXT_SECONDARY": "#6A5F56",
        "TEXT_ON_ACCENT": "#FFFFFF",
        "TOOLTIP_BG": "#231F1C",
        "TOOLTIP_FG": "#FFFFFF",
        "LINK_COLOR": "#B45309",
        "DANGER_COLOR": "#991B1B",
        "CODE_BG": "#F7F1EB",
        "CODE_FG": "#2C241E",
        "CTA_BG": "#FAE8D8",
        "SCROLL_TROUGH": "#FFFFFF",
        "SCROLL_THUMB": "#D8C6B6",
        "SCROLL_THUMB_HOVER": "#B59B84",
    },
    "Slate Dark": {
        "IS_DARK": True,
        "BG_APP": "#161A20",
        "BG_SIDEBAR": "#12161B",
        "BG_CARD": "#1E242D",
        "BG_HOVER": "#2A323E",
        "BG_ACTIVE": "#25374B",
        "BG_SUBTLE": "#252C36",
        "BORDER": "#2E3744",
        "ACCENT": "#3B74B4",
        "ACCENT_HOVER": "#2F5F96",
        "TEXT_PRIMARY": "#E6EDF3",
        "TEXT_SECONDARY": "#9AA5B4",
        "TEXT_ON_ACCENT": "#FFFFFF",
        "TOOLTIP_BG": "#0D1117",
        "TOOLTIP_FG": "#E6EDF3",
        "LINK_COLOR": "#79B8FF",
        "DANGER_COLOR": "#E06C75",
        "CODE_BG": "#262E3A",
        "CODE_FG": "#D7E0EA",
        "CTA_BG": "#23364B",
        "SCROLL_TROUGH": "#1E242D",
        "SCROLL_THUMB": "#3A4554",
        "SCROLL_THUMB_HOVER": "#56657A",
    },
    "Midnight Orange": {
        "IS_DARK": True,
        "BG_APP": "#171514",
        "BG_SIDEBAR": "#12100F",
        "BG_CARD": "#211E1C",
        "BG_HOVER": "#2E2926",
        "BG_ACTIVE": "#3E2C1F",
        "BG_SUBTLE": "#292421",
        "BORDER": "#352F2B",
        "ACCENT": "#C86A22",
        "ACCENT_HOVER": "#A8561A",
        "TEXT_PRIMARY": "#EEE8E2",
        "TEXT_SECONDARY": "#A89B90",
        "TEXT_ON_ACCENT": "#FFFFFF",
        "TOOLTIP_BG": "#0F0D0C",
        "TOOLTIP_FG": "#EEE8E2",
        "LINK_COLOR": "#E69A5B",
        "DANGER_COLOR": "#E06C75",
        "CODE_BG": "#2A2521",
        "CODE_FG": "#EAE0D6",
        "CTA_BG": "#3D2B1E",
        "SCROLL_TROUGH": "#211E1C",
        "SCROLL_THUMB": "#473E38",
        "SCROLL_THUMB_HOVER": "#665950",
    },
    "Emerald Light": {
        "IS_DARK": False,
        "BG_APP": "#F3F6F4",
        "BG_SIDEBAR": "#E8EFEA",
        "BG_CARD": "#FFFFFF",
        "BG_HOVER": "#DFEAE3",
        "BG_ACTIVE": "#D6E8DD",
        "BG_SUBTLE": "#EEF4F0",
        "BORDER": "#D1DED6",
        "ACCENT": "#1B6B4A",
        "ACCENT_HOVER": "#145339",
        "TEXT_PRIMARY": "#1B2420",
        "TEXT_SECONDARY": "#57685F",
        "TEXT_ON_ACCENT": "#FFFFFF",
        "TOOLTIP_BG": "#1B2420",
        "TOOLTIP_FG": "#FFFFFF",
        "LINK_COLOR": "#1B6B4A",
        "DANGER_COLOR": "#991B1B",
        "CODE_BG": "#EEF4F0",
        "CODE_FG": "#1D2A24",
        "CTA_BG": "#DCEEE3",
        "SCROLL_TROUGH": "#FFFFFF",
        "SCROLL_THUMB": "#C2D3C8",
        "SCROLL_THUMB_HOVER": "#8FA999",
    },
    "Royal Indigo": {
        "IS_DARK": False,
        "BG_APP": "#F4F5FA",
        "BG_SIDEBAR": "#EAECEF",
        "BG_CARD": "#FFFFFF",
        "BG_HOVER": "#E1E4F2",
        "BG_ACTIVE": "#DCE1F4",
        "BG_SUBTLE": "#EFF1F8",
        "BORDER": "#D4D8E8",
        "ACCENT": "#3B499B",
        "ACCENT_HOVER": "#2D387A",
        "TEXT_PRIMARY": "#1E222E",
        "TEXT_SECONDARY": "#5C6378",
        "TEXT_ON_ACCENT": "#FFFFFF",
        "TOOLTIP_BG": "#1E222E",
        "TOOLTIP_FG": "#FFFFFF",
        "LINK_COLOR": "#3B499B",
        "DANGER_COLOR": "#991B1B",
        "CODE_BG": "#EFF1F8",
        "CODE_FG": "#1E2436",
        "CTA_BG": "#E2E6F6",
        "SCROLL_TROUGH": "#FFFFFF",
        "SCROLL_THUMB": "#C9CFE3",
        "SCROLL_THUMB_HOVER": "#949EC2",
    },
}

CURRENT_THEME = "Classic Navy"
IS_DARK = False
BG_APP = "#F4F6F9"
BG_SIDEBAR = "#EAEFF5"
BG_CARD = "#FFFFFF"
BG_HOVER = "#E2E8F0"
BG_ACTIVE = "#DCE6F2"
BG_SUBTLE = "#F0F4F8"
BORDER = "#D5DCE4"
ACCENT = "#1F4E79"
ACCENT_HOVER = "#173A5B"
TEXT_PRIMARY = "#1F2328"
TEXT_SECONDARY = "#59636E"
TEXT_ON_ACCENT = "#FFFFFF"
TOOLTIP_BG = "#1F2328"
TOOLTIP_FG = "#FFFFFF"
LINK_COLOR = "#1F4E79"
DANGER_COLOR = "#991B1B"
CODE_BG = "#F0F4F8"
CODE_FG = "#1E293B"
CTA_BG = "#E6EEF7"
SCROLL_TROUGH = "#FFFFFF"
SCROLL_THUMB = "#CBD5E1"
SCROLL_THUMB_HOVER = "#94A3B8"

FONT_FAMILY = "Segoe UI"
FONT_XS = (FONT_FAMILY, 8)
FONT_SM = (FONT_FAMILY, 8)
FONT_BODY = (FONT_FAMILY, 9)
FONT_BOLD = (FONT_FAMILY, 9, "bold")
FONT_TITLE = (FONT_FAMILY, 11, "bold")
FONT_SUBJ = (FONT_FAMILY, 10, "bold")


def apply_theme(theme_name: str | None = None) -> str:
    global CURRENT_THEME, IS_DARK
    global BG_APP, BG_SIDEBAR, BG_CARD, BG_HOVER, BG_ACTIVE, BG_SUBTLE, BORDER
    global ACCENT, ACCENT_HOVER, TEXT_PRIMARY, TEXT_SECONDARY, TEXT_ON_ACCENT
    global TOOLTIP_BG, TOOLTIP_FG, LINK_COLOR, DANGER_COLOR
    global CODE_BG, CODE_FG, CTA_BG, SCROLL_TROUGH, SCROLL_THUMB, SCROLL_THUMB_HOVER

    chosen = (theme_name or str(app_config.load_config().get("theme") or "Classic Navy")).strip()
    if chosen not in THEMES:
        chosen = "Classic Navy"

    pal = THEMES[chosen]
    CURRENT_THEME = chosen
    IS_DARK = bool(pal["IS_DARK"])
    BG_APP = str(pal["BG_APP"])
    BG_SIDEBAR = str(pal["BG_SIDEBAR"])
    BG_CARD = str(pal["BG_CARD"])
    BG_HOVER = str(pal["BG_HOVER"])
    BG_ACTIVE = str(pal["BG_ACTIVE"])
    BG_SUBTLE = str(pal["BG_SUBTLE"])
    BORDER = str(pal["BORDER"])
    ACCENT = str(pal["ACCENT"])
    ACCENT_HOVER = str(pal["ACCENT_HOVER"])
    TEXT_PRIMARY = str(pal["TEXT_PRIMARY"])
    TEXT_SECONDARY = str(pal["TEXT_SECONDARY"])
    TEXT_ON_ACCENT = str(pal["TEXT_ON_ACCENT"])
    TOOLTIP_BG = str(pal["TOOLTIP_BG"])
    TOOLTIP_FG = str(pal["TOOLTIP_FG"])
    LINK_COLOR = str(pal["LINK_COLOR"])
    DANGER_COLOR = str(pal["DANGER_COLOR"])
    CODE_BG = str(pal["CODE_BG"])
    CODE_FG = str(pal["CODE_FG"])
    CTA_BG = str(pal["CTA_BG"])
    SCROLL_TROUGH = str(pal["SCROLL_TROUGH"])
    SCROLL_THUMB = str(pal["SCROLL_THUMB"])
    SCROLL_THUMB_HOVER = str(pal["SCROLL_THUMB_HOVER"])
    return chosen


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return 31, 35, 40
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def configure_ttk_styles(widget: tk.Misc) -> None:
    style = ttk.Style(widget)
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure(
        "Treeview",
        background=BG_CARD,
        fieldbackground=BG_CARD,
        foreground=TEXT_PRIMARY,
        borderwidth=0,
        rowheight=23,
        font=FONT_SM,
    )
    style.configure(
        "Treeview.Heading",
        background=BG_SUBTLE,
        foreground=TEXT_SECONDARY,
        bordercolor=BORDER,
        relief="flat",
        font=(FONT_FAMILY, 8, "bold"),
    )
    style.map(
        "Treeview.Heading",
        background=[("active", BG_HOVER)],
        foreground=[("active", TEXT_PRIMARY)],
    )
    style.map(
        "Treeview",
        background=[("selected", BG_ACTIVE)],
        foreground=[("selected", TEXT_PRIMARY)],
    )
    style.configure("TPanedwindow", background=BG_APP)
    style.configure(
        "TEntry",
        fieldbackground=BG_CARD,
        foreground=TEXT_PRIMARY,
        insertcolor=TEXT_PRIMARY,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        selectbackground=BG_ACTIVE,
        selectforeground=TEXT_PRIMARY,
    )
    style.configure(
        "TCombobox",
        fieldbackground=BG_CARD,
        background=BG_SUBTLE,
        foreground=TEXT_PRIMARY,
        arrowcolor=TEXT_PRIMARY,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        selectbackground=BG_ACTIVE,
        selectforeground=TEXT_PRIMARY,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", BG_CARD), ("disabled", BG_SUBTLE)],
        foreground=[("readonly", TEXT_PRIMARY), ("disabled", TEXT_SECONDARY)],
        background=[("active", BG_HOVER)],
    )
    try:
        widget.option_add("*TCombobox*Listbox.background", BG_CARD)
        widget.option_add("*TCombobox*Listbox.foreground", TEXT_PRIMARY)
        widget.option_add("*TCombobox*Listbox.selectBackground", BG_ACTIVE)
        widget.option_add("*TCombobox*Listbox.selectForeground", TEXT_PRIMARY)
    except Exception:
        pass


def scroll_units_from_delta(delta: int) -> int:
    if not delta:
        return 0
    step = max(1, round(abs(delta) / 40))
    return -step if delta > 0 else step


class ModernScrollbar(tk.Canvas):
    """Slim, arrowless pill scrollbar matching the active theme with smooth hover feedback."""

    def __init__(
        self,
        parent: tk.Widget,
        command=None,
        orient: str = "vertical",
        trough_color: str | None = None,
        thumb_color: str | None = None,
        hover_color: str | None = None,
        width: int = 9,
    ):
        self._orient = orient
        self._command = command
        self._trough = trough_color or SCROLL_TROUGH
        self._thumb = thumb_color or SCROLL_THUMB
        self._hover = hover_color or SCROLL_THUMB_HOVER
        self._lo = 0.0
        self._hi = 1.0
        self._hovered = False
        self._dragging = False
        self._drag_offset = 0.0

        cfg: dict = {
            "bg": self._trough,
            "highlightthickness": 0,
            "bd": 0,
            "relief": "flat",
            "cursor": "hand2",
        }
        if orient == "vertical":
            cfg["width"] = width
        else:
            cfg["height"] = width
        super().__init__(parent, **cfg)

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, event):
        if self._command:
            units = scroll_units_from_delta(getattr(event, "delta", 0))
            if units:
                self._command("scroll", units, "units")
        return "break"

    def apply_colors(self, trough_color: str, thumb_color: str, hover_color: str) -> None:
        self._trough = trough_color
        self._thumb = thumb_color
        self._hover = hover_color
        self.configure(bg=trough_color)
        self._redraw()

    def set(self, first, last) -> None:
        try:
            self._lo = max(0.0, min(1.0, float(first)))
            self._hi = max(0.0, min(1.0, float(last)))
        except (TypeError, ValueError):
            return
        self._redraw()

    def _thumb_coords(self) -> tuple[float, float, float, float] | None:
        if self._lo <= 0.001 and self._hi >= 0.999:
            return None
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        pad = 3.0
        if self._orient == "vertical":
            span = max(1.0, h - 2 * pad)
            thumb_len = max(24.0, (self._hi - self._lo) * span)
            thumb_len = min(span, thumb_len)
            max_start = max(0.0, span - thumb_len)
            denom = max(1e-6, 1.0 - (self._hi - self._lo))
            start = pad + min(max_start, (self._lo / denom) * max_start)
            cx = w / 2.0
            return cx, start, cx, start + thumb_len
        span = max(1.0, w - 2 * pad)
        thumb_len = max(24.0, (self._hi - self._lo) * span)
        thumb_len = min(span, thumb_len)
        max_start = max(0.0, span - thumb_len)
        denom = max(1e-6, 1.0 - (self._hi - self._lo))
        start = pad + min(max_start, (self._lo / denom) * max_start)
        cy = h / 2.0
        return start, cy, start + thumb_len, cy

    def _redraw(self) -> None:
        self.delete("all")
        coords = self._thumb_coords()
        if not coords:
            return
        x1, y1, x2, y2 = coords
        color = self._hover if (self._hovered or self._dragging) else self._thumb
        thickness = 6 if (self._hovered or self._dragging) else 4
        self.create_line(x1, y1, x2, y2, fill=color, width=thickness, capstyle=tk.ROUND)

    def _on_enter(self, _event=None) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _event=None) -> None:
        self._hovered = False
        if not self._dragging:
            self._redraw()

    def _on_press(self, event) -> None:
        coords = self._thumb_coords()
        if not coords or not self._command:
            return
        x1, y1, x2, y2 = coords
        pos = float(event.y if self._orient == "vertical" else event.x)
        start = y1 if self._orient == "vertical" else x1
        end = y2 if self._orient == "vertical" else x2
        if start <= pos <= end:
            self._dragging = True
            self._drag_offset = pos - start
            self._redraw()
        else:
            # Track click jumps cleanly to that fraction
            size = max(1.0, float(self.winfo_height() if self._orient == "vertical" else self.winfo_width()))
            view_span = self._hi - self._lo
            frac = max(0.0, min(1.0 - view_span, (pos / size) - view_span / 2.0))
            self._command("moveto", str(frac))

    def _on_drag(self, event) -> None:
        if not self._dragging or not self._command:
            return
        pos = float(event.y if self._orient == "vertical" else event.x)
        size = max(1.0, float(self.winfo_height() if self._orient == "vertical" else self.winfo_width()))
        pad = 3.0
        span = max(1.0, size - 2 * pad)
        view_span = self._hi - self._lo
        thumb_len = min(span, max(24.0, view_span * span))
        travel = max(1.0, span - thumb_len)
        new_start = max(pad, min(pad + travel, pos - self._drag_offset))
        frac = ((new_start - pad) / travel) * max(0.0, 1.0 - view_span)
        self._command("moveto", str(max(0.0, min(1.0, frac))))

    def _on_release(self, _event=None) -> None:
        self._dragging = False
        self._redraw()


class HoverTooltip:
    def __init__(self, widget: tk.Widget, text: str, delay_ms: int = 350):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self._after_id: str | None = None
        self._tip_win: tk.Toplevel | None = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._cancel, add="+")
        widget.bind("<ButtonPress>", self._cancel, add="+")

    def set_text(self, new_text: str) -> None:
        self.text = new_text

    def _schedule(self, _event=None) -> None:
        self._cancel()
        if self.text:
            self._after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel(self, _event=None) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None

    def _show(self) -> None:
        if self._tip_win is not None or not self.widget.winfo_exists():
            return
        x = self.widget.winfo_rootx() + max(0, self.widget.winfo_width() // 2 - 20)
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4

        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        tip.wm_geometry(f"+{x}+{y}")
        try:
            tip.attributes("-topmost", True)
        except Exception:
            pass

        lbl = tk.Label(
            tip,
            text=self.text,
            bg=TOOLTIP_BG,
            fg=TOOLTIP_FG,
            font=FONT_XS,
            padx=7,
            pady=3,
            relief="flat",
        )
        lbl.pack()
        self._tip_win = tip


class IconRegistry:
    def __init__(self):
        self._cache: dict[tuple[str, str], ImageTk.PhotoImage] = {}

    def clear(self) -> None:
        # Keep existing PhotoImage references alive while widgets may still display them.
        pass

    def get(self, name: str, tint_color: str | None = None, master: tk.Misc | None = None) -> ImageTk.PhotoImage | None:
        tint = tint_color or TEXT_PRIMARY
        key = (name, tint)
        if key in self._cache:
            return self._cache[key]
        path = app_config.get_resource_path(os.path.join("assets", "icons", f"{name}.png"))
        if os.path.exists(path):
            try:
                im = Image.open(path).convert("RGBA")
                r, g, b = _hex_to_rgb(tint)
                _, _, _, alpha = im.split()
                tinted = Image.merge("RGBA", (
                    Image.new("L", im.size, r),
                    Image.new("L", im.size, g),
                    Image.new("L", im.size, b),
                    alpha,
                ))
                photo = ImageTk.PhotoImage(tinted, master=master)
                self._cache[key] = photo
                return photo
            except Exception:
                return None
        return None


def make_icon_button(
    parent: tk.Widget,
    icons: IconRegistry,
    icon_name: str,
    tooltip: str,
    command,
    primary: bool = False,
    bg_normal: str | None = None,
    fallback_text: str = "•",
) -> tuple[tk.Button, HoverTooltip]:
    fg = TEXT_ON_ACCENT if primary else TEXT_PRIMARY
    img = icons.get(icon_name, tint_color=fg, master=parent)
    normal_bg = ACCENT if primary else (bg_normal or BG_CARD)
    hover_bg = ACCENT_HOVER if primary else BG_HOVER

    kwargs: dict = {
        "bg": normal_bg,
        "fg": fg,
        "activebackground": hover_bg,
        "activeforeground": fg,
        "relief": "flat",
        "bd": 0,
        "highlightthickness": 0,
        "cursor": "hand2",
        "command": command,
        "padx": 7 if primary else 5,
        "pady": 5,
    }
    if img is not None:
        kwargs["image"] = img
    else:
        kwargs["text"] = fallback_text
        kwargs["font"] = FONT_BODY

    btn = tk.Button(parent, **kwargs)
    btn._icon_ref = img  # Keep PhotoImage anchored to widget lifetime

    def _on_enter(_e):
        try:
            if str(btn["state"]) != "disabled":
                btn.configure(bg=hover_bg)
        except tk.TclError:
            pass

    def _on_leave(_e):
        try:
            btn.configure(bg=normal_bg)
        except tk.TclError:
            pass

    btn.bind("<Enter>", _on_enter, add="+")
    btn.bind("<Leave>", _on_leave, add="+")
    tip = HoverTooltip(btn, tooltip)
    return btn, tip


# Initialize default active palette on import
apply_theme()
