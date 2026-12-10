import base64
import gzip
import html as html_lib
from html.parser import HTMLParser
import io
from pathlib import Path
import re
import ssl
import threading
import tkinter as tk
from typing import Any, Callable
from urllib.parse import urlparse
from urllib.request import Request, url2pathname, urlopen
import webbrowser
import zlib

import certifi
from PIL import Image, ImageTk
from core import mail_cache
from ui import theme

URL_RE = re.compile(r"(https?://[^\s<>\]\)\"']+)")
_INVISIBLE_SPACER_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u034f\u00ad]+")
_TRACKING_URL_HINTS = ("open.gif", "imgping", "/beacon", "pixel.gif", "track.gif")
_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})
_BLOCK_END_GAP_TAGS = frozenset({"p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre"})
_LINE_BREAK_TAGS = frozenset({"div", "section", "article", "header", "footer", "li", "tr"})


def shorten_url_display(url: str) -> str:
    try:
        parsed = urlparse(url)
        host = parsed.netloc or url
        if host.startswith("www."):
            host = host[4:]
        path = parsed.path.strip("/")
        if not path:
            return host
        short_path = path[:20] + ("..." if len(path) > 20 else "")
        return f"{host}/{short_path}"
    except Exception:
        return url[:38] + ("..." if len(url) > 38 else "")


def _parse_style(style_str: str) -> dict[str, str]:
    styles: dict[str, str] = {}
    for decl in style_str.split(";"):
        if ":" not in decl:
            continue
        key, val = decl.split(":", 1)
        k = key.strip().lower()
        v = val.strip().lower()
        if k:
            styles[k] = v
    return styles


def _parse_px(val: str | None) -> int | None:
    if not val:
        return None
    s = val.strip().lower()
    if not s or "%" in s or s in ("auto", "inherit", "initial", "unset"):
        return None
    if s.endswith(("rem", "em", "vw", "vh")):
        return None
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(?:px)?$", s)
    if not m:
        return None
    try:
        px = round(float(m.group(1)))
        return px if px >= 0 else None
    except ValueError:
        return None


def _extract_img_hints(attrs_d: dict[str, str]) -> tuple[int | None, int | None]:
    styles = _parse_style(attrs_d.get("style") or "")
    cls = attrs_d.get("class") or ""

    decl_w = _parse_px(styles.get("width")) or _parse_px(attrs_d.get("width"))
    decl_h = _parse_px(styles.get("height")) or _parse_px(attrs_d.get("height"))

    if decl_w is None:
        m_w = re.search(r"\bw-\[(\d+)px\]", cls)
        if m_w:
            decl_w = int(m_w.group(1))
    if decl_h is None:
        m_h = re.search(r"\bh-\[(\d+)px\]", cls)
        if m_h:
            decl_h = int(m_h.group(1))

    max_w = _parse_px(styles.get("max-width"))
    if decl_w is None and max_w is not None and max_w > 0:
        decl_w = max_w

    return decl_w, decl_h


def _is_hidden_container(tag: str, attrs_d: dict[str, str]) -> bool:
    if tag in ("style", "script", "head", "title", "noscript"):
        return True
    styles = _parse_style(attrs_d.get("style") or "")
    disp = styles.get("display", "").replace("!important", "").strip()
    vis = styles.get("visibility", "").replace("!important", "").strip()
    if disp == "none" or vis == "hidden":
        return True
    if attrs_d.get("hidden") not in (None, "false", "0"):
        return True
    max_h = _parse_px(styles.get("max-height"))
    height = _parse_px(styles.get("height"))
    overflow = styles.get("overflow", "")
    # Classic preheader hidden box: max-height:0 / height:0 with overflow:hidden (not font-size:0 layout cells)
    if overflow == "hidden" and (max_h == 0 or height == 0):
        return True
    return False


