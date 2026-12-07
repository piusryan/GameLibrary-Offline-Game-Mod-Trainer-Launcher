@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo  Building GameLibrary.exe
echo ============================================

echo Installing dependencies...
python -m pip install --upgrade customtkinter pillow pyinstaller
if errorlevel 1 goto :error

echo.
echo Running PyInstaller...
pyinstaller --noconfirm --onefile --windowed ^
  --name "GameLibrary" ^
  --icon "src\assets\gamelibrary.ico" ^
  --add-data "src\assets\gamelibrary.ico;." ^
  --add-data "src\assets\gamelibrary.png;." ^
  --collect-all customtkinter ^
  --distpath "release" ^
  --workpath "build" ^
  "src\app.py"
if errorlevel 1 goto :error

echo.
echo Done! Exe created at: release\GameLibrary.exe
pause
exit /b 0

:error
echo.
echo Build failed. See the messages above.
pause
exit /b 1
