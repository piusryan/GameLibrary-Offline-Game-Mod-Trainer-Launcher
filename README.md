# Game Library

A **fully offline, dark, premium desktop library and launcher** for Windows.
It auto-detects your games, mods, trainers and cheat tools, shows them in a modern
animated UI, and launches them with one click. No account, no internet, no telemetry.

![platform](https://img.shields.io/badge/platform-Windows-0078D4)
![python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![license](https://img.shields.io/badge/license-MIT-green)

## Features

- Premium dark CustomTkinter UI with wallpaper hero, glowing accents, and smooth animations
- Fancy animated total counter with a live progress ring (games vs mods)
- Auto-detects game folders, mods, trainers and cheat tools
- Separate **GAMES** and **MODS & CHEATS** sections (+ ALL view)
- Auto-rescan on launch and every ~15 seconds for new content
- Manual add: game folder, mod/cheat file, or mod/tool folder
- One-click launch, open folder, set custom EXE, set cover, rename, remove
- 100% offline. Data stored locally in gamelib_data/library.json

## Run from source

`at
pip install -r requirements.txt
python src/app.py
`

## Build the EXE

`at
build_exe.bat
`
The executable is written to elease/GameLibrary.exe.

## How it works

The **library root** is the folder that contains your game folders:

- If the EXE is in elease/, the library root is the parent folder.
- If you copy the EXE directly into your games folder, that folder is the root.
- When running from source, the root is the parent of this repo folder.

Put each game in its own folder (containing its .exe). Folders whose names/tools
look like mods (mod, modengine, 	rainer, cheat, ix, 	ool) are placed in
**MODS & CHEATS** instead of Games.

## Project structure

`
GameLibrary/
  README.md
  LICENSE
  requirements.txt
  .gitignore
  build_exe.bat
  Start Game Library.bat
  src/
    app.py                 # Premium CustomTkinter UI
    launcher.py            # scanning, library DB, launching
    assets/
      gamelibrary.png
      gamelibrary.ico
  release/
    GameLibrary.exe
`

## License

MIT - see [LICENSE](LICENSE).