def _extract_inline_tags(tag: str, attrs_d: dict[str, str]) -> tuple[str, ...]:
    tags: list[str] = []
    styles = _parse_style(attrs_d.get("style") or "")
    cls = (attrs_d.get("class") or "").lower()

    if tag in ("h1", "h2"):
        tags.append("h1")
    elif tag in ("h3", "h4", "h5", "h6"):
        tags.append("h3")
    else:
        fs = _parse_px(styles.get("font-size"))
        if fs is not None and fs >= 18:
            tags.append("h1")
        elif fs is not None and fs >= 15:
            tags.append("h3")

    fw = styles.get("font-weight", "").replace("!important", "").strip()
    if tag in ("b", "strong", "th") or fw in ("bold", "bolder", "600", "700", "800", "900") or "font-bold" in cls or "font-semibold" in cls:
        tags.append("bold")

    fstyle = styles.get("font-style", "")
    if tag in ("i", "em") or "italic" in fstyle:
        tags.append("italic")

    tdec = styles.get("text-decoration", "")
    if tag == "u" or "underline" in tdec:
        tags.append("underline")

    if tag in ("code", "pre", "kbd", "tt"):
        tags.append("code")

    talign = styles.get("text-align", "")
    align_attr = (attrs_d.get("align") or "").strip().lower()
    if tag == "center" or talign == "center" or align_attr == "center":
        tags.append("center")

    if tag == "blockquote" or "gmail_quote" in cls or "border-left" in styles:
        tags.append("quote")

    return tuple(tags)


def _is_cta_link(attrs_d: dict[str, str]) -> bool:
    styles = _parse_style(attrs_d.get("style") or "")
    cls = (attrs_d.get("class") or "").lower()
    bg = styles.get("background-color") or styles.get("background") or ""
    if bg and bg not in ("transparent", "none", "inherit", "#fff", "#ffffff", "white", "rgb(255,255,255)", "rgb(255, 255, 255)"):
        return True
    return "btn" in cls or "button" in cls


def _compute_target_size(
    orig_w: int,
    orig_h: int,
    decl_w: int | None,
    decl_h: int | None,
    viewport_width: int,
    max_height: int = 2400,
) -> tuple[int, int]:
    """Return crisp proportional size honoring HTML/original dimensions without distorting or overflowing."""
    if decl_w is not None and decl_w > 0 and decl_h is not None and decl_h > 0:
        w, h = decl_w, decl_h
    elif decl_w is not None and decl_w > 0:
        w = decl_w
        h = max(1, round(orig_h * (w / max(1, orig_w))))
    elif decl_h is not None and decl_h > 0:
        h = decl_h
        w = max(1, round(orig_w * (h / max(1, orig_h))))
    else:
        w, h = orig_w, orig_h

    # Fit horizontally to available reading pane only if larger than viewport
    safe_vw = max(260, viewport_width)
    if w > safe_vw:
        ratio = safe_vw / w
        w = max(1, round(w * ratio))
        h = max(1, round(h * ratio))

    if h > max_height:
        ratio = max_height / h
        w = max(1, round(w * ratio))
        h = max(1, round(h * ratio))

    return max(1, w), max(1, h)


def _load_photo_from_bytes(
    raw_bytes: bytes,
    viewport_width: int = 560,
    decl_w: int | None = None,
    decl_h: int | None = None,
) -> tuple[ImageTk.PhotoImage | None, int, int]:
    try:
        im = Image.open(io.BytesIO(raw_bytes))
        orig_w, orig_h = im.size
        # Skip 1x1-3x3 invisible tracking pixels
        if orig_w <= 3 or orig_h <= 3:
            return None, 0, 0
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA")

        target_w, target_h = _compute_target_size(orig_w, orig_h, decl_w, decl_h, viewport_width)
        if (target_w, target_h) != (orig_w, orig_h):
            im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(im), target_w, target_h
    except Exception:
        return None, 0, 0


def _load_photo_from_path(
    path_str: str,
    viewport_width: int = 560,
    decl_w: int | None = None,
    decl_h: int | None = None,
) -> tuple[ImageTk.PhotoImage | None, int, int]:
    try:
        p = Path(path_str)
        if not p.is_file():
            return None, 0, 0
        return _load_photo_from_bytes(p.read_bytes(), viewport_width=viewport_width, decl_w=decl_w, decl_h=decl_h)
    except Exception:
        return None, 0, 0


