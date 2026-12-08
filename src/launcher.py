import json, os, sys, subprocess, threading, webbrowser, mimetypes, hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from pathlib import Path
import tkinter as tk
from tkinter import filedialog

def _resolve_root():
    """Return the game-library root (the folder that contains the game folders)."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent
    # if the app lives in a release/dist/bin folder inside this repo,
    # the library is the parent of the repo folder
    if base.name.lower() in ("release", "dist", "bin"):
        repo = base.parent
        if (repo / "src").exists() or (repo / ".git").exists() or (repo / "README.md").exists():
            return repo.parent
        return repo
    # source layout: <root>/RepoName/src/ -> root is two levels up from src
    if base.name.lower() == "src":
        return base.parent.parent
    return base

ROOT = _resolve_root()
DATA_DIR = ROOT / "gamelib_data"
APP_DIR = Path(__file__).resolve().parent / "app"
DB_PATH = DATA_DIR / "library.json"
PORT = 8765

GAME_DIR_HINTS = {"gta", "quake 3 arena", "stranded deep", "sekiro-modengine-1.6-fix"}
TRAINER_EXT = {".exe", ".zip", ".rar", ".7z"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico"}
SKIP_DIRS = {"gamelibrary", "__pycache__", ".git", "trainers"}
SKIP_EXE_NAMES = {"unins000.exe", "uninstall.exe", "crashhandler.exe", "unitycrashhandler64.exe", "unitycrashhandler32.exe"}

def load_db():
    if DB_PATH.exists():
        try:
            return json.loads(DB_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"games": [], "trainers": [], "settings": {"library_root": str(ROOT)}}

def save_db(db):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")

def uid(s):
    return hashlib.md5(s.lower().encode("utf-8", "ignore")).hexdigest()[:12]

MOD_KEYWORDS = ("modengine", "mod engine", "modloader", "mod loader", "trainer", "cheat", "-fix", "_fix", "fixer", " mod ", "mods")

def is_mod_dir(p: Path):
    if not p.is_dir():
        return False
    name = p.name.lower()
    if name in SKIP_DIRS:
        return False
    if any(k in name for k in MOD_KEYWORDS):
        return True
    exes = [e for e in p.glob("*.exe") if e.name.lower() not in SKIP_EXE_NAMES]
    if exes and all(any(k in e.name.lower() for k in ("mod", "fix", "trainer", "cheat", "tool")) for e in exes):
        return True
    return False

def is_game_dir(p: Path):
    if not p.is_dir():
        return False
    name = p.name.lower()
    if name in SKIP_DIRS:
        return False
    # folder that looks like a mod/tool belongs in the mods section, not games
    if is_mod_dir(p):
        return False
    # has an exe inside (shallow) that looks like a game/app (not just trainers)
    exes = [e for e in p.glob("*.exe") if e.name.lower() not in SKIP_EXE_NAMES]
    real = [e for e in exes if "trainer" not in e.name.lower()]
    if real:
        return True
    # known names
    if name in GAME_DIR_HINTS:
        return True
    return False

def pick_main_exe(folder: Path):
    exes = [e for e in folder.glob("*.exe") if e.name.lower() not in SKIP_EXE_NAMES]
    if not exes:
        # try one level deeper
        exes = [e for e in folder.glob("*/*.exe") if e.name.lower() not in SKIP_EXE_NAMES]
    if not exes:
        return None
    # prefer names that look like game launchers
    def score(e: Path):
        n = e.name.lower()
        s = 0
        if "launcher" in n: s -= 2
        if "server" in n or "ded" in n: s -= 3
        if "setup" in n or "install" in n or "unins" in n: s -= 5
        if "crash" in n: s -= 5
        if folder.name.lower().split()[0] in n: s += 5
        if n in ("gta_sa.exe","quake3e.x64.exe","stranded_deep_x64.exe","stranded_deep.exe","sekiro.exe"): s += 10
        # prefer x64
        if "x64" in n: s += 1
        # prefer larger exe as heuristic
        try: s += min(e.stat().st_size / 10_000_000, 3)
        except: pass
        return -s
    exes.sort(key=score)
    return exes[0]

def find_cover(folder: Path):
    # look for common cover/icon images
    candidates = []
    for pat in ["cover.*","poster.*","header.*","library.*","capsule.*","box.*","icon.*","*.ico","*.png","*.jpg","*.jpeg","*.webp"]:
        candidates.extend(folder.glob(pat))
    # also check common subdirs
    for sub in ["", "assets", "img", "images"]:
        base = folder / sub if sub else folder
        if base.exists():
            for name in ["cover","poster","header","library_600x900","library_hero","capsule"]:
                for ext in [".jpg",".png",".jpeg",".webp"]:
                    p = base / (name+ext)
                    if p.exists(): candidates.append(p)
    # prefer non-tiny, prefer jpg/png
    seen = set()
    uniq = []
    for c in candidates:
        k=str(c).lower()
        if k in seen: continue
        seen.add(k)
        if c.suffix.lower() in IMAGE_EXT and c.is_file():
            uniq.append(c)
    if not uniq:
        # look for any image in root (not deep) excluding tiny
        for c in folder.iterdir():
            if c.suffix.lower() in {".png",".jpg",".jpeg",".webp"} and c.is_file():
                try:
                    if c.stat().st_size > 10_000: uniq.append(c)
                except: pass
    if not uniq:
        return None
    def score(p:Path):
        n=p.name.lower(); s=0
        for k in ["cover","poster","header","library","capsule","box"]: 
            if k in n: s+=5
        if p.suffix.lower()==".ico": s-=1
        try: s+=min(p.stat().st_size/100000,5)
        except: pass
        return -s
    uniq.sort(key=score)
    return uniq[0]

def pretty_name(name: str):
    # clean folder name
    n = name.replace("_"," ").replace("-", " ").strip()
    # keep original casing if it looks intentional
    if n.isupper() or n.islower():
        n = n.title()
    return n

def scan_library(db):
    existing_game_paths = {g.get("path","").lower() for g in db["games"]}
    existing_trainer_paths = {t.get("path","").lower() for t in db["trainers"]}
    added = {"games":0,"trainers":0}
    lib_root = Path(db.get("settings",{}).get("library_root", str(ROOT)))
    if not lib_root.exists():
        lib_root = ROOT

    def add_mod_folder(folder: Path, source="auto"):
        pstr = str(folder.resolve())
        if pstr.lower() in existing_trainer_paths:
            return False
        exe = pick_main_exe(folder)
        db["trainers"].append({
            "id": uid(pstr),
            "name": pretty_name(folder.name),
            "path": pstr,
            "exe": str(exe.resolve()) if exe else "",
            "archive": "",
            "target": guess_target(folder.name),
            "category": "Mod / Tool",
            "source": source,
            "size": 0,
            "addedAt": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        })
        existing_trainer_paths.add(pstr.lower())
        return True

    # migrate games that are actually mod/tool folders into the mods section
    moved = []
    for g in list(db["games"]):
        gp = Path(g.get("path",""))
        if gp.is_dir() and is_mod_dir(gp):
            if add_mod_folder(gp, g.get("source","auto")):
                added["trainers"] += 1
            moved.append(g.get("id"))
    if moved:
        db["games"] = [g for g in db["games"] if g.get("id") not in moved]

    # scan top-level dirs as games or mods
    for child in sorted(lib_root.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir():
            continue
        pstr = str(child.resolve())
        if is_mod_dir(child):
            if add_mod_folder(child):
                added["trainers"] += 1
            continue
        if is_game_dir(child):
            if pstr.lower() in existing_game_paths:
                # update exe/cover if missing
                for g in db["games"]:
                    if g.get("path","").lower()==pstr.lower():
                        if not g.get("exe") or not Path(g["exe"]).exists():
                            exe = pick_main_exe(child)
                            if exe: g["exe"]=str(exe.resolve())
                        if not g.get("cover") or not Path(g.get("cover","" )).exists():
                            cov = find_cover(child)
                            if cov: g["cover"]=str(cov.resolve())
                continue
            exe = pick_main_exe(child)
            cov = find_cover(child)
            db["games"].append({
                "id": uid(pstr),
                "name": pretty_name(child.name),
                "path": pstr,
                "exe": str(exe.resolve()) if exe else "",
                "cover": str(cov.resolve()) if cov else "",
                "category": "Game",
                "source": "auto",
                "addedAt": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
            })
            existing_game_paths.add(pstr.lower())
            added["games"]+=1

    # scan trainers: root loose trainer exe files + trainers/ folder
    trainer_locations = []
    trainers_dir = lib_root / "trainers"
    if trainers_dir.exists():
        for p in trainers_dir.rglob("*"):
            if p.is_file() and p.suffix.lower() in TRAINER_EXT:
                trainer_locations.append(p)
    # root-level trainer-like exes (contain 'trainer' in name or are known)
    for p in lib_root.glob("*.exe"):
        n=p.name.lower()
        if "trainer" in n:
            trainer_locations.append(p)
    # also top-level zips that look like trainers
    for p in lib_root.glob("*.url"):
        pass

    for p in sorted(trainer_locations, key=lambda x: x.name.lower()):
        pstr = str(p.resolve())
        if pstr.lower() in existing_trainer_paths: 
            continue
        # guess target game from name
        target = guess_target(p.stem)
        db["trainers"].append({
            "id": uid(pstr),
            "name": prettify_trainer_name(p.name),
            "path": pstr,
            "exe": pstr if p.suffix.lower()==".exe" else "",
            "archive": pstr if p.suffix.lower()!=".exe" else "",
            "target": target,
            "category": "Trainer/Cheat",
            "source": "auto",
            "size": p.stat().st_size,
            "addedAt": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        })
        existing_trainer_paths.add(pstr.lower())
        added["trainers"]+=1

    # mark missing
    for g in db["games"]:
        g["missing"] = not Path(g.get("path","")).exists()
    for t in db["trainers"]:
        t["missing"] = not Path(t.get("path","")).exists()
    save_db(db)
    return added

def guess_target(name: str):
    n = name.lower()
    mapping = [
        ("dark souls", "Dark Souls III"),
        ("skyrim", "Skyrim Special Edition"),
        ("bannerlord", "Mount & Blade II: Bannerlord"),
        ("troy", "Total War Saga: Troy"),
        ("gta", "GTA San Andreas"),
        ("sekiro", "Sekiro"),
        ("quake", "Quake 3 Arena"),
        ("stranded", "Stranded Deep"),
    ]
    for k,v in mapping:
        if k in n: return v
    return "General / Unknown"

def prettify_trainer_name(filename: str):
    n = Path(filename).stem
    n = n.replace("_"," ").replace("-", " ")
    n = " ".join(n.split())
    return n

def launch_path(path_str):
    p = Path(path_str)
    if not p.exists():
        return False, "Path not found"
    try:
        if os.name == "nt":
            # Use the file's own folder as CWD (important for many games/mod loaders).
            cwd = str(p.parent if p.is_file() else p)
            if p.is_file() and p.suffix.lower() == ".exe":
                subprocess.Popen([str(p)], cwd=cwd, close_fds=True)
            else:
                os.startfile(str(p))
        else:
            subprocess.Popen(["xdg-open", str(p)])
        return True, "Launched"
    except Exception as e:
        return False, str(e)

def pick_dialog(kind="folder"):
    # run tkinter in a thread-safe way by spawning a subprocess call to python
    # but easier: use a small inline tk call in this process (we're on main thread handling? no, server thread)
    # We'll handle via a dedicated helper script invocation.
    import tempfile, textwrap
    if kind == "folder":
        script = "import tkinter as tk; from tkinter import filedialog; r=tk.Tk(); r.withdraw(); r.attributes('-topmost',True); p=filedialog.askdirectory(title='Select Game Folder'); print(p or '')"
    else:
        script = "import tkinter as tk; from tkinter import filedialog; r=tk.Tk(); r.withdraw(); r.attributes('-topmost',True); p=filedialog.askopenfilename(title='Select File', filetypes=[('Executables/Archives','*.exe *.zip *.rar *.7z'),('All files','*.*')]); print(p or '')"
    r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    return (r.stdout or "").strip().strip('"')

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, (bytes, bytearray)) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        qs = parse_qs(u.query)
        if path == "/" or path == "/index.html":
            return self.serve_file(APP_DIR / "index.html")
        if path == "/api/library":
            db = load_db()
            scan_library(db)
            db = load_db()
            return self._json(200, db)
        if path == "/api/scan":
            db = load_db()
            added = scan_library(db)
            db = load_db()
            return self._json(200, {"ok": True, "added": added, "db": db})
        if path == "/api/file":
            fp = qs.get("path", [""])[0]
            if not fp: return self._json(400, {"error":"missing path"})
            p = Path(fp)
            # security: only allow under ROOT
            try:
                rp = p.resolve()
                root_r = ROOT.resolve()
                if not str(rp).lower().startswith(str(root_r).lower()):
                    return self._json(403, {"error":"forbidden"})
            except Exception:
                return self._json(400, {"error":"bad path"})
            if not p.exists(): return self._json(404, {"error":"not found"})
            return self.serve_file(p)
        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            p = (APP_DIR / rel).resolve()
            if not str(p).lower().startswith(str(APP_DIR.resolve()).lower()):
                return self._json(403, {"error":"forbidden"})
            return self.serve_file(p)
        return self._json(404, {"error":"not found"})

    def serve_file(self, p: Path):
        if not p.exists() or not p.is_file():
            return self._json(404, {"error":"not found"})
        ctype = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
        try:
            data = p.read_bytes()
        except Exception as e:
            return self._json(500, {"error": str(e)})
        self._send(200, data, ctype)

    def do_POST(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            body = {}
        if path == "/api/launch":
            p = body.get("path","")
            ok, msg = launch_path(p)
            return self._json(200 if ok else 500, {"ok": ok, "msg": msg})
        if path == "/api/open-folder":
            p = body.get("path","")
            target = str(Path(p).parent if Path(p).is_file() else Path(p))
            ok, msg = launch_path(target)
            return self._json(200 if ok else 500, {"ok": ok, "msg": msg})
        if path == "/api/pick-game-folder":
            picked = pick_dialog("folder")
            if not picked: return self._json(200, {"ok": False, "cancelled": True})
            p = Path(picked)
            db = load_db()
            pstr = str(p.resolve())
            if not any(g.get("path","").lower()==pstr.lower() for g in db["games"]):
                exe = pick_main_exe(p)
                cov = find_cover(p)
                db["games"].append({
                    "id": uid(pstr),
                    "name": body.get("name") or pretty_name(p.name),
                    "path": pstr,
                    "exe": str(exe.resolve()) if exe else "",
                    "cover": str(cov.resolve()) if cov else "",
                    "category": body.get("category") or "Game",
                    "source": "manual",
                    "addedAt": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
                })
                save_db(db)
            return self._json(200, {"ok": True, "path": pstr, "db": load_db()})
        if path == "/api/pick-trainer":
            picked = pick_dialog("file")
            if not picked: return self._json(200, {"ok": False, "cancelled": True})
            p = Path(picked)
            db = load_db()
            pstr = str(p.resolve())
            if not any(t.get("path","").lower()==pstr.lower() for t in db["trainers"]):
                db["trainers"].append({
                    "id": uid(pstr),
                    "name": prettify_trainer_name(p.name),
                    "path": pstr,
                    "exe": pstr if p.suffix.lower()==".exe" else "",
                    "archive": pstr if p.suffix.lower()!=".exe" else "",
                    "target": guess_target(p.stem),
                    "category": "Trainer/Cheat",
                    "source": "manual",
                    "size": p.stat().st_size if p.exists() else 0,
                    "addedAt": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
                })
                save_db(db)
            return self._json(200, {"ok": True, "path": pstr, "db": load_db()})
        if path == "/api/update":
            # update name/category/exe/cover mapping
            db = load_db()
            kind = body.get("kind")
            item_id = body.get("id")
            items = db["games"] if kind=="game" else db["trainers"] if kind=="trainer" else None
            if items is None: return self._json(400, {"error":"bad kind"})
            for it in items:
                if it.get("id")==item_id:
                    for k in ["name","category","target","exe","cover"]:
                        if k in body and body[k] is not None:
                            it[k]=body[k]
                    save_db(db)
                    return self._json(200, {"ok": True, "db": db})
            return self._json(404, {"error":"not found"})
        if path == "/api/remove":
            db = load_db()
            kind = body.get("kind"); item_id = body.get("id")
            if kind=="game":
                db["games"] = [g for g in db["games"] if g.get("id")!=item_id]
            elif kind=="trainer":
                db["trainers"] = [t for t in db["trainers"] if t.get("id")!=item_id]
            else:
                return self._json(400, {"error":"bad kind"})
            save_db(db)
            return self._json(200, {"ok": True, "db": db})
        if path == "/api/set-exe":
            # pick exe for a game
            picked = pick_dialog("file")
            if not picked: return self._json(200, {"ok": False, "cancelled": True})
            db = load_db()
            for g in db["games"]:
                if g.get("id")==body.get("id"):
                    g["exe"]=str(Path(picked).resolve())
                    save_db(db)
                    return self._json(200, {"ok": True, "db": db})
            return self._json(404, {"error":"not found"})
        if path == "/api/set-cover":
            picked = pick_dialog("file")
            if not picked: return self._json(200, {"ok": False, "cancelled": True})
            db = load_db()
            for g in db["games"]:
                if g.get("id")==body.get("id"):
                    g["cover"]=str(Path(picked).resolve())
                    save_db(db)
                    return self._json(200, {"ok": True, "db": db})
            return self._json(404, {"error":"not found"})
        return self._json(404, {"error":"not found"})


def run_server():
    db = load_db()
    scan_library(db)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"GameLibrary running at http://127.0.0.1:{PORT}")
    server.serve_forever()

if __name__ == "__main__":
    # launch the native desktop UI
    import app
    app.main()
