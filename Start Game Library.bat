@echo off
cd /d "%~dp0"
if exist "release\GameLibrary.exe" (
  start "" "release\GameLibrary.exe"
) else (
  start "" pythonw "src\app.py"
)
