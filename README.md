# Game Library

A **fully offline, dark, game-themed desktop library and launcher** for Windows.
It auto-detects your games, mods, trainers and cheat tools, shows them in a slick
animated UI, and launches them with one click. No account, no internet, no telemetry.

![platform](https://img.shields.io/badge/platform-Windows-0078D4)
![python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![license](https://img.shields.io/badge/license-MIT-green)

## Features

- Auto-detects game folders, mods, trainers and cheat tools
- Separate **GAMES** and **MODS & CHEATS** sections
- Auto-rescan on launch and every ~15 seconds for new content
- Manual add: game folder, mod/cheat file, or mod/tool folder
- One-click launch, open folder, set custom EXE, set cover, rename, remove
- Dark game theme with wallpaper hero banner, sidebar art, fade-in window,
  pulsing accent, hover glow and smooth transitions
- 100% offline. Data stored locally in `gamelib_data/library.json`

## Screenshots

> Drop your own screenshots here (e.g. `docs/screenshot-games.png`).

## Download / Run

### Option 1 - Prebuilt EXE
1. Download `release/GameLibrary.exe`
2. Copy it into the folder that contains your game folders
3. Run it

### Option 2 - Run from source
```bat
pip install -r requirements.txt
python src/app.py
```

## Build the EXE yourself

```bat
build_exe.bat
```
The executable is written to `release/GameLibrary.exe`.

## How it works

The **library root** is the folder that contains your game folders:

- If the EXE is in `release/`, the library root is the parent folder.
- If you copy the EXE directly into your games folder, that folder is the root.
- When running from source, the root is the parent of this repo folder.

Put each game in its own folder (containing its `.exe`). Folders whose names/tools
look like mods (`mod`, `modengine`, `trainer`, `cheat`, `fix`, `tool`) are placed in
**MODS & CHEATS** instead of Games.

## Project structure

```
GameLibrary/
├── README.md
├── LICENSE
├── requirements.txt
├── .gitignore
├── build_exe.bat
├── Start Game Library.bat
├── GITHUB.md
├── src/
│   ├── app.py                 # Tkinter UI (cards, sections, animations)
│   ├── launcher.py            # scanning, library DB, launching
│   └── assets/
│       ├── gamelibrary.png    # source icon art
│       └── gamelibrary.ico    # Windows icon
└── release/
    └── GameLibrary.exe        # packaged build
```

## Adding content

Use the **+ ADD** menu in the app:

- **Add Game Folder** - adds a game card
- **Add Mod / Cheat / Trainer File** - adds a `.exe/.zip/.rar/.7z`
- **Add Mod / Tool Folder** - adds a folder like `Sekiro-ModEngine-1.6-Fix`

Or drop trainer files in `trainers/` and press **SCAN FOLDER**.

## License

MIT - see [LICENSE](LICENSE).