class _MailHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens: list[tuple[str, Any]] = []
        self._skip_stack: list[str] = []
        self._style_stack: list[tuple[str, tuple[str, ...]]] = []
        self._link_href: str | None = None
        self._link_is_cta: bool = False
        self._link_text_buf: list[str] = []
        self._link_tags: tuple[str, ...] = ()
        self._list_stack: list[tuple[str, int]] = []
        self._row_stack: list[int] = []  # Tracks whether cells in current <tr> already emitted content

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        t = tag.lower()
        attrs_d = {k.lower(): (v or "") for k, v in attrs}

        if self._skip_stack:
            if t not in _VOID_TAGS:
                self._skip_stack.append(t)
            return

        if _is_hidden_container(t, attrs_d):
            if t not in _VOID_TAGS:
                self._skip_stack.append(t)
            return

        if t not in _VOID_TAGS:
            self._style_stack.append((t, _extract_inline_tags(t, attrs_d)))

        if t == "br":
            self._emit_newline(1)
        elif t == "hr":
            self._ensure_newline()
            self.tokens.append(("hr", None))
            self._emit_newline(1)
        elif t in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._ensure_blank_line()
        elif t == "p":
            self._ensure_newline()
        elif t == "ul":
            self._ensure_newline()
            self._list_stack.append(("ul", 0))
        elif t == "ol":
            self._ensure_newline()
            self._list_stack.append(("ol", 0))
        elif t == "li":
            self._ensure_newline()
            indent = "  " * max(1, len(self._list_stack))
            if self._list_stack and self._list_stack[-1][0] == "ol":
                kind, cnt = self._list_stack[-1]
                cnt += 1
                self._list_stack[-1] = (kind, cnt)
                self.tokens.append(("text", (f"{indent}{cnt}. ", self._active_tags())))
            else:
                self.tokens.append(("text", (f"{indent}• ", self._active_tags())))
        elif t == "tr":
            self._ensure_newline()
            self._row_stack.append(0)
        elif t in ("td", "th"):
            if self._row_stack and self._row_stack[-1] > 0:
                if self.tokens and self.tokens[-1][0] != "text":
                    self.tokens.append(("text", ("  ", self._active_tags())))
                elif self.tokens and not self.tokens[-1][1][0].endswith(("\n", "  ")):
                    self.tokens.append(("text", ("   ", self._active_tags())))
        elif t == "a":
            href = attrs_d.get("href", "").strip()
            if href and not href.lower().startswith("javascript:"):
                self._link_href = href
                self._link_is_cta = _is_cta_link(attrs_d)
                self._link_text_buf = []
                self._link_tags = self._active_tags()
        elif t == "img":
            src = attrs_d.get("src", "").strip()
            alt = attrs_d.get("alt", "").strip()
            decl_w, decl_h = _extract_img_hints(attrs_d)
            if (decl_w is not None and decl_w <= 3) or (decl_h is not None and decl_h <= 3):
                return
            src_lower = src.lower()
            if any(h in src_lower for h in _TRACKING_URL_HINTS):
                return
            if src:
                inline_hint = (
                    (decl_h is not None and decl_h <= 46)
                    or (decl_w is not None and decl_w <= 140 and (decl_h is None or decl_h <= 48))
                    or self._link_href is not None
                )
                self.tokens.append((
                    "img",
                    {
                        "src": src,
                        "alt": alt,
                        "href": self._link_href,
                        "decl_w": decl_w,
                        "decl_h": decl_h,
                        "inline_hint": inline_hint,
                    },
                ))
                if self._row_stack:
                    self._row_stack[-1] += 1

    def handle_endtag(self, tag: str):
        t = tag.lower()
        if self._skip_stack:
            if t in self._skip_stack:
                idx = len(self._skip_stack) - 1 - self._skip_stack[::-1].index(t)
                del self._skip_stack[idx:]
            return

        if t == "a" and self._link_href is not None:
            raw_label = re.sub(r"\s+", " ", _INVISIBLE_SPACER_RE.sub("", "".join(self._link_text_buf))).strip()
            href = self._link_href
            is_cta = self._link_is_cta
            tags = self._link_tags
            self._link_href = None
            self._link_is_cta = False
            self._link_text_buf = []
            self._link_tags = ()
            if raw_label:
                display = shorten_url_display(raw_label) if raw_label.lower().startswith(("http://", "https://")) else raw_label
                self.tokens.append(("link", (display, href, tags, is_cta)))
                if self._row_stack:
                    self._row_stack[-1] += 1

        for idx in range(len(self._style_stack) - 1, -1, -1):
            if self._style_stack[idx][0] == t:
                del self._style_stack[idx:]
                break

        if t in _BLOCK_END_GAP_TAGS:
            self._ensure_blank_line()
        elif t in _LINE_BREAK_TAGS:
            if t == "tr":
                had_content = self._row_stack.pop() if self._row_stack else 1
                if had_content:
                    self._ensure_newline()
            else:
                self._ensure_newline()
        elif t in ("ul", "ol") and self._list_stack:
            self._list_stack.pop()
            self._ensure_newline()

    def handle_data(self, data: str):
        if self._skip_stack:
            return
        cleaned = _INVISIBLE_SPACER_RE.sub("", data)
        active = self._active_tags()
        if "code" in active and "pre" in [tag for tag, _ in self._style_stack]:
            cleaned = cleaned.replace("\r\n", "\n")
        else:
            cleaned = re.sub(r"[ \t\r\n]+", " ", cleaned)

        if not cleaned:
            return

        # Skip pure &nbsp; spacer cells unless we're inside an active sentence
        if cleaned.strip("\xa0 ") == "":
            if self._link_href is not None:
                return
            if not self.tokens or (self.tokens[-1][0] == "text" and self.tokens[-1][1][0].endswith(("\n", " "))):
                return
            cleaned = " "

        if self._link_href is not None:
            self._link_text_buf.append(cleaned)
            return

        if cleaned == " " and (not self.tokens or (self.tokens[-1][0] == "text" and self.tokens[-1][1][0].endswith(("\n", " ")))):
            return

        if self._row_stack and cleaned.strip():
            self._row_stack[-1] += 1

        self.tokens.append(("text", (cleaned, active)))

    def _active_tags(self) -> tuple[str, ...]:
        merged: list[str] = []
        seen: set[str] = set()
        for _tag, tag_tuple in self._style_stack:
            for item in tag_tuple:
                if item not in seen:
                    seen.add(item)
                    merged.append(item)
        return tuple(merged)

    def _emit_newline(self, count: int = 1):
        if not self.tokens:
            return
        self.tokens.append(("text", ("\n" * count, ())))

    def _ensure_newline(self):
        if not self.tokens:
            return
        if self.tokens[-1][0] == "text" and self.tokens[-1][1][0].endswith("\n"):
            return
        self._emit_newline(1)

    def _ensure_blank_line(self):
        if not self.tokens:
            return
        if self.tokens[-1][0] == "text":
            txt = self.tokens[-1][1][0]
            if txt.endswith("\n\n"):
                return
            if txt.endswith("\n"):
                self._emit_newline(1)
                return
        self._emit_newline(2)


