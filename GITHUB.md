# GitHub Repository Setup

## Repository name
```
GameLibrary
```
(or `offline-game-library`, `game-library-launcher`)

## Title (repo "About")
```
Offline Game Library — dark animated Windows game, mod & trainer launcher
```

## Short description (About field, max ~350 chars)
```
A fully offline, dark & animated desktop game library for Windows. Auto-detects games, mods, trainers and cheat tools, organizes them into sections, and launches them with one click. Built with Python + Tkinter, packaged as a standalone EXE. No internet, no telemetry.
```

## Topics (tags)
```
game-launcher  game-library  offline  windows  python  tkinter  pillow
pyinstaller  desktop-app  game-manager  mod-manager  trainer  dark-theme
portable  no-internet  steam-alternative
```

## First push (copy-paste)

```bat
cd GameLibrary
git init
git add .
git commit -m "Initial commit: offline game library desktop app"
git branch -M main
git remote add origin https://github.com/<your-username>/GameLibrary.git
git push -u origin main
```

## Notes
- `release/GameLibrary.exe` is ~30 MB and is included in the repo. GitHub allows files
  up to 100 MB, so this is fine. For a cleaner setup you can also attach the EXE to a
  **Release** instead of committing it.
- Screenshots: add them under `docs/` and reference them in `README.md`.
