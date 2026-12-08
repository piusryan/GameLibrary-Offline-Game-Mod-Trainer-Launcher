import os, sys, math, time, threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

import customtkinter as ctk
from PIL import Image, ImageTk, ImageFilter, ImageEnhance, ImageDraw, ImageFont

# reuse backend logic from launcher.py
from launcher import (
    load_db, save_db, scan_library, launch_path, ROOT, DB_PATH,
    pick_main_exe, find_cover, uid, pretty_name,
    prettify_trainer_name, guess_target,
)

APP_DIR = Path(__file__).resolve().parent
ASSETS = APP_DIR / "assets"
DOWNLOADS = Path.home() / "Downloads"
WALLPAPER_CANDIDATES = [
    DOWNLOADS / "1403435.png",
    DOWNLOADS / "1b.jpg",
    DOWNLOADS / "1.jpg",
    DOWNLOADS / "3.png",
    ASSETS / "gamelibrary.png",
]

# ----------------------------------------------------------------------------
# palette
# ----------------------------------------------------------------------------
BG        = "#070a0e"
SIDEBAR   = "#0a0e14"
CARD      = "#0f151d"
CARD2     = "#131b25"
CARD3     = "#172231"
LINE      = "#1e2a38"
LINE2     = "#2b3d50"
TEXT      = "#e9f1f7"
MUTED     = "#8a97a6"
SUBTLE    = "#5f6c7a"
ACCENT    = "#7cff6b"
ACCENT_HI = "#a6ff9a"
ACCENT_INK= "#06140a"
ACCENT_SOFT = "#12251a"
ACCENT_LINE = "#284b30"
ACCENT2   = "#37e0a8"
GOLD      = "#f3d268"
GOLD_SOFT = "#2a2411"
DANGER    = "#ff6b6b"
DANGER_SOFT = "#2a1414"
BLUE      = "#4aa8ff"

HEAD = "Bahnschrift"
BODY = "Segoe UI"
MONO = "Consolas"

COVER_W, COVER_H = 214, 276
CARD_GAP = 16

ctk.set_appearance_mode("dark")