def configure_reader_tags(text_widget: tk.Text) -> None:
    text_widget.tag_configure(
        "h1",
        font=(theme.FONT_FAMILY, 12, "bold"),
        foreground=theme.TEXT_PRIMARY,
        spacing1=6,
        spacing3=3,
    )
    text_widget.tag_configure(
        "h3",
        font=(theme.FONT_FAMILY, 10, "bold"),
        foreground=theme.TEXT_PRIMARY,
        spacing1=4,
        spacing3=2,
    )
    text_widget.tag_configure("bold", font=(theme.FONT_FAMILY, 9, "bold"))
    text_widget.tag_configure("italic", font=(theme.FONT_FAMILY, 9, "italic"))
    text_widget.tag_configure("underline", underline=True)
    text_widget.tag_configure(
        "code",
        font=("Consolas", 9),
        background=theme.CODE_BG,
        foreground=theme.CODE_FG,
    )
    text_widget.tag_configure(
        "quote",
        lmargin1=14,
        lmargin2=14,
        foreground=theme.TEXT_SECONDARY,
    )
    text_widget.tag_configure("center", justify="center")
    text_widget.tag_configure("hr", foreground=theme.BORDER)
    text_widget.tag_configure("link", foreground=theme.LINK_COLOR, underline=True)
    text_widget.tag_configure(
        "cta_btn",
        background=theme.CTA_BG,
        foreground=theme.ACCENT,
        font=(theme.FONT_FAMILY, 9, "bold"),
        underline=False,
    )
    text_widget.tag_bind("link", "<Enter>", lambda _e: text_widget.configure(cursor="hand2"))
    text_widget.tag_bind("link", "<Leave>", lambda _e: text_widget.configure(cursor=""))
    text_widget.tag_bind("cta_btn", "<Enter>", lambda _e: text_widget.configure(cursor="hand2"))
    text_widget.tag_bind("cta_btn", "<Leave>", lambda _e: text_widget.configure(cursor=""))


def _insert_plain_with_short_links(
    text_widget: tk.Text,
    text: str,
    link_counter: list[int],
    extra_tags: tuple[str, ...] = (),
) -> None:
    pos = 0
    for m in URL_RE.finditer(text):
        if m.start() > pos:
            text_widget.insert("end", text[pos:m.start()], extra_tags)
        url = m.group(1)
        link_counter[0] += 1
        tag_name = f"url_{link_counter[0]}"
        text_widget.insert("end", shorten_url_display(url), ("link", tag_name, *extra_tags))
        text_widget.tag_bind(tag_name, "<Button-1>", lambda _e, u=url: webbrowser.open(u))
        pos = m.end()
    if pos < len(text):
        text_widget.insert("end", text[pos:], extra_tags)


