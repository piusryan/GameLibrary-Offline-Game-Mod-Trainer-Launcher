import os, sys, json, hashlib, subprocess, threading, time
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

# reuse backend logic from launcher.py
from launcher import load_db, save_db, scan_library, launch_path, ROOT, DB_PATH, pick_main_exe, find_cover, uid, pretty_name, prettify_trainer_name, guess_target

from PIL import Image, ImageTk, ImageFilter, ImageEnhance, ImageDraw, ImageFont

APP_DIR = Path(__file__).resolve().parent
DOWNLOADS = Path(r"C:\Users\Administrator\Downloads")
WALLPAPER_CANDIDATES = [
    DOWNLOADS / "1403435.png",
    DOWNLOADS / "1b.jpg",
    DOWNLOADS / "1.jpg",
    DOWNLOADS / "3.png",
]

BG = "#0a0c10"
BG2 = "#12161c"
PANEL = "#141922"
PANEL2 = "#1a2130"
LINE = "#273140"
TEXT = "#e8edf2"
MUTED = "#8f9aa7"
ACCENT = "#7CFF6B"
ACCENT2 = "#47d7a6"
DANGER = "#ff6b6b"
GOLD = "#f0d06a"

def clamp(v,a,b): return max(a,min(b,v))

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Game Library")
        self.geometry("1360x820")
        self.minsize(1100, 680)
        self.configure(bg=BG)
        self.icon_path = None
        self.db = load_db()
        scan_library(self.db)
        self.db = load_db()
        self.view = "games"
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.render_content())
        self.filter_target = "all"
        self._img_cache = {}
        self._card_images = []  # keep refs
        self._bg_photo = None
        self._anim_jobs = []
        self._hover_card = None
        self._scanning = False

        try:
            here = Path(__file__).resolve().parent
            base = Path(getattr(sys, "_MEIPASS", here))
            for ico in (base / "gamelibrary.ico", here / "assets" / "gamelibrary.ico", here / "gamelibrary.ico"):
                if ico.exists():
                    self.iconbitmap(str(ico))
                    break
        except Exception:
            pass

        self._build_ui()
        self.after(60, self._fade_in)
        self.after(15000, self._auto_scan)

    def _auto_scan(self):
        if self._scanning:
            self.after(15000, self._auto_scan); return
        self._scanning = True
        def work():
            try:
                d = load_db(); scan_library(d); nd = load_db()
            except Exception:
                nd = self.db
            self.after(0, lambda: self._auto_scan_done(nd))
        threading.Thread(target=work, daemon=True).start()
        self.after(15000, self._auto_scan)

    def _auto_scan_done(self, nd):
        self._scanning = False
        gids = {g.get("id") for g in nd.get("games",[])}
        tids = {t.get("id") for t in nd.get("trainers",[])}
        old_g = {g.get("id") for g in self.db.get("games",[])}
        old_t = {t.get("id") for t in self.db.get("trainers",[])}
        self.db = nd
        if gids != old_g or tids != old_t:
            self._refresh_nav_styles()
            self.render_content(animate=True)
            self.toast("New items auto-detected")

    def _fade_in(self):
        # simple fade-in via alpha
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            return
        def step(a=0.0):
            a += 0.08
            if a >= 1.0:
                self.attributes("-alpha", 1.0); return
            self.attributes("-alpha", a)
            self.after(16, lambda: step(a))
        step(0.0)
    def _build_ui(self):
        self.root = tk.Frame(self, bg=BG)
        self.root.pack(fill="both", expand=True)

        # main layout
        self.shell = tk.Frame(self.root, bg=BG, highlightthickness=0)
        self.shell.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(self.shell, bg="#0d1016", width=260)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self._build_sidebar()

        self.main = tk.Frame(self.shell, bg="")
        self.main.pack(side="left", fill="both", expand=True)
        # make main transparent-ish by using canvas-like layering; tk doesn't do real alpha, so use dark bg
        self.main.configure(bg="#0b0e13")

        self._build_topbar()
        self._build_content()
        self.render_content()

    def _pick_wallpaper(self):
        for p in WALLPAPER_CANDIDATES:
            if p.exists():
                return p
        # fallback: any jpg/png in downloads
        for p in sorted(DOWNLOADS.glob("*.*"), key=lambda x: x.stat().st_size if x.exists() else 0, reverse=True):
            if p.suffix.lower() in {".jpg",".png",".jpeg",".webp"}:
                return p
        return None

    # ---------- sidebar ----------
    def _build_sidebar(self):
        sb = self.sidebar
        # brand (wallpaper strip)
        brand = tk.Canvas(sb, height=120, bg="#0d1016", highlightthickness=0, bd=0)
        brand.pack(fill="x", padx=14, pady=(18,10))
        self._brand_canvas = brand
        self._brand_photo = None
        self._render_brand()

        # nav
        nav = tk.Frame(sb, bg="#0d1016")
        nav.pack(fill="x", padx=12, pady=10)
        self.nav_btns = {}
        self._nav_items = [("games","GAMES","\u25a3"),("trainers","MODS & CHEATS","\u2699"),("all","ALL ITEMS","\u2261")]
        for key,label,icon in self._nav_items:
            row = tk.Frame(nav, bg="#0d1016", cursor="hand2")
            row.pack(fill="x", pady=4)
            indicator = tk.Frame(row, bg="#0d1016", width=3, height=38)
            indicator.pack(side="left", fill="y")
            btn = tk.Frame(row, bg="#0d1016", height=38)
            btn.pack(side="left", fill="x", expand=True)
            btn.pack_propagate(False)
            lbl = tk.Label(btn, text=f"  {icon}   {label}", bg="#0d1016", fg=MUTED, font=("Segoe UI", 10, "bold"), anchor="w")
            lbl.pack(side="left", fill="both", expand=True, padx=8)
            count = tk.Label(btn, text="0", bg="#141a22", fg=MUTED, font=("Consolas", 9), padx=8, pady=2)
            count.pack(side="right", padx=10)
            for w in (row,btn,lbl,count):
                w.bind("<Button-1>", lambda e,k=key: self.switch_view(k))
                w.bind("<Enter>", lambda e,k=key: self._nav_hover(k, True))
                w.bind("<Leave>", lambda e,k=key: self._nav_hover(k, False))
            self.nav_btns[key] = {"row":row,"indicator":indicator,"btn":btn,"lbl":lbl,"count":count}

        # spacer
        tk.Frame(sb, bg="#0d1016").pack(fill="both", expand=True)

        # stats box
        box = tk.Frame(sb, bg="#121720", highlightbackground="#263140", highlightthickness=1)
        box.pack(fill="x", padx=16, pady=(0,10))
        tk.Label(box, text="LIBRARY STATUS", bg="#121720", fg="#7f9a86", font=("Consolas", 9, "bold")).pack(anchor="w", padx=12, pady=(12,8))
        self.stat_games = self._stat_row(box, "Games", "0")
        self.stat_trainers = self._stat_row(box, "Trainers", "0")
        self.stat_total = self._stat_row(box, "Total", "0")
        tk.Frame(box, bg="#1f2935", height=1).pack(fill="x", padx=12, pady=10)
        self.stat_scan = tk.Label(box, text="Auto-scan: ON", bg="#121720", fg="#6f8a74", font=("Consolas", 9), anchor="w")
        self.stat_scan.pack(fill="x", padx=12, pady=(0,12))

        tk.Label(sb, text="Local only. No internet.\nFiles are never deleted.", bg="#0d1016", fg="#5f6d7a", font=("Segoe UI", 9), justify="left").pack(anchor="w", padx=18, pady=(0,20))
        self._refresh_nav_styles()

    def _stat_row(self, parent, label, value):
        r = tk.Frame(parent, bg="#121720")
        r.pack(fill="x", padx=12, pady=2)
        tk.Label(r, text=label, bg="#121720", fg="#aab5c0", font=("Segoe UI", 10)).pack(side="left")
        v = tk.Label(r, text=value, bg="#121720", fg=ACCENT, font=("Segoe UI", 10, "bold"))
        v.pack(side="right")
        return v

    def _nav_hover(self, key, on):
        if key == self.view: return
        d = self.nav_btns[key]
        bg = "#151b24" if on else "#0d1016"
        d["btn"].configure(bg=bg); d["lbl"].configure(bg=bg)

    def _refresh_nav_styles(self):
        for key, d in self.nav_btns.items():
            active = key == self.view
            bg = "#162019" if active else "#0d1016"
            fg = "#eaf7ea" if active else MUTED
            d["indicator"].configure(bg=ACCENT if active else "#0d1016")
            d["btn"].configure(bg=bg)
            d["lbl"].configure(bg=bg, fg=fg)
            d["count"].configure(bg="#1a2a1d" if active else "#141a22", fg=ACCENT if active else MUTED)
        counts = {"games": len(self.db.get("games",[])), "trainers": len(self.db.get("trainers",[])), "all": len(self.db.get("games",[]))+len(self.db.get("trainers",[]))}
        for k,v in counts.items():
            self.nav_btns[k]["count"].configure(text=str(v))
        self.stat_games.configure(text=str(len(self.db.get("games",[]))))
        self.stat_trainers.configure(text=str(len(self.db.get("trainers",[]))))
        self.stat_total.configure(text=str(counts["all"]))
    def _render_brand(self):
        c = self._brand_canvas
        W, H = 224, 120
        wp = self._pick_wallpaper()
        try:
            if wp and wp.exists():
                img = Image.open(wp).convert("RGB")
                iw, ih = img.size
                scale = max(W/iw, H/ih)
                nw, nh = int(iw*scale), int(ih*scale)
                img = img.resize((nw, nh), Image.LANCZOS)
                l = (nw-W)//2; t = (nh-H)//2
                img = img.crop((l, t, l+W, t+H))
                img = img.filter(ImageFilter.GaussianBlur(1.2))
                img = ImageEnhance.Brightness(img).enhance(0.5)
            else:
                img = Image.new("RGB", (W, H), (16,22,18))
            base = img.convert("RGBA")
            grad = Image.new("RGBA", (W, H), (0,0,0,0))
            gd = ImageDraw.Draw(grad)
            for x in range(W):
                a = int(200 * (1 - x/W))
                gd.line([(x,0),(x,H)], fill=(9,14,11, a))
            base = Image.alpha_composite(base, grad)
            self._brand_photo = ImageTk.PhotoImage(base.convert("RGB"))
            c.delete("all")
            c.create_image(0,0,image=self._brand_photo, anchor="nw")
            c.create_rectangle(0,0,W-1,H-1, outline="#2b3a2e")
            c.create_rectangle(16,34,58,76, fill="#6fe06a", outline="#9dff98")
            c.create_text(37,55, text="GL", fill="#0d1a10", font=("Segoe UI", 15, "bold"))
            c.create_text(72,46, text="GAME LIBRARY", fill=TEXT, font=("Segoe UI", 12, "bold"), anchor="w")
            c.create_text(72,66, text="OFFLINE // LOCAL", fill="#88c78e", font=("Consolas", 8, "bold"), anchor="w")
        except Exception:
            pass

    # ---------- topbar / hero ----------
    def _build_topbar(self):
        self.hero = tk.Canvas(self.main, height=182, bg="#0b0e13", highlightthickness=0, bd=0)
        self.hero.pack(fill="x")
        self.hero.bind("<Configure>", self._draw_hero)
        self._hero_title = self.hero.create_text(34, 66, text="GAMES", fill=TEXT, font=("Segoe UI", 30, "bold"), anchor="w")
        self._hero_sub = self.hero.create_text(36, 106, text="Your local offline collection. Select a game to launch.", fill="#a9b6c2", font=("Segoe UI", 10), anchor="w")

        ctrl = tk.Frame(self.hero, bg="#0e131a")
        sbox = tk.Frame(ctrl, bg="#151b23", highlightbackground="#2a3442", highlightthickness=1)
        sbox.pack(side="left", padx=(0,10))
        tk.Label(sbox, text=" \u2315 ", bg="#151b23", fg="#7f8a96", font=("Segoe UI", 11)).pack(side="left")
        self.search_entry = tk.Entry(sbox, textvariable=self.search_var, bg="#151b23", fg=TEXT, insertbackground=TEXT,
                                     relief="flat", font=("Segoe UI", 10), width=26)
        self.search_entry.pack(side="left", padx=(0,10), pady=10)
        self._add_placeholder(self.search_entry, "Search library...")
        self.scan_btn = self._make_btn(ctrl, "SCAN FOLDER", self.scan_now, primary=False)
        self.scan_btn.pack(side="left", padx=4)
        self.add_btn = self._make_btn(ctrl, "+ ADD \u25be", self._show_add_menu, primary=True)
        self.add_btn.pack(side="left", padx=4)
        self._ctrl = ctrl
        self._ctrl_win = self.hero.create_window(1200, 84, window=ctrl, anchor="e")

        self._hero_glow = 0.2
        self._hero_dir = 1
        self.after(80, self._pulse_hero)

    def _draw_hero(self, event=None):
        w = event.width if event else max(self.hero.winfo_width(), 900)
        h = 182
        wp = self._pick_wallpaper()
        try:
            if wp and wp.exists():
                img = Image.open(wp).convert("RGB")
                iw, ih = img.size
                scale = max(w/iw, h/ih)
                nw, nh = int(iw*scale), int(ih*scale)
                img = img.resize((nw, nh), Image.LANCZOS)
                left = (nw-w)//2; top = (nh-h)//2
                img = img.crop((left, top, left+w, top+h))
                img = img.filter(ImageFilter.GaussianBlur(radius=1.4))
                img = ImageEnhance.Brightness(img).enhance(0.42)
                img = ImageEnhance.Contrast(img).enhance(1.18)
            else:
                img = Image.new("RGB", (w, h), (12,16,22))
            base = img.convert("RGBA")
            # green glow left, blue right
            glow = Image.new("RGBA", (w, h), (0,0,0,0))
            gd = ImageDraw.Draw(glow)
            gd.ellipse([-160,-140,460,260], fill=(70,200,90,80))
            gd.ellipse([w-380,-120,w+160,320], fill=(30,120,200,60))
            glow = glow.filter(ImageFilter.GaussianBlur(70))
            base = Image.alpha_composite(base, glow)
            # darken bottom into app bg
            fade = Image.new("RGBA", (w, h), (0,0,0,0))
            fd = ImageDraw.Draw(fade)
            for y in range(h):
                a = int(255 * max(0, (y-(h-110))/110) ** 1.4)
                if a > 0:
                    fd.line([(0,y),(w,y)], fill=(11,14,19, min(a,255)))
            base = Image.alpha_composite(base, fade)
            self._hero_photo = ImageTk.PhotoImage(base.convert("RGB"))
            self.hero.delete("bg")
            self.hero.create_image(0, 0, image=self._hero_photo, anchor="nw", tags="bg")
            self.hero.tag_lower("bg")
            # accent line
            self.hero.delete("accent")
            self.hero.create_rectangle(0, h-3, w, h, fill="#3fbf5a", outline="", tags="accent")
            self.hero.delete("accenthead")
            self.hero.create_rectangle(0, h-3, 260, h, fill="#9dff98", outline="", tags="accenthead")
        except Exception:
            pass
        self.hero.itemconfigure(self._hero_title, fill=TEXT)
        if event:
            self.hero.coords(self._ctrl_win, w-28, 86)

    def _pulse_hero(self):
        self._hero_glow += 0.05 * self._hero_dir
        if self._hero_glow >= 1.0: self._hero_glow = 1.0; self._hero_dir = -1
        elif self._hero_glow <= 0.25: self._hero_glow = 0.25; self._hero_dir = 1
        try:
            r = int(30 + 70*self._hero_glow)
            g = int(150 + 90*self._hero_glow)
            b = int(70 + 60*self._hero_glow)
            self.hero.itemconfigure("accent", fill=f"#{r:02x}{g:02x}{b:02x}")
        except Exception:
            pass
        self.after(70, self._pulse_hero)

    def _add_placeholder(self, entry, text):
        entry._ph = text
        entry._ph_active = True
        entry.insert(0, text)
        entry.configure(fg="#6f7b87")
        def on_in(e):
            if entry._ph_active:
                entry.delete(0,"end"); entry.configure(fg=TEXT); entry._ph_active=False
        def on_out(e):
            if not entry.get():
                entry.insert(0,text); entry.configure(fg="#6f7b87"); entry._ph_active=True
        entry.bind("<FocusIn>", on_in)
        entry.bind("<FocusOut>", on_out)

    def _make_btn(self, parent, text, cmd, primary=False):
        bg = "#5fcf5a" if primary else "#18202a"
        fg = "#0f1a10" if primary else "#dce5ee"
        abg = "#79e06f" if primary else "#223041"
        btn = tk.Label(parent, text=text, bg=bg, fg=fg, font=("Segoe UI", 9, "bold"), padx=16, pady=10, cursor="hand2")
        def on_enter(e): btn.configure(bg=abg)
        def on_leave(e): btn.configure(bg=bg)
        def on_click(e): cmd()
        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        btn.bind("<Button-1>", on_click)
        btn._colors = (bg, abg)
        return btn
    # ---------- content ----------
    def _build_content(self):
        wrap = tk.Frame(self.main, bg="#0b0e13")
        wrap.pack(fill="both", expand=True)

        # toolbar row
        bar = tk.Frame(wrap, bg="#0b0e13")
        bar.pack(fill="x", padx=28, pady=(14,8))
        self.meta_lbl = tk.Label(bar, text="", bg="#0b0e13", fg=MUTED, font=("Consolas", 9))
        self.meta_lbl.pack(side="left")
        self.filter_frame = tk.Frame(bar, bg="#0b0e13")
        self.filter_frame.pack(side="right")

        # scrollable area
        body = tk.Frame(wrap, bg="#0b0e13")
        body.pack(fill="both", expand=True, padx=28, pady=(0,20))
        self.canvas = tk.Canvas(body, bg="#0b0e13", highlightthickness=0, bd=0)
        self.vsb = tk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg="#0b0e13")
        self.win_id = self.canvas.create_window((0,0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        # mousewheel
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        self.toast_lbl = tk.Label(self.main, text="", bg="#1a2a1f", fg="#bff0b8", font=("Segoe UI", 9), padx=14, pady=8)

    def _on_canvas_configure(self, e):
        self.canvas.itemconfig(self.win_id, width=e.width)
        # re-render grid on width change (debounced)
        if hasattr(self, "_grid_job") and self._grid_job:
            self.after_cancel(self._grid_job)
        self._grid_job = self.after(120, self.render_content)

    def _on_mousewheel(self, e):
        # only scroll when over canvas area
        try:
            self.canvas.yview_scroll(int(-1*(e.delta/120)), "units")
        except Exception:
            pass

    def toast(self, msg, error=False):
        self.toast_lbl.configure(text=msg, bg="#3a1a1a" if error else "#182a1d", fg="#ffbdbd" if error else "#c6f3c0")
        self.toast_lbl.place(relx=0.5, rely=0.96, anchor="s")
        self.after(2200, self.toast_lbl.place_forget)
    # ---------- actions ----------
    def switch_view(self, key):
        if key not in {"games","trainers","all"}: return
        self.view = key
        self._refresh_nav_styles()
        titles = {"games":("GAMES","Your local offline collection. Select a game to launch."),
                  "trainers":("MODS & CHEATS","Mods, trainers, cheat tools and game fixes. Launch or open their folder."),
                  "all":("ALL ITEMS","Everything in your library, in one place.")}
        self.title_lbl = None
        self.subtitle_lbl = None
        self.hero.itemconfigure(self._hero_title, text=titles[key][0])
        self.hero.itemconfigure(self._hero_sub, text=titles[key][1])
        self.filter_target = "all"
        self.render_content(animate=True)

    def scan_now(self):
        if self._scanning:
            self.toast("Scan already running...")
            return
        self._scanning = True
        self.toast("Scanning library...")
        def work():
            try:
                d = load_db(); scan_library(d); nd=load_db()
            except Exception:
                nd = self.db
            self.after(0, lambda: self._after_scan(nd))
        threading.Thread(target=work, daemon=True).start()

    def _after_scan(self, nd):
        self._scanning = False
        old_g = {g.get("id") for g in self.db.get("games",[])}
        old_t = {t.get("id") for t in self.db.get("trainers",[])}
        self.db = nd
        new_g = [g for g in nd.get("games",[]) if g.get("id") not in old_g]
        new_t = [t for t in nd.get("trainers",[]) if t.get("id") not in old_t]
        self._refresh_nav_styles()
        self.render_content(animate=True)
        self.toast(f"Scan complete: +{len(new_g)} games, +{len(new_t)} trainers")

    def add_current(self):
        if self.view == "trainers": self.add_trainer()
        else: self.add_game()

    def add_game(self):
        folder = filedialog.askdirectory(title="Select Game Folder", parent=self)
        if not folder: return
        p = Path(folder); pstr = str(p.resolve())
        d = load_db()
        if any(g.get("path","").lower()==pstr.lower() for g in d["games"]):
            self.toast("Already in library", error=True); return
        exe = pick_main_exe(p); cov = find_cover(p)
        d["games"].append({"id":uid(pstr),"name":pretty_name(p.name),"path":pstr,
                           "exe":str(exe.resolve()) if exe else "","cover":str(cov.resolve()) if cov else "",
                           "category":"Game","source":"manual","addedAt":time.strftime("%Y-%m-%d %H:%M:%S")})
        save_db(d); self.db=d; self._refresh_nav_styles(); self.render_content(animate=True)
        self.toast("Game added")

    def add_trainer(self):
        f = filedialog.askopenfilename(title="Select Trainer File", parent=self,
                                       filetypes=[("Executables/Archives","*.exe *.zip *.rar *.7z"),("All files","*.*")])
        if not f: return
        p = Path(f); pstr = str(p.resolve())
        d = load_db()
        if any(t.get("path","").lower()==pstr.lower() for t in d["trainers"]):
            self.toast("Already in library", error=True); return
        d["trainers"].append({"id":uid(pstr),"name":prettify_trainer_name(p.name),"path":pstr,
                              "exe":pstr if p.suffix.lower()==".exe" else "",
                              "archive":pstr if p.suffix.lower()!=".exe" else "",
                              "target":guess_target(p.stem),"category":"Trainer/Cheat","source":"manual",
                              "size":p.stat().st_size if p.exists() else 0,"addedAt":time.strftime("%Y-%m-%d %H:%M:%S")})
        save_db(d); self.db=d; self._refresh_nav_styles(); self.render_content(animate=True)
        self.toast("Trainer added")

    def add_mod_folder(self):
        folder = filedialog.askdirectory(title="Select Mod / Tool Folder", parent=self)
        if not folder: return
        p = Path(folder); pstr = str(p.resolve())
        d = load_db()
        if any(t.get("path","").lower()==pstr.lower() for t in d["trainers"]):
            self.toast("Already in library", error=True); return
        exe = pick_main_exe(p)
        d["trainers"].append({"id":uid(pstr),"name":pretty_name(p.name),"path":pstr,
                              "exe":str(exe.resolve()) if exe else "","archive":"",
                              "target":guess_target(p.name),"category":"Mod / Tool","source":"manual",
                              "size":0,"addedAt":time.strftime("%Y-%m-%d %H:%M:%S")})
        save_db(d); self.db=d; self._refresh_nav_styles(); self.render_content(animate=True)
        self.toast("Mod / tool added")

    def _show_add_menu(self):
        m = tk.Menu(self, tearoff=0, bg="#151b23", fg=TEXT, activebackground="#223041",
                    activeforeground="#ffffff", bd=1, relief="flat", font=("Segoe UI", 9))
        m.add_command(label="  Add Game Folder", command=self.add_game)
        m.add_separator()
        m.add_command(label="  Add Mod / Cheat / Trainer File", command=self.add_trainer)
        m.add_command(label="  Add Mod / Tool Folder", command=self.add_mod_folder)
        try:
            x = self.add_btn.winfo_rootx()
            y = self.add_btn.winfo_rooty() + self.add_btn.winfo_height() + 4
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def launch(self, path):
        ok, msg = launch_path(path)
        if not ok: self.toast("Launch failed: " + msg, error=True)

    def set_exe(self, gid):
        f = filedialog.askopenfilename(title="Select Launch EXE", parent=self, filetypes=[("Executables","*.exe"),("All files","*.*")])
        if not f: return
        d = load_db()
        for g in d["games"]:
            if g.get("id")==gid: g["exe"]=str(Path(f).resolve())
        save_db(d); self.db=d; self.render_content(); self.toast("Launch EXE updated")

    def set_cover(self, gid):
        f = filedialog.askopenfilename(title="Select Cover Image", parent=self, filetypes=[("Images","*.png *.jpg *.jpeg *.webp"),("All files","*.*")])
        if not f: return
        d = load_db()
        for g in d["games"]:
            if g.get("id")==gid: g["cover"]=str(Path(f).resolve())
        save_db(d); self.db=d; self.render_content(); self.toast("Cover updated")

    def rename_item(self, kind, iid, old):
        name = tk.simpledialog.askstring("Rename", "New name:", initialvalue=old, parent=self)
        if not name or name==old: return
        d = load_db()
        items = d["games"] if kind=="game" else d["trainers"]
        for it in items:
            if it.get("id")==iid: it["name"]=name
        save_db(d); self.db=d; self.render_content()

    def remove_item(self, kind, iid):
        if not messagebox.askyesno("Remove", "Remove from library? Files on disk will not be deleted.", parent=self): return
        d = load_db()
        if kind=="game": d["games"]=[g for g in d["games"] if g.get("id")!=iid]
        else: d["trainers"]=[t for t in d["trainers"] if t.get("id")!=iid]
        save_db(d); self.db=d; self._refresh_nav_styles(); self.render_content(animate=True)
        self.toast("Removed from library")
    # ---------- render ----------
    def _filtered(self):
        q = (self.search_var.get() or "").strip().lower()
        if q in ("search library...",): q = ""
        games = [g for g in self.db.get("games",[]) if not q or q in (g.get("name","")+" "+g.get("path","")).lower()]
        trainers = [t for t in self.db.get("trainers",[]) if not q or q in (t.get("name","")+" "+t.get("target","")+" "+t.get("path","")).lower()]
        if self.view=="games": return games, []
        if self.view=="trainers": return [], [t for t in trainers if self.filter_target=="all" or t.get("target")==self.filter_target]
        return games, trainers

    def render_content(self, animate=False):
        if not hasattr(self, "content") or self.content is None:
            return
        for w in list(self.content.winfo_children()):
            w.destroy()
        self._card_images.clear()
        games, trainers = self._filtered()
        self.meta_lbl.configure(text=f"{len(games)} games  ·  {len(trainers)} trainers")
        self._render_filters(trainers)
        if self.view in ("games","all"):
            self._render_games(games)
        if self.view in ("trainers","all"):
            self._render_trainers(trainers)
        if not games and not trainers:
            self._render_empty()
        if animate:
            self._animate_content()

    def _render_filters(self, trainers):
        for w in list(self.filter_frame.winfo_children()): w.destroy()
        if self.view!="trainers": return
        targets = ["all"] + sorted({t.get("target","General / Unknown") for t in self.db.get("trainers",[])})
        for t in targets:
            active = self.filter_target==t
            b = tk.Label(self.filter_frame, text=t.upper() if t!="all" else "ALL", bg="#1a2a1d" if active else "#141a22",
                          fg=ACCENT if active else MUTED, font=("Consolas",8,"bold"), padx=9, pady=4, cursor="hand2")
            b.pack(side="left", padx=3)
            b.bind("<Button-1>", lambda e,x=t: (setattr(self,"filter_target",x), self.render_content()))

    def _render_empty(self):
        f = tk.Frame(self.content, bg="#10151c", highlightbackground="#202a36", highlightthickness=1)
        f.pack(fill="x", pady=40)
        tk.Label(f, text="NO ITEMS FOUND", bg="#10151c", fg=TEXT, font=("Segoe UI", 20, "bold")).pack(pady=(40,8))
        tk.Label(f, text="Scan the library folder or add a game/trainer manually.", bg="#10151c", fg=MUTED, font=("Segoe UI", 10)).pack()
        b = self._make_btn(f, "SCAN FOLDER", self.scan_now, primary=True)
        b.pack(pady=24)

    def _animate_content(self):
        # smooth "settle" motion: start slightly scrolled, ease back to top
        try:
            self.canvas.update_idletasks()
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            self.canvas.yview_moveto(0.06)
        except Exception:
            return
        steps = 10
        def step(n=0):
            if n > steps: 
                try: self.canvas.yview_moveto(0.0)
                except Exception: pass
                return
            frac = 0.06 * (1 - (n/steps)) ** 2
            try: self.canvas.yview_moveto(frac)
            except Exception: return
            self.after(16, lambda: step(n+1))
        step(0)
    # ---------- cover images ----------
    def _load_cover(self, path, tw=190, th=230):
        key = (path, tw, th)
        if key in self._img_cache: return self._img_cache[key]
        img = None
        if path and Path(path).exists():
            try:
                img = Image.open(path).convert("RGB")
                iw,ih = img.size
                scale = max(tw/iw, th/ih)
                nw,nh = int(iw*scale), int(ih*scale)
                img = img.resize((nw,nh), Image.LANCZOS)
                l=(nw-tw)//2; t=(nh-th)//2
                img = img.crop((l,t,l+tw,t+th))
                img = ImageEnhance.Brightness(img).enhance(0.85)
                # rounded corners mask
                mask = Image.new("L",(tw,th),0)
                md = ImageDraw.Draw(mask)
                md.rounded_rectangle((0,0,tw-1,th-1), radius=14, fill=255)
                img.putalpha(mask)
            except Exception:
                img = None
        if img is None:
            img = Image.new("RGBA",(tw,th),(20,28,25,255))
            d = ImageDraw.Draw(img)
            for i in range(0, th, 8):
                d.line([(0,i),(tw,i)], fill=(24,32,29,255))
            d.rounded_rectangle((0,0,tw-1,th-1), radius=14, outline=(60,100,70,255), width=2)
        photo = ImageTk.PhotoImage(img)
        self._img_cache[key] = photo
        self._card_images.append(photo)
        return photo

    def _initials(self, name):
        return "".join(w[0] for w in (name or "?").split()[:2]).upper()

    def _render_games(self, games):
        if not games: return
        section = tk.Frame(self.content, bg="#0b0e13")
        section.pack(fill="x")
        tk.Label(section, text="GAME COLLECTION", bg="#0b0e13", fg="#6f8a74", font=("Consolas",9,"bold")).pack(anchor="w", pady=(4,12))

        grid = tk.Frame(section, bg="#0b0e13")
        grid.pack(fill="x")
        cols = self._calc_cols()
        for idx,g in enumerate(games):
            self._game_card(grid, g, idx//cols, idx%cols)

    def _calc_cols(self):
        w = self.canvas.winfo_width() or 1000
        cardw, gap = 210, 18
        return max(2, (w-10)//(cardw+gap))

    def _game_card(self, parent, g, row, col):
        card = tk.Frame(parent, bg="#151b23", highlightbackground="#273140", highlightthickness=1)
        cardw, gap = 210, 18
        card.grid(row=row, column=col, padx=(0,gap), pady=(0,20), sticky="n")

        # cover
        img = self._load_cover(g.get("cover",""), 210, 250)
        cover = tk.Label(card, image=img, bg="#0f1318", cursor="hand2")
        cover.image = img
        cover.pack(padx=1,pady=(1,0))
        cover.bind("<Button-1>", lambda e: (self.launch(g["exe"]) if g.get("exe") else self.set_exe(g.get("id"))))
        cover.bind("<Button-3>", lambda e: self._open_game_menu(e,g,card))
        cover.bind("<Enter>", lambda e: card.configure(highlightbackground=ACCENT))
        cover.bind("<Leave>", lambda e: card.configure(highlightbackground="#273140"))

        # overlay badge
        badge = tk.Label(cover, text="● OFFLINE", bg="#101610", fg="#9fe598", font=("Consolas",8,"bold"), padx=6, pady=2)
        badge.place(x=8,y=8)
        if g.get("missing"):
            badge.configure(text="● MISSING", fg="#ffaaaa")

        # body
        body = tk.Frame(card, bg="#151b23")
        body.pack(fill="x", padx=12, pady=(10,12))
        name = g.get("name","Game")
        nl = tk.Label(body, text=name[:32], bg="#151b23", fg=TEXT, font=("Segoe UI",11,"bold"), anchor="w", justify="left", wraplength=185)
        nl.pack(anchor="w")
        tk.Label(body, text=self._short_path(g.get("exe") or g.get("path","")), bg="#151b23", fg="#6d7985",
                 font=("Consolas",8), anchor="w", wraplength=185, justify="left").pack(anchor="w", pady=(3,8))

        actions = tk.Frame(body, bg="#151b23")
        actions.pack(fill="x")
        has_exe = bool(g.get("exe"))
        play = self._make_btn(actions, "▶ PLAY" if has_exe else "SET EXE",
                              (lambda: self.launch(g["exe"])) if has_exe else (lambda: self.set_exe(g.get("id"))),
                              primary=has_exe)
        play.pack(side="left", fill="x", expand=True)
        mbtn = tk.Label(actions, text="⋯", bg="#1b232d", fg="#b7c3cd", font=("Segoe UI",14,"bold"), padx=10, pady=6, cursor="hand2")
        mbtn.pack(side="left", padx=(6,0))
        mbtn.bind("<Button-1>", lambda e: self._open_game_menu(e,g,card))

    def _short_path(self, p):
        if not p: return ""
        name = str(p).split("\\")[-1]
        return name if len(name)<=32 else name[:29]+"..."

    def _open_game_menu(self, event, g, card):
        m = tk.Menu(self, tearoff=0, bg="#151b23", fg=TEXT, activebackground="#223041", activeforeground="#ffffff",
                    bd=1, relief="flat", font=("Segoe UI",9))
        m.add_command(label="Open Folder", command=lambda: self.launch(str(Path(g.get("path","")).parent if Path(g.get("path","")).is_file() else Path(g.get("path","")))))
        m.add_command(label="Set Launch EXE", command=lambda: self.set_exe(g.get("id")))
        m.add_command(label="Set Cover Image", command=lambda: self.set_cover(g.get("id")))
        m.add_separator()
        m.add_command(label="Rename", command=lambda: self.rename_item("game", g.get("id"), g.get("name","")))
        m.add_command(label="Remove from Library", foreground=DANGER, command=lambda: self.remove_item("game", g.get("id")))
        try: m.tk_popup(event.x_root, event.y_root)
        finally: m.grab_release()
    def _render_trainers(self, trainers):
        if not trainers: return
        section = tk.Frame(self.content, bg="#0b0e13")
        section.pack(fill="x")
        head = tk.Frame(section, bg="#0b0e13")
        head.pack(fill="x", pady=(4,12))
        tk.Label(head, text="MODS / CHEATS / TRAINERS", bg="#0b0e13", fg="#d8bd6c", font=("Consolas",9,"bold")).pack(side="left")
        tk.Label(head, text=f"  {len(trainers)} items", bg="#0b0e13", fg="#6f7a86", font=("Consolas",8)).pack(side="left")

        panel = tk.Frame(section, bg="#111721", highlightbackground="#25303d", highlightthickness=1)
        panel.pack(fill="x")
        h = tk.Frame(panel, bg="#151c26")
        h.pack(fill="x")
        tk.Label(h, text="MOD / CHEAT / TRAINER", bg="#151c26", fg="#80909e", font=("Consolas",8,"bold"), width=44, anchor="w").pack(side="left", padx=10, pady=10)
        tk.Label(h, text="TARGET", bg="#151c26", fg="#80909e", font=("Consolas",8,"bold"), width=22, anchor="w").pack(side="left", padx=10)
        tk.Label(h, text="TYPE", bg="#151c26", fg="#80909e", font=("Consolas",8,"bold"), width=8, anchor="w").pack(side="left", padx=10)
        tk.Label(h, text="ACTIONS", bg="#151c26", fg="#80909e", font=("Consolas",8,"bold"), width=22, anchor="w").pack(side="left", padx=10)

        for idx,t in enumerate(trainers):
            bg = "#111721" if idx%2==0 else "#131a23"
            r = tk.Frame(panel, bg=bg)
            r.pack(fill="x")
            cat = t.get("category","")
            icon = "\u2699" if cat=="Mod / Tool" else "\u26a1"
            tk.Label(r, text=f"{icon}  {t.get('name','')[:48]}", bg=bg, fg=TEXT, font=("Segoe UI",10,"bold"), width=44, anchor="w", padx=10, pady=9).pack(side="left")
            tk.Label(r, text=t.get("target","General / Unknown")[:24], bg=bg, fg="#d8bd6c", font=("Consolas",8,"bold"), width=22, anchor="w").pack(side="left", padx=10)
            ppath = t.get("path","")
            if ppath and Path(ppath).is_dir():
                typ = "FOLDER"
            elif ppath and ppath.lower().endswith(".exe"):
                typ = "EXE"
            elif ppath and "." in ppath:
                typ = ppath.split(".")[-1].upper()[:8]
            else:
                typ = "FILE"
            tk.Label(r, text=typ, bg=bg, fg="#80909e", font=("Consolas",8), width=8, anchor="w").pack(side="left", padx=10)
            act = tk.Frame(r, bg=bg)
            act.pack(side="left", padx=10)
            isexe = bool(t.get("exe","").lower().endswith(".exe"))
            isdir = bool(ppath) and Path(ppath).is_dir()
            self._make_btn(act, "LAUNCH" if isexe else "OPEN", lambda p=(t.get("exe") or t.get("path")): self.launch(p), primary=isexe).pack(side="left", padx=(0,6))
            if not isdir:
                self._make_btn(act, "FOLDER", lambda p=str(Path(ppath).parent if Path(ppath).is_file() else Path(ppath)): self.launch(p)).pack(side="left", padx=(0,6))
            self._make_btn(act, "REMOVE", lambda i=t.get("id"): self.remove_item("trainer",i)).pack(side="left")

        note = tk.Frame(section, bg="#10151c", highlightbackground="#202a36", highlightthickness=1)
        note.pack(fill="x", pady=(16,0))
        tk.Label(note, text="TIP  use + ADD -> Mod/Cheat file or Mod/Tool folder, or drop files in trainers/ then SCAN FOLDER.",
                 bg="#10151c", fg=MUTED, font=("Consolas",9), anchor="w").pack(anchor="w", padx=14, pady=12)
    # ---------- startup ----------
    def run(self):
        self._game_card_row = 0
        self.mainloop()

def main():
    app = App()
    app.run()

if __name__ == "__main__":
    main()