def F(size, weight="normal", family=BODY):
    return (family, size, weight)


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _gradient(w, h, c1, c2, horizontal=True):
    base = Image.new("RGB", (w, h), c1)
    px = base.load()
    r1, g1, b1 = c1
    r2, g2, b2 = c2
    if horizontal:
        for x in range(w):
            t = x / max(1, w - 1)
            col = (int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))
            for y in range(h):
                px[x, y] = col
    else:
        for y in range(h):
            t = y / max(1, h - 1)
            col = (int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))
            for x in range(w):
                px[x, y] = col
    return base


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        self.title("Game Library")
        self.geometry("1280x760")
        self.minsize(980, 640)
        self.configure(fg_color=BG)

        self.db = load_db()
        scan_library(self.db)
        self.db = load_db()

        self.view = "games"
        self.filter_target = "all"
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.render_content())

        self._img_cache = {}
        self._hero_photo = None
        self._brand_photo = None
        self._ring_photo = None
        self._ring_after = None
        self._pulse = 0.3
        self._pulse_dir = 1
        self._scanning = False
        self._last_cols = None
        self._maximized = False
        self._normal_geo = None
        self._drag_offset = (0, 0)
        self._wallpaper_cache = None  # cache wallpaper to avoid recomputing
        self._wallpaper_cache_time = 0

        try:
            here = ASSETS
            base = Path(getattr(sys, "_MEIPASS", here))
            self._ico_path = None
            for ico in (base / "gamelibrary.ico", here / "gamelibrary.ico"):
                if ico.exists():
                    self._ico_path = str(ico)
                    self.iconbitmap(self._ico_path)
                    break
        except Exception:
            self._ico_path = None

        self._apply_custom_titlebar()
        self._build_ui()
        self._bind_resize()
        self.after(60, self._fade_in)
        self.after(15000, self._auto_scan)

    # ------------------------------------------------------------------ layout
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_titlebar()
        self.body = ctk.CTkFrame(self, corner_radius=0, fg_color=BG)
        self.body.grid(row=1, column=0, sticky="nsew")
        self.body.grid_columnconfigure(1, weight=1)
        self.body.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self.body, width=304, corner_radius=0, fg_color=SIDEBAR)
        self.sidebar.grid(row=0, column=0, sticky="nsw")
        self.sidebar.grid_propagate(False)

        self.main = ctk.CTkFrame(self.body, corner_radius=0, fg_color=BG)
        self.main.grid(row=0, column=1, sticky="nsew")

        self._build_sidebar()
        self._build_topbar()
        self._build_content()
        # let geometry settle before first render to avoid cropped initial layout
        self.after(50, self._initial_layout_fix)

    # ------------------------------------------------------------ title bar
    def _apply_custom_titlebar(self):
        try:
            self.overrideredirect(True)
        except Exception:
            return

    def _initial_layout_fix(self):
        # Fix initial overrideredirect/canvas geometry glitch: force a real layout pass, then render.
        if not self.winfo_exists():
            return
        try:
            self.update_idletasks()
            w, h = self.winfo_width(), self.winfo_height()
            self.geometry(f"{w+1}x{h+1}")
            self.update_idletasks()
            self.geometry(f"{w}x{h}")
            self.update_idletasks()
            self._force_initial_render(tries=12)
        except Exception:
            pass

    def _force_initial_render(self, tries=8):
        if not self.winfo_exists() or not hasattr(self, "scroll"):
            return
        self.update_idletasks()
        sw = self.scroll.winfo_width()
        if sw < 120 and tries > 0:
            self.after(80, lambda: self._force_initial_render(tries - 1))
            return
        self._last_cols = None
        self.render_content(animate=False)

    def _on_root_configure(self, event=None):
        if event is not None and getattr(event, "widget", None) not in (self, None):
            return
        if not hasattr(self, "scroll") or not self.winfo_exists():
            return
        size = (self.winfo_width(), self.winfo_height())
        if size == getattr(self, "_last_size", (0, 0)):
            return
        self._last_size = size
        if hasattr(self, "_root_cfg_job") and self._root_cfg_job:
            try:
                self.after_cancel(self._root_cfg_job)
            except Exception:
                pass
        self._root_cfg_job = self.after(150, self._render_content_safe)

    def _reflow_layout(self):
        if not self.winfo_exists() or not hasattr(self, "scroll"):
            return
        try:
            self.update_idletasks()
            # force a clean layout pass after initial map
            self._last_cols = None
            self.render_content(animate=False)
        except Exception:
            pass

    def _render_content_safe(self):
        self._grid_job = None
        if not self.winfo_exists() or not hasattr(self, "scroll"):
            return
        cols = self._calc_cols()
        if cols == self._last_cols and self.scroll.winfo_children():
            try:
                self.scroll._parent_canvas.configure(scrollregion=self.scroll._parent_canvas.bbox("all"))
            except Exception:
                pass
            return
        self.render_content(animate=False)

    def _sync_taskbar(self):
        # keep the app visible in the Windows taskbar while overrideredirect is active
        if os.name != "nt" or self._taskbar_fixed:
            return
        try:
            import ctypes
            GWL_EXSTYLE = -20
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            # apply style without withdraw/deiconify flicker
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOZORDER = 0x0004
            SWP_FRAMECHANGED = 0x0020
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                              SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
            self._taskbar_fixed = True
        except Exception:
            pass

    def _build_titlebar(self):
        bar = ctk.CTkFrame(self, height=58, corner_radius=0, fg_color="#1a1d2e", border_width=0)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(2, weight=1)
        self._titlebar = bar

        self._tb_glow = tk.Canvas(bar, width=280, height=58, bg="#1a1d2e", highlightthickness=0, bd=0)
        self._tb_glow.grid(row=0, column=0, sticky="w")
        self._draw_titlebar_glow()
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.place(x=14, y=7)

        icon = ctk.CTkLabel(
            left, text="GL", width=30, height=30, corner_radius=8,
            fg_color=ACCENT, text_color=ACCENT_INK, font=(HEAD, 11, "bold"),
        )
        icon.pack(side="left")
        ctk.CTkLabel(
            left, text="GAME LIBRARY", text_color=TEXT, font=(HEAD, 12, "bold"),
        ).pack(side="left", padx=(10, 6))
        ctk.CTkLabel(
            left, text="OFFLINE", text_color="#8fe39b", font=(MONO, 8, "bold"),
        ).pack(side="left", pady=(2, 0))

        center = ctk.CTkFrame(bar, fg_color="transparent")
        center.grid(row=0, column=2)
        ctk.CTkLabel(
            center, text="PREMIUM LOCAL LAUNCHER", text_color=SUBTLE, font=(MONO, 8, "bold"),
        ).pack()

        ctrls = ctk.CTkFrame(bar, fg_color="transparent")
        ctrls.grid(row=0, column=3, sticky="e", padx=(0, 8))
        self._tb_min = self._title_btn(ctrls, "\u2013", self._minimize, hover=CARD2)
        self._tb_min.pack(side="left", padx=2)
        self._tb_max = self._title_btn(ctrls, "\u25a1", self._toggle_maximize, hover=CARD2)
        self._tb_max.pack(side="left", padx=2)
        self._tb_close = self._title_btn(ctrls, "\u00d7", self._close_app, hover="#8f2f2f", hover_fg="#ffffff")
        self._tb_close.pack(side="left", padx=(2, 0))

        for w in (bar, self._tb_glow):
            w.bind("<ButtonPress-1>", self._start_move)
            w.bind("<B1-Motion>", self._on_move)
            w.bind("<Double-Button-1>", lambda _e: self._toggle_maximize())
        left.bind("<ButtonPress-1>", self._start_move)
        left.bind("<B1-Motion>", self._on_move)
        left.bind("<Double-Button-1>", lambda _e: self._toggle_maximize())
        for child in left.winfo_children():
            child.bind("<ButtonPress-1>", self._start_move)
            child.bind("<B1-Motion>", self._on_move)
            child.bind("<Double-Button-1>", lambda _e: self._toggle_maximize())
        for child in center.winfo_children():
            child.bind("<ButtonPress-1>", self._start_move)
            child.bind("<B1-Motion>", self._on_move)
            child.bind("<Double-Button-1>", lambda _e: self._toggle_maximize())

        self._tb_line = tk.Canvas(bar, height=1, bg="#0b1016", highlightthickness=0, bd=0)
        self._tb_line.place(relx=0, rely=1.0, relwidth=1.0, anchor="sw")
        self._tb_line_phase = 0
        self._animate_titleline()

    def _draw_titlebar_glow(self):
        c = self._tb_glow
        c.delete("all")
        c.create_oval(-30, -60, 180, 80, fill="#12331a", outline="")
        c.create_oval(120, -40, 260, 60, fill="#0f2430", outline="")

    def _animate_titleline(self):
        if not hasattr(self, "_tb_line") or not self.winfo_exists():
            return
        w = max(self.winfo_width(), 600)
        c = self._tb_line
        c.delete("all")
        c.create_rectangle(0, 0, w, 2, fill="#1a2632", outline="")
        x = (self._tb_line_phase % (w + 180)) - 180
        c.create_rectangle(x, 0, x + 180, 2, fill=ACCENT, outline="")
        c.create_rectangle(x + 120, 0, x + 180, 2, fill=ACCENT_HI, outline="")
        self._tb_line_phase += 14
        self.after(40, self._animate_titleline)

    def _title_btn(self, parent, text, command, hover=CARD2, hover_fg=TEXT):
        btn = ctk.CTkButton(
            parent, text=text, width=54, height=40, corner_radius=10,
            fg_color="#141b24", hover_color=hover, text_color=MUTED,
            font=F(17, "bold"), command=command,
        )
        btn._hover_fg = hover_fg
        btn.bind("<Enter>", lambda _e: btn.configure(text_color=hover_fg, fg_color=hover))
        btn.bind("<Leave>", lambda _e: btn.configure(text_color=MUTED, fg_color="#141b24"))
        return btn

    def _start_move(self, event):
        if self._maximized or self._resize_dir:
            return
        try:
            x = event.x_root - self.winfo_rootx()
            y = event.y_root - self.winfo_rooty()
            if self._edge_dir(x, y):
                return
        except Exception:
            pass
        self._drag_offset = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _on_move(self, event):
        if self._maximized or self._resize_dir:
            return
        x = event.x_root - self._drag_offset[0]
        y = event.y_root - self._drag_offset[1]
        self.geometry(f"+{x}+{y}")

    def _minimize(self):
        # overrideredirect windows need a brief normal state to minimize on Windows
        self.overrideredirect(False)
        self.iconify()
        def restore_override():
            if not self.winfo_exists():
                return
            if str(self.state()) == "iconic":
                self.after(120, restore_override)
            else:
                try:
                    self.overrideredirect(True)
                except Exception:
                    pass
        self.after(120, restore_override)

    def _toggle_maximize(self):
        if not self._maximized:
            self._normal_geo = self.geometry()
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            self.geometry(f"{sw}x{sh}+0+0")
            self._maximized = True
            self._tb_max.configure(text="\u2750")
        else:
            if self._normal_geo:
                self.geometry(self._normal_geo)
            self._maximized = False
            self._tb_max.configure(text="\u25a1")

    def _close_app(self):
        self.destroy()

    # --------------------------------------------------------------- resizing
    def _bind_resize(self):
        self._resize_margin = 10
        self._resize_dir = None
        self._resize_start = None
        for seq, fn in (("<Motion>", self._on_resize_motion), ("<ButtonPress-1>", self._start_resize),
                        ("<B1-Motion>", self._do_resize), ("<ButtonRelease-1>", self._stop_resize)):
            self.bind_all(seq, fn, add="+")

    def _edge_dir(self, x, y):
        if self._maximized:
            return None
        w, h, m = self.winfo_width(), self.winfo_height(), self._resize_margin
        left, right = x <= m, x >= w - m
        top, bottom = y <= m, y >= h - m
        if top and left: return "nw"
        if top and right: return "ne"
        if bottom and left: return "sw"
        if bottom and right: return "se"
        if left: return "w"
        if right: return "e"
        if top: return "n"
        if bottom: return "s"
        return None

    def _cursor_for(self, d):
        return {
            "n": "size_ns", "s": "size_ns", "e": "size_we", "w": "size_we",
            "nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw", "sw": "size_ne_sw",
        }.get(d, "")

    def _on_resize_motion(self, event):
        if self._resize_dir:
            return
        if event.widget is None:
            return
        try:
            x = event.x_root - self.winfo_rootx()
            y = event.y_root - self.winfo_rooty()
        except Exception:
            return
        inside = (0 <= x <= self.winfo_width() and 0 <= y <= self.winfo_height())
        if not inside:
            self.configure(cursor="")
            return
        d = self._edge_dir(x, y)
        self.configure(cursor=self._cursor_for(d) if d else "")

    def _start_resize(self, event):
        try:
            x = event.x_root - self.winfo_rootx()
            y = event.y_root - self.winfo_rooty()
        except Exception:
            return
        d = self._edge_dir(x, y)
        if not d:
            return
        self._resize_dir = d
        self._resize_start = (event.x_root, event.y_root, self.winfo_x(), self.winfo_y(),
                              self.winfo_width(), self.winfo_height())

    def _do_resize(self, event):
        if not self._resize_dir or not self._resize_start:
            return
        sx, sy, ox, oy, ow, oh = self._resize_start
        dx, dy = event.x_root - sx, event.y_root - sy
        x, y, w, h = ox, oy, ow, oh
        d = self._resize_dir
        minw, minh = 1180, 720
        if "e" in d:
            w = max(minw, ow + dx)
        if "s" in d:
            h = max(minh, oh + dy)
        if "w" in d:
            nw = max(minw, ow - dx)
            x = ox + (ow - nw)
            w = nw
        if "n" in d:
            nh = max(minh, oh - dy)
            y = oy + (oh - nh)
            h = nh
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _stop_resize(self, _event):
        self._resize_dir = None
        self._resize_start = None

    # ------------------------------------------------------------- wallpaper
    def _pick_wallpaper(self):
        for p in WALLPAPER_CANDIDATES:
            if p.exists():
                return p
        return None

    def _wallpaper_img(self, w, h, blur=1.4, bright=0.4, contrast=1.15, sat=1.05):
        # return cached wallpaper if size matches (wallpaper changes rarely)
        cw, ch = int(w), int(h)
        cache_key = (cw, ch, blur, bright, contrast, sat)
        if self._wallpaper_cache and cache_key in self._wallpaper_cache:
            return self._wallpaper_cache[cache_key]
        wp = self._pick_wallpaper()
        if wp and wp.exists():
            img = Image.open(wp).convert("RGB")
            iw, ih = img.size
            scale = max(w / iw, h / ih)
            nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
            img = img.resize((nw, nh), Image.LANCZOS)
            left = (nw - w) // 2
            top = (nh - h) // 2
            img = img.crop((left, top, left + w, top + h))
            if blur:
                img = img.filter(ImageFilter.GaussianBlur(radius=blur))
            img = ImageEnhance.Brightness(img).enhance(bright)
            img = ImageEnhance.Contrast(img).enhance(contrast)
            img = ImageEnhance.Color(img).enhance(sat)
        else:
            img = _gradient(w, h, (10, 20, 16), (8, 12, 18), horizontal=True)
        if not hasattr(self, "_wallpaper_cache"):
            self._wallpaper_cache = {}
        self._wallpaper_cache[cache_key] = img
        # keep cache size manageable - remove entries older than 5 different sizes
        if len(self._wallpaper_cache) > 10:
            # remove first entry
            first_key = next(iter(self._wallpaper_cache))
            del self._wallpaper_cache[first_key]
        return img

    # -------------------------------------------------------------- sidebar
    def _build_sidebar(self):
        sb = self.sidebar

        brand = tk.Canvas(sb, width=268, height=118, bg=SIDEBAR, highlightthickness=0, bd=0)
        brand.pack(padx=18, pady=(20, 14), anchor="w")
        self._brand_canvas = brand
        self._render_brand()

        nav = ctk.CTkFrame(sb, fg_color="transparent")
        nav.pack(fill="x", padx=14, pady=(4, 6))

        self.nav = {}
        items = [
            ("games", "GAMES", "\u25a3"),
            ("trainers", "MODS & CHEATS", "\u2699"),
            ("all", "ALL ITEMS", "\u2261"),
        ]
        for key, label, icon in items:
            self._nav_row(nav, key, label, icon)

        self._build_stats_card(sb)

        ctk.CTkFrame(sb, fg_color="transparent").pack(fill="both", expand=True)

        foot = ctk.CTkFrame(sb, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=(6, 20))
        ctk.CTkLabel(foot, text="\u25cf", text_color=ACCENT2, font=F(9), width=10).pack(side="left")
        ctk.CTkLabel(
            foot, text="100% offline  ·  files are never deleted",
            text_color=SUBTLE, font=F(10), anchor="w",
        ).pack(side="left", padx=(4, 0))

        self._refresh_nav_styles()

    def _render_brand(self):
        c = self._brand_canvas
        W, H = 268, 118
        try:
            img = self._wallpaper_img(W, H, blur=1.1, bright=0.5, contrast=1.2, sat=1.15)
            base = img.convert("RGBA")

            glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.ellipse([-120, -80, 220, 200], fill=(90, 230, 110, 110))
            glow = glow.filter(ImageFilter.GaussianBlur(46))
            base = Image.alpha_composite(base, glow)

            fade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            fd = ImageDraw.Draw(fade)
            for x in range(W):
                a = int(215 * (1 - x / W) ** 0.85)
                fd.line([(x, 0), (x, H)], fill=(9, 13, 12, a))
            base = Image.alpha_composite(base, fade)

            self._brand_photo = ImageTk.PhotoImage(base.convert("RGB"))
            c.delete("all")
            c.create_image(0, 0, image=self._brand_photo, anchor="nw")

            c.create_rectangle(14, 30, 62, 78, fill=ACCENT, outline=ACCENT_HI, width=1)
            c.create_text(38, 54, text="GL", fill=ACCENT_INK, font=(HEAD, 17, "bold"))
            c.create_text(76, 44, text="GAME LIBRARY", fill=TEXT, font=(HEAD, 14, "bold"), anchor="w")
            c.create_text(77, 66, text="OFFLINE  //  LOCAL", fill="#8fe39b", font=(MONO, 8, "bold"), anchor="w")
            c.create_line(77, 80, 150, 80, fill=ACCENT_LINE, width=2)
        except Exception:
            pass

    def _nav_row(self, parent, key, label, icon):
        row = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=12)
        row.pack(fill="x", pady=3)
        row.grid_columnconfigure(1, weight=1)

        indicator = ctk.CTkFrame(row, width=4, height=40, corner_radius=2, fg_color="transparent")
        indicator.grid(row=0, column=0, padx=(2, 0), pady=4)

        btn = ctk.CTkButton(
            row, text=f"  {icon}    {label}", anchor="w", height=44,
            corner_radius=12, fg_color="transparent", hover_color=CARD2,
            text_color=MUTED, font=F(12, "bold"), command=lambda k=key: self.switch_view(k),
        )
        btn.grid(row=0, column=1, sticky="ew", padx=(2, 0))

        count = ctk.CTkLabel(
            row, text="0", fg_color=CARD2, text_color=MUTED, corner_radius=9,
            font=(MONO, 10, "bold"), width=36, height=24,
        )
        count.grid(row=0, column=2, padx=(6, 6))

        for w in (row, count):
            w.bind("<Button-1>", lambda e, k=key: self.switch_view(k))
            w.configure(cursor="hand2")

        self.nav[key] = {"row": row, "indicator": indicator, "btn": btn, "count": count}

    def _build_stats_card(self, parent):
        card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        card.pack(fill="x", padx=16, pady=(16, 10))

        ctk.CTkLabel(
            card, text="LIBRARY OVERVIEW", text_color=SUBTLE,
            font=(MONO, 10, "bold"), anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 2))

        self._ring_px = 206
        self._ring_canvas = tk.Canvas(
            card, width=self._ring_px, height=self._ring_px,
            bg=CARD, highlightthickness=0, bd=0,
        )
        self._ring_canvas.pack(pady=(4, 2))

        legend = ctk.CTkFrame(card, fg_color="transparent")
        legend.pack(fill="x", padx=18, pady=(2, 8))
        legend.grid_columnconfigure((0, 1), weight=1, uniform="leg")
        self.legend_games = self._legend(legend, 0, ACCENT, "GAMES")
        self.legend_mods = self._legend(legend, 1, GOLD, "MODS")

        ctk.CTkFrame(card, fg_color=LINE, height=1).pack(fill="x", padx=18, pady=(4, 0))
        status = ctk.CTkFrame(card, fg_color="transparent")
        status.pack(fill="x", padx=18, pady=(10, 14))
        self._scan_dot = ctk.CTkLabel(status, text="\u25cf", text_color=ACCENT, font=F(10), width=12)
        self._scan_dot.pack(side="left")
        ctk.CTkLabel(status, text="AUTO-SCAN ACTIVE", text_color=MUTED, font=(MONO, 9, "bold")).pack(
            side="left", padx=(2, 0)
        )
        ctk.CTkLabel(status, text="every 15s", text_color=SUBTLE, font=(MONO, 9)).pack(side="right")

    def _legend(self, parent, col, color, label):
        f = ctk.CTkFrame(parent, fg_color="transparent")
        f.grid(row=0, column=col, sticky="w")
        ctk.CTkLabel(f, text="\u25cf", text_color=color, font=F(12), width=14).pack(side="left")
        ctk.CTkLabel(f, text=label, text_color=MUTED, font=F(10, "bold")).pack(side="left", padx=(2, 6))
        val = ctk.CTkLabel(f, text="0", text_color=TEXT, font=(MONO, 11, "bold"))
        val.pack(side="left")
        return val

    # --------------------------------------------------------- fancy total ring
    def _update_stats(self, animate=False):
        g = len(self.db.get("games", []))
        m = len(self.db.get("trainers", []))
        total = g + m
        self.legend_games.configure(text=str(g))
        self.legend_mods.configure(text=str(m))
        gf = (g / total) if total else 0.0
        mf = (m / total) if total else 0.0
        if animate and total > 0:
            if self._ring_after:
                try:
                    self.after_cancel(self._ring_after)
                except Exception:
                    pass
            steps = 24
            start = time.time()

            def step(n=0):
                if not self.winfo_exists():
                    return
                t = min(1.0, (time.time() - start) / 0.6)
                ease = 1 - (1 - t) ** 3
                self._render_ring(gf * ease, mf * ease, round(total * ease))
                if n < steps and t < 1.0:
                    self._ring_after = self.after(16, lambda: step(n + 1))
                else:
                    self._render_ring(gf, mf, total)
            step()
        else:
            self._render_ring(gf, mf, total)

    def _render_ring(self, gf, mf, shown_total):
        size = self._ring_px
        S = 3
        W = size * S
        pad = int(18 * S)
        box = [pad, pad, W - pad, W - pad]
        width = int(15 * S)
        start = -90.0

        if gf <= 0 and mf <= 0:
            g_ang = m_ang = 0.0
        else:
            g_ang = 360.0 * gf
            m_ang = 360.0 * mf

        glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        if g_ang > 0.5:
            gd.arc(box, start, start + g_ang, fill=(124, 255, 107, 150), width=width + 6 * S)
        if m_ang > 0.5:
            gd.arc(box, start + g_ang, start + g_ang + m_ang, fill=(243, 210, 104, 140), width=width + 6 * S)
        glow = glow.filter(ImageFilter.GaussianBlur(7 * S))

        base = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        bd = ImageDraw.Draw(base)
        bd.arc(box, 0, 360, fill=(24, 33, 44, 255), width=width)
        if g_ang > 0.5:
            bd.arc(box, start, start + g_ang, fill=(124, 255, 107, 255), width=width)
        if m_ang > 0.5:
            bd.arc(box, start + g_ang, start + g_ang + m_ang, fill=(243, 210, 104, 255), width=width)

        combined = Image.alpha_composite(glow, base)
        combined = combined.resize((size, size), Image.LANCZOS)
        self._ring_photo = ImageTk.PhotoImage(combined)

        c = self._ring_canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._ring_photo)
        c.create_text(size / 2, size / 2 - 6, text=str(shown_total),
                      fill=TEXT, font=(HEAD, 38, "bold"))
        c.create_text(size / 2, size / 2 + 26, text="TOTAL ITEMS",
                      fill=SUBTLE, font=(MONO, 8, "bold"))

    # -------------------------------------------------------------- topbar
    def _build_topbar(self):
        self.hero_h = 196
        self.hero = tk.Canvas(self.main, height=self.hero_h, bg=BG, highlightthickness=0, bd=0)
        self.hero.pack(fill="x")
        self.hero.bind("<Configure>", self._draw_hero)

        self._hero_title = self.hero.create_text(
            38, 62, text="GAMES", fill=TEXT, font=(HEAD, 34, "bold"), anchor="w", tags="title",
        )
        self._hero_sub = self.hero.create_text(
            40, 100, text="Your local offline collection. Select a game to launch.",
            fill="#aebbc7", font=F(11), anchor="w", tags="sub",
        )
        self.hero.create_line(40, 80, 128, 80, fill=ACCENT, width=3, tags="titleline")

        self.ctrl = ctk.CTkFrame(self.hero, fg_color="transparent", bg_color=BG)
        self.search_entry = ctk.CTkEntry(
            self.ctrl, textvariable=self.search_var, placeholder_text="Search games & mods...",
            width=300, height=42, corner_radius=12, fg_color="#111822", border_color=LINE2,
            border_width=1, text_color=TEXT, placeholder_text_color=SUBTLE,
            font=F(12),
        )
        self.search_entry.pack(side="left", padx=(0, 10))
        self.scan_btn = ctk.CTkButton(
            self.ctrl, text="\u27f3  SCAN", width=112, height=42, corner_radius=12,
            fg_color=CARD2, hover_color=CARD3, border_width=1, border_color=LINE2,
            text_color=TEXT, font=F(11, "bold"), command=self.scan_now,
        )
        self.scan_btn.pack(side="left", padx=(0, 10))
        self.add_btn = ctk.CTkButton(
            self.ctrl, text="+  ADD  \u25be", width=124, height=42, corner_radius=12,
            fg_color=ACCENT, hover_color=ACCENT_HI, text_color=ACCENT_INK,
            font=F(11, "bold"), command=self._show_add_menu,
        )
        self.add_btn.pack(side="left")
        self._ctrl_win = self.hero.create_window(0, 0, window=self.ctrl, anchor="ne")

        self.after(80, self._pulse_hero)

    def _draw_hero(self, event=None):
        w = event.width if event else max(self.hero.winfo_width(), 900)
        h = self.hero_h
        try:
            img = self._wallpaper_img(w, h, blur=1.5, bright=0.36, contrast=1.2, sat=1.12)
            base = img.convert("RGBA")

            glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.ellipse([-180, -150, 500, 300], fill=(80, 210, 100, 90))
            gd.ellipse([w - 420, -160, w + 180, 360], fill=(30, 120, 210, 70))
            glow = glow.filter(ImageFilter.GaussianBlur(80))
            base = Image.alpha_composite(base, glow)

            shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            sd = ImageDraw.Draw(shade)
            for x in range(min(w, 720)):
                a = int(180 * (1 - x / 720) ** 1.2)
                if a > 0:
                    sd.line([(x, 0), (x, h)], fill=(7, 10, 14, a))
            base = Image.alpha_composite(base, shade)

            fade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            fd = ImageDraw.Draw(fade)
            for y in range(h):
                a = int(255 * max(0, (y - (h - 120)) / 120) ** 1.5)
                if a > 0:
                    fd.line([(0, y), (w, y)], fill=(7, 10, 14, min(a, 255)))
            base = Image.alpha_composite(base, fade)

            self._hero_photo = ImageTk.PhotoImage(base.convert("RGB"))
            self.hero.delete("bg")
            self.hero.create_image(0, 0, image=self._hero_photo, anchor="nw", tags="bg")
            self.hero.tag_lower("bg")
            self.hero.delete("accent")
            self.hero.create_rectangle(0, h - 3, w, h, fill="#2f7a3a", outline="", tags="accent")
            self.hero.create_rectangle(0, h - 3, 240, h, fill=ACCENT, outline="", tags="accent")
            self.hero.tag_raise("title")
            self.hero.tag_raise("sub")
            self.hero.tag_raise("titleline")
        except Exception:
            pass

        if event:
            w = event.width
            # keep controls on the right, but drop them lower so they never overlap title/subtitle
            self.hero.coords(self._ctrl_win, w - 30, 132)

    def _pulse_hero(self):
        self._pulse += 0.05 * self._pulse_dir
        if self._pulse >= 1.0:
            self._pulse = 1.0
            self._pulse_dir = -1
        elif self._pulse <= 0.3:
            self._pulse = 0.3
            self._pulse_dir = 1
        try:
            col = _lerp(_hex_to_rgb("#2f7a3a"), _hex_to_rgb(ACCENT), self._pulse)
            self.hero.itemconfigure("accent", fill="#%02x%02x%02x" % col, )
        except Exception:
            pass
        self.after(70, self._pulse_hero)

    # -------------------------------------------------------------- content
    def _build_content(self):
        bar = ctk.CTkFrame(self.main, fg_color="transparent")
        bar.pack(fill="x", padx=30, pady=(14, 8))
        self.meta_lbl = ctk.CTkLabel(bar, text="", text_color=MUTED, font=(MONO, 11))
        self.meta_lbl.pack(side="left")
        self.filter_frame = ctk.CTkFrame(bar, fg_color="transparent")
        self.filter_frame.pack(side="right")

        self.scroll = ctk.CTkScrollableFrame(
            self.main, fg_color="transparent", corner_radius=0,
            scrollbar_fg_color="transparent", scrollbar_button_color=CARD3,
            scrollbar_button_hover_color=LINE2,
        )
        self.scroll.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        # keep CTk's own scrollregion handler; add ours for responsive column reflow
        self.scroll.bind("<Configure>", self._on_scroll_configure, add="+")

        self.toast_lbl = ctk.CTkLabel(
            self.main, text="", fg_color=ACCENT_SOFT, text_color="#c9f7c4",
            corner_radius=10, font=F(11, "bold"), padx=18, pady=9,
        )

    def _bind_scroll_wheel(self):
        # make wheel scrolling reliable on Windows when cursor is over content/cards
        def on_wheel(event):
            try:
                canvas = self.scroll._parent_canvas
                if canvas.winfo_height() >= canvas.bbox("all")[3]:
                    return
                delta = int(-1 * (event.delta / 120))
                if delta == 0:
                    delta = -1 if event.delta > 0 else 1
                canvas.yview_scroll(delta, "units")
            except Exception:
                pass

        def bind_all(_e=None):
            self.bind_all("<MouseWheel>", on_wheel, add="+")

        def unbind_all(_e=None):
            try:
                self.unbind_all("<MouseWheel>")
            except Exception:
                pass

        for w in (self.scroll, self.scroll._parent_canvas):
            w.bind("<Enter>", bind_all, add="+")
            w.bind("<Leave>", unbind_all, add="+")

    def _on_scroll_configure(self, _e=None):
        if not hasattr(self, "scroll"):
            return
        try:
            self.scroll._parent_canvas.configure(scrollregion=self.scroll._parent_canvas.bbox("all"))
        except Exception:
            pass
        cols = self._calc_cols()
        if cols == self._last_cols:
            return
        try:
            sw = self.scroll.winfo_width()
        except Exception:
            sw = 0
        if sw < 120 and self._last_cols is not None:
            return
        self._last_cols = cols
        if hasattr(self, "_grid_job") and self._grid_job:
            try:
                self.after_cancel(self._grid_job)
            except Exception:
                pass
        self._grid_job = self.after(120, self._render_content_safe)

    def _calc_cols(self):
        w = self.scroll.winfo_width()
        if w < 120:
            w = max(700, self.winfo_width() - 360)
        return max(1, (w - 12) // (COVER_W + CARD_GAP + 20))

    def toast(self, msg, error=False):
        self.toast_lbl.configure(
            text=msg,
            fg_color=DANGER_SOFT if error else ACCENT_SOFT,
            text_color="#ffc2c2" if error else "#c9f7c4",
        )
        self.toast_lbl.place(relx=0.5, rely=0.965, anchor="s")
        self.toast_lbl.lift()
        self.after(2300, self.toast_lbl.place_forget)

    # -------------------------------------------------------------- nav state
    def _refresh_nav_styles(self):
        for key, d in self.nav.items():
            active = key == self.view
            d["indicator"].configure(fg_color=ACCENT if active else "transparent")
            d["btn"].configure(
                fg_color=ACCENT_SOFT if active else "transparent",
                text_color=TEXT if active else MUTED,
                hover_color=CARD2,
            )
            d["count"].configure(
                fg_color="#1a3320" if active else CARD2,
                text_color=ACCENT if active else MUTED,
            )
        counts = {
            "games": len(self.db.get("games", [])),
            "trainers": len(self.db.get("trainers", [])),
            "all": len(self.db.get("games", [])) + len(self.db.get("trainers", [])),
        }
        for k, v in counts.items():
            self.nav[k]["count"].configure(text=str(v))

    def switch_view(self, key):
        if key not in {"games", "trainers", "all"}:
            return
        self.view = key
        self.filter_target = "all"
        self._refresh_nav_styles()
        titles = {
            "games": ("GAMES", "Your local offline collection. Select a game to launch."),
            "trainers": ("MODS & CHEATS", "Trainers, mods, cheat tools and game fixes. Launch or open their folder."),
            "all": ("ALL ITEMS", "Everything in your library, in one place."),
        }
        self.hero.itemconfigure(self._hero_title, text=titles[key][0])
        self.hero.itemconfigure(self._hero_sub, text=titles[key][1])
        self.scroll._parent_canvas.yview_moveto(0)
        self.render_content(animate=True)

    # -------------------------------------------------------------- scanning
    def _auto_scan(self):
        if self._scanning:
            self.after(15000, self._auto_scan)
            return
        self._scanning = True

        def work():
            try:
                d = load_db()
                scan_library(d)
                nd = load_db()
            except Exception:
                nd = self.db
            self.after(0, lambda: self._auto_scan_done(nd))

        threading.Thread(target=work, daemon=True).start()
        self.after(15000, self._auto_scan)

    def _auto_scan_done(self, nd):
        self._scanning = False
        gids = {g.get("id") for g in nd.get("games", [])}
        tids = {t.get("id") for t in nd.get("trainers", [])}
        old_g = {g.get("id") for g in self.db.get("games", [])}
        old_t = {t.get("id") for t in self.db.get("trainers", [])}
        self.db = nd
        if gids != old_g or tids != old_t:
            self._refresh_nav_styles()
            self.render_content(animate=True)
            self.toast("New items auto-detected")

    def scan_now(self):
        if self._scanning:
            self.toast("Scan already running...")
            return
        self._scanning = True
        self.toast("Scanning library...")

        def work():
            try:
                d = load_db()
                scan_library(d)
                nd = load_db()
            except Exception:
                nd = self.db
            self.after(0, lambda: self._after_scan(nd))

        threading.Thread(target=work, daemon=True).start()

    def _after_scan(self, nd):
        self._scanning = False
        old_g = {g.get("id") for g in self.db.get("games", [])}
        old_t = {t.get("id") for t in self.db.get("trainers", [])}
        self.db = nd
        new_g = [g for g in nd.get("games", []) if g.get("id") not in old_g]
        new_t = [t for t in nd.get("trainers", []) if t.get("id") not in old_t]
        self._refresh_nav_styles()
        self.render_content(animate=True)
        self.toast(f"Scan complete  ·  +{len(new_g)} games, +{len(new_t)} mods")

    # -------------------------------------------------------------- actions
    def launch(self, path, close_after=False):
        if not path:
            self.toast("Nothing to launch", error=True)
            return
        ok, msg = launch_path(path)
        if not ok:
            self.toast("Launch failed: " + msg, error=True)
            return
        if close_after:
            # close the launcher after a successful game/mod launch to avoid idle memory use
            self.after(250, self._close_app)

    def set_exe(self, gid):
        f = filedialog.askopenfilename(
            title="Select Launch EXE", parent=self,
            filetypes=[("Executables", "*.exe"), ("All files", "*.*")],
        )
        if not f:
            return
        d = load_db()
        for g in d["games"]:
            if g.get("id") == gid:
                g["exe"] = str(Path(f).resolve())
        save_db(d)
        self.db = d
        self.render_content()
        self.toast("Launch EXE updated")

    def set_cover(self, gid):
        f = filedialog.askopenfilename(
            title="Select Cover Image", parent=self,
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")],
        )
        if not f:
            return
        d = load_db()
        for g in d["games"]:
            if g.get("id") == gid:
                g["cover"] = str(Path(f).resolve())
        save_db(d)
        self.db = d
        self._img_cache.clear()
        self.render_content()
        self.toast("Cover updated")

    def rename_item(self, kind, iid, old):
        name = simpledialog.askstring("Rename", "New name:", initialvalue=old, parent=self)
        if not name or name == old:
            return
        d = load_db()
        items = d["games"] if kind == "game" else d["trainers"]
        for it in items:
            if it.get("id") == iid:
                it["name"] = name
        save_db(d)
        self.db = d
        self.render_content()

    def remove_item(self, kind, iid):
        if not messagebox.askyesno(
            "Remove", "Remove from library? Files on disk will not be deleted.", parent=self
        ):
            return
        d = load_db()
        if kind == "game":
            d["games"] = [g for g in d["games"] if g.get("id") != iid]
        else:
            d["trainers"] = [t for t in d["trainers"] if t.get("id") != iid]
        save_db(d)
        self.db = d
        self._refresh_nav_styles()
        self.render_content(animate=True)
        self.toast("Removed from library")

    def add_game(self):
        folder = filedialog.askdirectory(title="Select Game Folder", parent=self)
        if not folder:
            return
        p = Path(folder)
        pstr = str(p.resolve())
        d = load_db()
        if any(g.get("path", "").lower() == pstr.lower() for g in d["games"]):
            self.toast("Already in library", error=True)
            return
        exe = pick_main_exe(p)
        cov = find_cover(p)
        d["games"].append({
            "id": uid(pstr), "name": pretty_name(p.name), "path": pstr,
            "exe": str(exe.resolve()) if exe else "",
            "cover": str(cov.resolve()) if cov else "",
            "category": "Game", "source": "manual",
            "addedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        save_db(d)
        self.db = d
        self._img_cache.clear()
        self._refresh_nav_styles()
        self.render_content(animate=True)
        self.toast("Game added")

    def add_trainer(self):
        f = filedialog.askopenfilename(
            title="Select Trainer File", parent=self,
            filetypes=[("Executables/Archives", "*.exe *.zip *.rar *.7z"), ("All files", "*.*")],
        )
        if not f:
            return
        p = Path(f)
        pstr = str(p.resolve())
        d = load_db()
        if any(t.get("path", "").lower() == pstr.lower() for t in d["trainers"]):
            self.toast("Already in library", error=True)
            return
        d["trainers"].append({
            "id": uid(pstr), "name": prettify_trainer_name(p.name), "path": pstr,
            "exe": pstr if p.suffix.lower() == ".exe" else "",
            "archive": pstr if p.suffix.lower() != ".exe" else "",
            "target": guess_target(p.stem), "category": "Trainer/Cheat", "source": "manual",
            "size": p.stat().st_size if p.exists() else 0,
            "addedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        save_db(d)
        self.db = d
        self._refresh_nav_styles()
        self.render_content(animate=True)
        self.toast("Trainer added")

    def add_mod_folder(self):
        folder = filedialog.askdirectory(title="Select Mod / Tool Folder", parent=self)
        if not folder:
            return
        p = Path(folder)
        pstr = str(p.resolve())
        d = load_db()
        if any(t.get("path", "").lower() == pstr.lower() for t in d["trainers"]):
            self.toast("Already in library", error=True)
            return
        exe = pick_main_exe(p)
        d["trainers"].append({
            "id": uid(pstr), "name": pretty_name(p.name), "path": pstr,
            "exe": str(exe.resolve()) if exe else "", "archive": "",
            "target": guess_target(p.name), "category": "Mod / Tool", "source": "manual",
            "size": 0, "addedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        save_db(d)
        self.db = d
        self._refresh_nav_styles()
        self.render_content(animate=True)
        self.toast("Mod / tool added")

    def _show_add_menu(self):
        m = tk.Menu(
            self, tearoff=0, bg=CARD2, fg=TEXT, activebackground=ACCENT_SOFT,
            activeforeground=TEXT, bd=0, relief="flat", font=(BODY, 9),
        )
        m.add_command(label="   Add Game", command=self.add_game)
        m.add_separator()
        m.add_command(label="   Add Mod/Cheat", command=self.add_trainer)
        m.add_command(label="   Add Tool Folder", command=self.add_mod_folder)
        try:
            x = self.add_btn.winfo_rootx()
            y = self.add_btn.winfo_rooty() + self.add_btn.winfo_height() + 4
            m.tk_popup(x, y, tearoff=False)
        finally:
            m.grab_release()

    # -------------------------------------------------------------- filtering
    def _filtered(self):
        q = (self.search_var.get() or "").strip().lower()
        games = [
            g for g in self.db.get("games", [])
            if not q or q in (g.get("name", "") + " " + g.get("path", "")).lower()
        ]
        trainers = [
            t for t in self.db.get("trainers", [])
            if not q or q in (t.get("name", "") + " " + t.get("target", "") + " " + t.get("path", "")).lower()
        ]
        if self.view == "games":
            return games, []
        if self.view == "trainers":
            return [], [
                t for t in trainers
                if self.filter_target == "all" or t.get("target") == self.filter_target
            ]
        return games, trainers

    def render_content(self, animate=False):
        if not hasattr(self, "scroll"):
            return
        for w in list(self.scroll.winfo_children()):
            w.destroy()

        games, trainers = self._filtered()
        self.meta_lbl.configure(
            text=f"{len(games)} GAMES   \u00b7   {len(trainers)} MODS   \u00b7   {len(games) + len(trainers)} SHOWN"
        )
        self._render_filters(trainers)

        if self.view in ("games", "all"):
            self._render_games(games)
        if self.view in ("trainers", "all"):
            self._render_trainers(trainers)
        if not games and not trainers:
            self._render_empty()

        self._update_stats(animate)
        try:
            self.scroll.update_idletasks()
            self.scroll._parent_canvas.configure(scrollregion=self.scroll._parent_canvas.bbox("all"))
        except Exception:
            pass

    # -------------------------------------------------------------- filters UI
    def _render_filters(self, trainers):
        for w in list(self.filter_frame.winfo_children()):
            w.destroy()
        if self.view != "trainers":
            return
        ctk.CTkLabel(self.filter_frame, text="TARGET", text_color=SUBTLE, font=(MONO, 9, "bold")).pack(
            side="left", padx=(0, 8)
        )
        targets = ["all"] + sorted({t.get("target", "General / Unknown") for t in self.db.get("trainers", [])})
        for t in targets:
            active = self.filter_target == t
            b = ctk.CTkButton(
                self.filter_frame, text="ALL" if t == "all" else t.upper(),
                height=28, corner_radius=9, width=0,
                fg_color=ACCENT_SOFT if active else CARD,
                hover_color=CARD2,
                text_color=ACCENT if active else MUTED,
                border_width=1, border_color=ACCENT_LINE if active else LINE,
                font=(MONO, 9, "bold"),
                command=lambda x=t: self._set_filter(x),
            )
            b.pack(side="left", padx=3)

    def _set_filter(self, target):
        self.filter_target = target
        self.render_content()

    # -------------------------------------------------------------- empty state
    def _render_empty(self):
        box = ctk.CTkFrame(self.scroll, fg_color=CARD, corner_radius=20, border_width=1, border_color=LINE)
        box.pack(fill="x", padx=8, pady=40)
        ctk.CTkLabel(box, text="\u25c8", text_color=ACCENT, font=(HEAD, 44, "bold")).pack(pady=(40, 4))
        ctk.CTkLabel(box, text="NO ITEMS FOUND", text_color=TEXT, font=(HEAD, 22, "bold")).pack()
        ctk.CTkLabel(
            box, text="Scan the library folder or add a game / mod manually.",
            text_color=MUTED, font=F(12),
        ).pack(pady=(6, 0))
        ctk.CTkButton(
            box, text="SCAN FOLDER", command=self.scan_now, height=40, width=160,
            corner_radius=12, fg_color=ACCENT, hover_color=ACCENT_HI,
            text_color=ACCENT_INK, font=F(11, "bold"),
        ).pack(pady=26)

    # -------------------------------------------------------------- covers
    def _placeholder_cover(self, w, h, name):
        img = _gradient(w, h, (18, 30, 24), (10, 15, 22), horizontal=False).convert("RGBA")
        d = ImageDraw.Draw(img)
        for i in range(0, w + h, 26):
            d.line([(i, 0), (i - h, h)], fill=(255, 255, 255, 8), width=1)
        d.ellipse([w * 0.5 - 52, h * 0.5 - 52, w * 0.5 + 52, h * 0.5 + 52],
                  outline=(124, 255, 107, 90), width=2)
        initials = "".join(p[0] for p in (name or "?").split()[:2]).upper() or "?"
        try:
            font = ImageFont.truetype("arialbd.ttf", 64)
        except Exception:
            font = ImageFont.load_default()
        try:
            bbox = d.textbbox((0, 0), initials, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            d.text(((w - tw) / 2 - bbox[0], (h - th) / 2 - bbox[1] - 6),
                   initials, fill=(124, 255, 107, 235), font=font)
        except Exception:
            pass
        d.text((w * 0.5, h * 0.5 + 44), "NO COVER", fill=(150, 165, 160, 180),
               font=ImageFont.load_default(), anchor="mm")
        return img

    def _load_cover(self, path, w, h, name=""):
        # use a size-inclusive key; cache per (path, width, height) to avoid re-resizing
        key = (path or "", w, h, name)
        if key in self._img_cache:
            return self._img_cache[key]
        img = None
        if path and Path(path).exists():
            try:
                img = Image.open(path).convert("RGB")
                iw, ih = img.size
                scale = max(w / iw, h / ih)
                nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
                img = img.resize((nw, nh), Image.LANCZOS)
                left = (nw - w) // 2
                top = (nh - h) // 2
                img = img.crop((left, top, left + w, top + h))
                img = ImageEnhance.Brightness(img).enhance(0.92)
                img = img.convert("RGBA")
            except Exception:
                img = None
        if img is None:
            img = self._placeholder_cover(w, h, name)

        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=14, fill=255)
        img.putalpha(mask)

        photo = ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))
        self._img_cache[key] = photo
        return photo

    # -------------------------------------------------------------- game cards
    def _section_head(self, parent, text, color, note=""):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.pack(fill="x", padx=6, pady=(6, 0))
        ctk.CTkLabel(head, text="\u25a0", text_color=color, font=F(11), width=14).pack(side="left")
        ctk.CTkLabel(head, text=text, text_color=TEXT, font=(MONO, 11, "bold")).pack(side="left", padx=(2, 10))
        if note:
            ctk.CTkLabel(head, text=note, text_color=SUBTLE, font=(MONO, 9)).pack(side="left")
        return head

    def _render_games(self, games):
        if not games:
            return
        sec = ctk.CTkFrame(self.scroll, fg_color="transparent")
        sec.pack(fill="x", pady=(4, 18))
        self._section_head(sec, "GAME COLLECTION", ACCENT, f"{len(games)} titles")

        grid = ctk.CTkFrame(sec, fg_color="transparent")
        grid.pack(fill="x", pady=(12, 0))
        cols = self._calc_cols()
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1)
        for idx, g in enumerate(games):
            self._game_card(grid, g, idx // cols, idx % cols)

    def _game_card(self, parent, g, row, col):
        card = ctk.CTkFrame(
            parent, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE,
        )
        card.grid(row=row, column=col, padx=CARD_GAP // 2, pady=(0, CARD_GAP + 4), sticky="n")

        cover_wrap = ctk.CTkFrame(card, fg_color="transparent")
        cover_wrap.pack(padx=10, pady=(10, 0))

        name = g.get("name", "Game")
        img = self._load_cover(g.get("cover", ""), COVER_W, COVER_H, name)
        cover = ctk.CTkLabel(cover_wrap, image=img, text="", fg_color="transparent", cursor="hand2")
        cover.image = img
        cover.pack()

        badge_bg = "#0e1712"
        badge_fg = "#9fe598"
        badge_text = "\u25cf  OFFLINE"
        if g.get("missing"):
            badge_bg = "#1e1214"
            badge_fg = "#ffaaaa"
            badge_text = "\u25cf  MISSING"
        badge = ctk.CTkLabel(
            cover_wrap, text=badge_text, fg_color=badge_bg, text_color=badge_fg,
            corner_radius=8, font=(MONO, 8, "bold"), height=22, width=78,
        )
        badge.place(x=8, y=8)

        def on_enter(_e):
            card.configure(border_color=ACCENT)

        def on_leave(_e):
            card.configure(border_color=LINE)

        def launch_card(_e):
            if g.get("exe"):
                self.launch(g["exe"], close_after=True)
            else:
                self.set_exe(g.get("id"))

        for w in (card, cover, cover_wrap):
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)
        cover.bind("<Button-1>", launch_card)
        cover.bind("<Button-3>", lambda e: self._open_game_menu(e, g, card))

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=14, pady=(12, 14))

        ctk.CTkLabel(
            body, text=name[:34], text_color=TEXT, font=F(13, "bold"),
            anchor="w", justify="left", wraplength=COVER_W - 8,
        ).pack(anchor="w")
        ctk.CTkLabel(
            body, text=self._short_path(g.get("exe") or g.get("path", "")),
            text_color=SUBTLE, font=(MONO, 8), anchor="w", wraplength=COVER_W - 8,
        ).pack(anchor="w", pady=(2, 10))

        actions = ctk.CTkFrame(body, fg_color="transparent")
        actions.pack(fill="x")
        has_exe = bool(g.get("exe"))
        play = ctk.CTkButton(
            actions, text="\u25b6  PLAY" if has_exe else "SET EXE",
            height=36, corner_radius=10,
            fg_color=ACCENT if has_exe else CARD2,
            hover_color=ACCENT_HI if has_exe else CARD3,
            text_color=ACCENT_INK if has_exe else TEXT,
            border_width=0 if has_exe else 1, border_color=LINE2,
            font=F(11, "bold"),
            command=(lambda: self.launch(g["exe"], close_after=True)) if has_exe else (lambda: self.set_exe(g.get("id"))),
        )
        play.pack(side="left", fill="x", expand=True)

        menu_btn = ctk.CTkButton(
            actions, text="\u22ef", width=38, height=36, corner_radius=10,
            fg_color=CARD2, hover_color=CARD3, text_color=TEXT,
            font=(BODY, 16, "bold"),
        )
        menu_btn.pack(side="left", padx=(8, 0))
        menu_btn.configure(command=lambda: self._open_game_menu(
            type("E", (), {"x_root": menu_btn.winfo_rootx(), "y_root": menu_btn.winfo_rooty() + 40})(),
            g, card,
        ))

    def _short_path(self, p):
        if not p:
            return ""
        name = str(p).split("\\")[-1]
        return name if len(name) <= 34 else name[:31] + "..."

    def _open_game_menu(self, event, g, card):
        m = tk.Menu(
            self, tearoff=0, bg=CARD2, fg=TEXT, activebackground=ACCENT_SOFT,
            activeforeground=TEXT, bd=0, relief="flat", font=(BODY, 9),
        )
        m.add_command(label="▶ Play", command=lambda: self.launch(g.get("exe", ""), close_after=True))
        base = Path(g.get("path", ""))
        folder = base.parent if base.is_file() else base
        m.add_command(label="📁 Open Folder", command=lambda: self.launch(str(folder)))
        m.add_separator()
        m.add_command(label="🔧 Set EXE", command=lambda: self.set_exe(g.get("id")))
        m.add_command(label="🖼️ Set Cover", command=lambda: self.set_cover(g.get("id")))
        m.add_separator()
        m.add_command(label="✏️ Rename", command=lambda: self.rename_item("game", g.get("id"), g.get("name", "")))
        m.add_command(label="❌ Remove", foreground=DANGER,
                      command=lambda: self.remove_item("game", g.get("id")))
        try:
            m.tk_popup(event.x_root, event.y_root, tearoff=False)
        finally:
            m.grab_release()

    # -------------------------------------------------------------- trainers
    def _render_trainers(self, trainers):
        if not trainers:
            return
        sec = ctk.CTkFrame(self.scroll, fg_color="transparent")
        sec.pack(fill="x", pady=(4, 18))
        self._section_head(sec, "MODS / CHEATS / TRAINERS", GOLD, f"{len(trainers)} items")

        panel = ctk.CTkFrame(sec, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
        panel.pack(fill="x", pady=(12, 0))

        head = ctk.CTkFrame(panel, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 6))
        head.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(head, text="", width=46).grid(row=0, column=0)
        ctk.CTkLabel(head, text="NAME", text_color=SUBTLE, font=(MONO, 9, "bold"), anchor="w").grid(
            row=0, column=1, sticky="w")
        ctk.CTkLabel(head, text="TARGET", text_color=SUBTLE, font=(MONO, 9, "bold"), width=200, anchor="w").grid(
            row=0, column=2, sticky="w")
        ctk.CTkLabel(head, text="ACTIONS", text_color=SUBTLE, font=(MONO, 9, "bold"), width=290, anchor="e").grid(
            row=0, column=3, sticky="e")

        for idx, t in enumerate(trainers):
            self._trainer_row(panel, t, idx)

        note = ctk.CTkFrame(sec, fg_color=CARD, corner_radius=12, border_width=1, border_color=LINE)
        note.pack(fill="x", pady=(12, 0))
        ctk.CTkLabel(
            note, text="TIP   use  + ADD  \u2192  Mod/Cheat file or Mod/Tool folder, or drop files in trainers/ then SCAN.",
            text_color=SUBTLE, font=(MONO, 9), anchor="w",
        ).pack(fill="x", padx=16, pady=12)

    def _trainer_row(self, parent, t, idx):
        row_bg = CARD if idx % 2 == 0 else CARD2
        row = ctk.CTkFrame(parent, fg_color=row_bg, corner_radius=0)
        row.pack(fill="x", padx=8)
        row.grid_columnconfigure(1, weight=1)

        cat = t.get("category", "")
        is_mod = cat == "Mod / Tool"
        icon = "\u2699" if is_mod else "\u26a1"
        col = ACCENT2 if is_mod else GOLD

        icon_box = ctk.CTkLabel(
            row, text=icon, fg_color=CARD3, text_color=col, corner_radius=10,
            width=38, height=38, font=("Segoe UI Emoji", 16),
        )
        icon_box.grid(row=0, column=0, padx=(10, 12), pady=10)

        name_f = ctk.CTkFrame(row, fg_color="transparent")
        name_f.grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(
            name_f, text=t.get("name", "")[:58], text_color=TEXT, font=F(12, "bold"), anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            name_f, text=self._short_path(t.get("path", "")), text_color=SUBTLE,
            font=(MONO, 8), anchor="w",
        ).pack(anchor="w")

        target = ctk.CTkLabel(
            row, text=t.get("target", "General / Unknown")[:26], text_color=GOLD,
            font=(MONO, 9, "bold"), width=190, anchor="w",
        )
        target.grid(row=0, column=2, sticky="w")

        act = ctk.CTkFrame(row, fg_color="transparent")
        act.grid(row=0, column=3, sticky="e", padx=(8, 10))
        ppath = t.get("path", "")
        isexe = bool(t.get("exe", "").lower().endswith(".exe"))
        isdir = bool(ppath) and Path(ppath).is_dir()
        ctk.CTkButton(
            act, text="LAUNCH" if isexe else "OPEN", height=32, width=86, corner_radius=9,
            fg_color=ACCENT if isexe else CARD3,
            hover_color=ACCENT_HI if isexe else LINE2,
            text_color=ACCENT_INK if isexe else TEXT, font=F(10, "bold"),
            command=lambda p=(t.get("exe") or t.get("path")), c=isexe: self.launch(p, close_after=c),
        ).pack(side="left", padx=(0, 6))
        if not isdir:
            ctk.CTkButton(
                act, text="FOLDER", height=32, width=82, corner_radius=9,
                fg_color=CARD3, hover_color=LINE2, text_color=TEXT, font=F(10, "bold"),
                command=lambda p=str(Path(ppath).parent if Path(ppath).is_file() else Path(ppath)): self.launch(p),
            ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            act, text="REMOVE", height=32, width=80, corner_radius=9,
            fg_color=DANGER_SOFT, hover_color="#3a1a1a", text_color="#ff9d9d",
            font=F(10, "bold"), command=lambda i=t.get("id"): self.remove_item("trainer", i),
        ).pack(side="left")

    # -------------------------------------------------------------- startup
    def _fade_in(self):
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            return

        def step(a=0.0):
            a += 0.08
            if a >= 1.0:
                self.attributes("-alpha", 1.0)
                return
            self.attributes("-alpha", a)
            self.after(16, lambda: step(a))

        step(0.0)

    def run(self):
        self.mainloop()


def main():
    try:
        app = App()
        app.run()
    except Exception:
        import traceback, datetime
        log = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent / "gamelib_crash.log"
        try:
            log.write_text(
                f"[{datetime.datetime.now()}]\n" + traceback.format_exc(),
                encoding="utf-8",
            )
        except Exception:
            pass
        try:
            messagebox.showerror("Game Library Error", traceback.format_exc())
        except Exception:
            traceback.print_exc()


if __name__ == "__main__":
    main()