def _bind_image_interaction(
    text_widget: tk.Text,
    idx: str,
    img_end: str,
    tag_name: str,
    href: str | None,
    src_path: str | None,
    alt_text: str,
    on_image_open: Callable[[Path, str], None] | None,
) -> None:
    text_widget.tag_add(tag_name, idx, img_end)
    if href:
        text_widget.tag_bind(tag_name, "<Button-1>", lambda _e, u=href: webbrowser.open(u))
        text_widget.tag_bind(tag_name, "<Enter>", lambda _e: text_widget.configure(cursor="hand2"))
        text_widget.tag_bind(tag_name, "<Leave>", lambda _e: text_widget.configure(cursor=""))
    elif src_path and on_image_open is not None:
        text_widget.tag_bind(
            tag_name,
            "<Double-Button-1>",
            lambda _e, p=Path(src_path), t=alt_text or "Email Image": on_image_open(p, t),
        )
        text_widget.tag_bind(tag_name, "<Enter>", lambda _e: text_widget.configure(cursor="hand2"))
        text_widget.tag_bind(tag_name, "<Leave>", lambda _e: text_widget.configure(cursor=""))


def _place_loaded_image(
    text_widget: tk.Text,
    photo: ImageTk.PhotoImage,
    w: int,
    h: int,
    inline_hint: bool,
    image_refs: list[Any],
    href: str | None,
    src_path: str | None,
    alt_text: str,
    on_image_open: Callable[[Path, str], None] | None,
    insert_index: str = "end",
) -> None:
    if not text_widget.winfo_exists():
        return
    is_inline = inline_hint and h <= 48 and w <= 190
    if insert_index == "end":
        before = text_widget.get("end-2c", "end-1c") if text_widget.index("end-1c") != "1.0" else ""
        if not is_inline and before not in ("", "\n"):
            text_widget.insert("end", "\n")
        elif is_inline and before not in ("", "\n", " "):
            text_widget.insert("end", " ")
        idx = text_widget.index("end-1c")
        text_widget.image_create("end", image=photo, padx=3 if is_inline else 2, pady=1 if is_inline else 5)
        img_end = text_widget.index("end-1c")
        if not is_inline:
            text_widget.insert("end", "\n")
    else:
        idx = text_widget.index(insert_index)
        prev_char = text_widget.get(f"{idx} -1c", idx) if idx != "1.0" else ""
        if not is_inline and prev_char not in ("", "\n"):
            text_widget.insert(idx, "\n")
            idx = text_widget.index(f"{idx} +1c")
        elif is_inline and prev_char not in ("", "\n", " "):
            text_widget.insert(idx, " ")
            idx = text_widget.index(f"{idx} +1c")
        text_widget.image_create(idx, image=photo, padx=3 if is_inline else 2, pady=1 if is_inline else 5)
        img_end = text_widget.index(f"{idx} +1c")
        if not is_inline:
            text_widget.insert(img_end, "\n")

    image_refs.append(photo)
    tag_name = f"img_item_{len(image_refs)}"
    _bind_image_interaction(text_widget, idx, img_end, tag_name, href, src_path, alt_text, on_image_open)


def _fetch_remote_image_async(
    text_widget: tk.Text,
    url: str,
    mark_name: str,
    render_token: int,
    token_getter,
    image_refs: list[Any],
    viewport_width: int,
    decl_w: int | None,
    decl_h: int | None,
    inline_hint: bool,
    href: str | None = None,
    alt_text: str = "",
    on_image_open: Callable[[Path, str], None] | None = None,
) -> None:
    def worker():
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=8) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "image" not in ctype and not url.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
                    return
                data = resp.read(5 * 1024 * 1024)
            ext = ".png"
            if "jpeg" in ctype or "jpg" in ctype:
                ext = ".jpg"
            elif "gif" in ctype:
                ext = ".gif"
            elif "webp" in ctype:
                ext = ".webp"
            cached = mail_cache.save_cached_remote_image(url, data, ext=ext)

            def apply_ui():
                if not text_widget.winfo_exists() or token_getter() != render_token:
                    return
                photo, w, h = _load_photo_from_path(
                    str(cached),
                    viewport_width=viewport_width,
                    decl_w=decl_w,
                    decl_h=decl_h,
                )
                if photo is not None:
                    state_before = text_widget.cget("state")
                    text_widget.configure(state="normal")
                    _place_loaded_image(
                        text_widget,
                        photo,
                        w,
                        h,
                        inline_hint,
                        image_refs,
                        href,
                        str(cached),
                        alt_text,
                        on_image_open,
                        insert_index=mark_name,
                    )
                    text_widget.configure(state=state_before)

            text_widget.after(0, apply_ui)
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


def render_email_body(
    text_widget: tk.Text,
    mail: dict[str, Any],
    image_refs: list[Any],
    render_token: int,
    token_getter,
    viewport_width: int = 560,
    on_image_open: Callable[[Path, str], None] | None = None,
) -> None:
    image_refs.clear()
    configure_reader_tags(text_widget)
    text_widget.configure(state="normal")
    text_widget.delete("1.0", "end")

    # Use live width of the reading pane when already mapped on screen
    if text_widget.winfo_exists():
        measured = text_widget.winfo_width()
        if measured > 160:
            viewport_width = max(320, measured - 36)

    raw_html = (mail.get("html") or "").strip()
    inline_cids: dict[str, str] = mail.get("inline_cids") or {}
    link_counter = [0]

    if not raw_html:
        _insert_plain_with_short_links(text_widget, mail.get("body") or "", link_counter)
        text_widget.configure(state="disabled")
        return

    parser = _MailHTMLParser()
    try:
        parser.feed(raw_html)
        parser.close()
    except Exception:
        _insert_plain_with_short_links(text_widget, mail.get("body") or "", link_counter)
        text_widget.configure(state="disabled")
        return

    blank_run = 0
    hr_chars = max(30, min(68, viewport_width // 9))
    for kind, val in parser.tokens:
        if kind == "text":
            txt, tags = val
            if txt.strip() == "":
                nl_count = txt.count("\n")
                if nl_count > 0:
                    if blank_run >= 2:
                        continue
                    blank_run += nl_count
                    txt = "\n" * min(nl_count, 2)
                elif blank_run >= 2:
                    continue
            else:
                blank_run = 0

            if "code" not in tags and URL_RE.search(txt):
                _insert_plain_with_short_links(text_widget, txt, link_counter, extra_tags=tags)
            else:
                text_widget.insert("end", txt, tags)
        elif kind == "hr":
            blank_run = 0
            text_widget.insert("end", "─" * hr_chars, ("hr",))
        elif kind == "link":
            blank_run = 0
            display, href, tags, is_cta = val
            link_counter[0] += 1
            tag_name = f"url_{link_counter[0]}"
            if is_cta:
                text_widget.insert("end", f"  {display}  ", ("cta_btn", tag_name))
            else:
                text_widget.insert("end", display, ("link", tag_name, *tags))
            text_widget.tag_bind(tag_name, "<Button-1>", lambda _e, u=href: webbrowser.open(u))
        elif kind == "img":
            blank_run = 0
            src = val["src"]
            href = val.get("href")
            alt_text = val.get("alt") or ""
            decl_w = val.get("decl_w")
            decl_h = val.get("decl_h")
            inline_hint = bool(val.get("inline_hint"))
            photo = None
            w = 0
            h = 0
            src_path: str | None = None

            if src.lower().startswith("cid:"):
                cid_key = src[4:].strip("<> ")
                local_path = inline_cids.get(cid_key) or inline_cids.get(cid_key.lower())
                if local_path:
                    src_path = local_path
                    photo, w, h = _load_photo_from_path(
                        local_path,
                        viewport_width=viewport_width,
                        decl_w=decl_w,
                        decl_h=decl_h,
                    )
            elif src.lower().startswith("data:image/") and ";base64," in src:
                try:
                    b64_part = src.split(";base64,", 1)[1]
                    raw_img = base64.b64decode(b64_part)
                    photo, w, h = _load_photo_from_bytes(
                        raw_img,
                        viewport_width=viewport_width,
                        decl_w=decl_w,
                        decl_h=decl_h,
                    )
                except Exception:
                    photo = None
            elif src.lower().startswith(("http://", "https://")):
                cached = mail_cache.get_cached_remote_image(src)
                if cached is not None:
                    src_path = str(cached)
                    photo, w, h = _load_photo_from_path(
                        src_path,
                        viewport_width=viewport_width,
                        decl_w=decl_w,
                        decl_h=decl_h,
                    )
                else:
                    mark_name = f"img_mark_{len(image_refs)}_{text_widget.index('end-1c').replace('.', '_')}"
                    text_widget.mark_set(mark_name, "end-1c")
                    text_widget.mark_gravity(mark_name, "left")
                    _fetch_remote_image_async(
                        text_widget,
                        src,
                        mark_name,
                        render_token,
                        token_getter,
                        image_refs,
                        viewport_width=viewport_width,
                        decl_w=decl_w,
                        decl_h=decl_h,
                        inline_hint=inline_hint,
                        href=href,
                        alt_text=alt_text,
                        on_image_open=on_image_open,
                    )
                    continue

            if photo is not None:
                _place_loaded_image(
                    text_widget,
                    photo,
                    w,
                    h,
                    inline_hint,
                    image_refs,
                    href,
                    src_path,
                    alt_text,
                    on_image_open,
                    insert_index="end",
                )

    text_widget.configure(state="disabled")


_SCRIPT_TAG_RE = re.compile(r"<script\b[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL)
_IFRAME_TAG_RE = re.compile(r"<iframe\b[^>]*>.*?</iframe>", re.IGNORECASE | re.DOTALL)
_EXT_CSS_RE = re.compile(r"<link\b[^>]*rel\s*=\s*[\"']?stylesheet[\"']?[^>]*>", re.IGNORECASE)
_GRADIENT_RE = re.compile(
    r"background(?:-image)?\s*:\s*linear-gradient\([^)]*?(#[0-9a-fA-F]{3,8}|rgb\([^)]+\))[^)]*\)",
    re.IGNORECASE,
)
_HEAD_CLOSE_RE = re.compile(r"</head>", re.IGNORECASE)
_SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
_TRANSPARENT_1PX_PNG: bytes | None = None


def _get_transparent_1px() -> bytes:
    global _TRANSPARENT_1PX_PNG
    if _TRANSPARENT_1PX_PNG is None:
        buf = io.BytesIO()
        Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(buf, format="PNG")
        _TRANSPARENT_1PX_PNG = buf.getvalue()
    return _TRANSPARENT_1PX_PNG


def _normalize_image_bytes(raw: bytes, ctype: str, url: str) -> tuple[bytes, str]:
    if "svg" in ctype or url.lower().endswith(".svg"):
        return raw, "image/svg+xml"
    try:
        im = Image.open(io.BytesIO(raw))
        if im.size[0] <= 1 or im.size[1] <= 1:
            return _get_transparent_1px(), "image/png"
        if getattr(im, "is_animated", False):
            return raw, "image/gif"
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA")
        out = io.BytesIO()
        im.save(out, format="PNG")
        return out.getvalue(), "image/png"
    except Exception:
        return _get_transparent_1px(), "image/png"


def fetch_html_resource(
    url: str,
    data: str = "",
    method: str = "GET",
    decode: str | None = None,
    insecure: bool = False,
    cafile: str | None = None,
    headers: Any = (),
    timeout: int = 8,
) -> tuple[str, Any, str, int]:
    """Fetch HTML/image resources for HtmlFrame with certifi SSL, caching, and PNG normalization."""
    clean_url = url.replace(" ", "%20")

    if clean_url.startswith("file://"):
        local_path = Path(url2pathname(urlparse(clean_url).path))
        if local_path.is_file():
            norm_bytes, ftype = _normalize_image_bytes(local_path.read_bytes(), "", str(local_path))
            return clean_url, norm_bytes, ftype, 200
        return clean_url, _get_transparent_1px(), "image/png", 200

    if clean_url.startswith("data:"):
        if ";base64," in clean_url:
            try:
                hdr, b64_part = clean_url.split(";base64,", 1)
                raw = base64.b64decode(b64_part)
                norm_bytes, ftype = _normalize_image_bytes(raw, hdr.lower(), "")
                return clean_url, norm_bytes, ftype, 200
            except Exception:
                return clean_url, _get_transparent_1px(), "image/png", 200
        return clean_url, _get_transparent_1px(), "image/png", 200

    if "fonts.googleapis.com" in clean_url.lower() or clean_url.lower().endswith(".css"):
        return clean_url, "", "text/css", 200

    cached = mail_cache.get_cached_remote_image(clean_url)
    if cached is not None and cached.exists():
        return clean_url, cached.read_bytes(), "image/png", 200

    try:
        req = Request(
            clean_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept-Encoding": "gzip, deflate",
            },
        )
        with urlopen(req, context=_SSL_CONTEXT, timeout=min(timeout or 8, 8)) as resp:
            raw = resp.read(5 * 1024 * 1024)
            final_url = resp.geturl()
            ctype = (resp.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip().lower()
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            if enc == "gzip":
                raw = gzip.decompress(raw)
            elif enc == "deflate":
                try:
                    raw = zlib.decompress(raw)
                except zlib.error:
                    raw = zlib.decompressobj(-zlib.MAX_WBITS).decompress(raw)
    except Exception:
        return clean_url, _get_transparent_1px(), "image/png", 200

    is_img = ctype.startswith("image/") or any(
        final_url.lower().split("?", 1)[0].endswith(ext)
        for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico")
    )
    if is_img:
        norm_bytes, ftype = _normalize_image_bytes(raw, ctype, final_url)
        if ftype == "image/png" and len(norm_bytes) > len(_get_transparent_1px()):
            try:
                mail_cache.save_cached_remote_image(clean_url, norm_bytes, ext=".png")
            except Exception:
                pass
        return final_url, norm_bytes, ftype, 200

    text_data = raw.decode(decode or "utf-8", errors="ignore")
    return final_url, text_data, ctype, 200


def _format_plain_text_to_html(body_text: str) -> str:
    parts: list[str] = []
    pos = 0
    for m in URL_RE.finditer(body_text):
        if m.start() > pos:
            parts.append(html_lib.escape(body_text[pos:m.start()]))
        url = m.group(1)
        safe_href = html_lib.escape(url, quote=True)
        safe_label = html_lib.escape(shorten_url_display(url))
        parts.append(f'<a href="{safe_href}">{safe_label}</a>')
        pos = m.end()
    if pos < len(body_text):
        parts.append(html_lib.escape(body_text[pos:]))
    body_html = "".join(parts).replace("\r\n", "\n").replace("\n", "<br>\n")
    return (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"></head>"
        "<body><div style=\"font-family:'Segoe UI',Arial,sans-serif;font-size:13px;line-height:1.55;\">"
        f"{body_html}</div></body></html>"
    )


def prepare_html_document(mail: dict[str, Any]) -> str:
    """Prepare complete sanitized HTML email with inline cid URIs and responsive base styles."""
    raw_html = (mail.get("html") or "").strip()
    is_plain_only = not raw_html
    if is_plain_only:
        raw_html = _format_plain_text_to_html(mail.get("body") or "(Empty body)")

    doc = _SCRIPT_TAG_RE.sub("", raw_html)
    doc = _IFRAME_TAG_RE.sub("", doc)
    doc = _EXT_CSS_RE.sub("", doc)
    doc = _GRADIENT_RE.sub(r"background-color:\1", doc)

    inline_cids: dict[str, str] = mail.get("inline_cids") or {}
    for cid, local_path in inline_cids.items():
        if local_path and Path(local_path).is_file():
            uri = Path(local_path).as_uri()
            doc = re.sub(rf"cid:{re.escape(cid)}", uri, doc, flags=re.IGNORECASE)

    # Keep HTML newsletters on a clean light paper canvas so transparent logos & images never black out
    bg_col = theme.BG_CARD if is_plain_only else "#FFFFFF"
    fg_col = theme.TEXT_PRIMARY if is_plain_only else "#1F2328"
    link_col = theme.LINK_COLOR if is_plain_only else "#1F4E79"
    code_bg = theme.CODE_BG if is_plain_only else "#F0F4F8"
    code_fg = theme.CODE_FG if is_plain_only else "#1E293B"

    base_css = (
        "<style id=\"gmail-assistant-base\">"
        f"html, body {{ margin: 0; padding: 10px 14px; font-family: 'Segoe UI', Arial, sans-serif; "
        f"font-size: 13px; line-height: 1.48; color: {fg_col}; background-color: {bg_col}; }}"
        "img { border: 0; }"
        "img[width='1'], img[height='1'], img[width='0'], img[height='0'] { display: none !important; }"
        f"a {{ color: {link_col}; }}"
        f"pre, code {{ background: {code_bg}; color: {code_fg}; padding: 2px 4px; border-radius: 3px; }}"
        "</style>"
    )

    if _HEAD_CLOSE_RE.search(doc):
        doc = _HEAD_CLOSE_RE.sub(base_css + "</head>", doc, count=1)
    elif "<body" in doc.lower():
        doc = re.sub(r"(<body\b[^>]*>)", base_css + r"\1", doc, count=1, flags=re.IGNORECASE)
    else:
        doc = f"<!DOCTYPE html><html><head><meta charset=\"utf-8\">{base_css}</head><body>{doc}</body></html>"
    return doc
