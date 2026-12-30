@echo off
rem Trafficity Optifine Mod - double-click to play the MODDED game.
rem ASCII-only on purpose (cmd.exe reads .cmd in the local ANSI codepage).
rem Auto-detects Steam and Trafficity on any drive, installs/updates the mod
rem if needed, launches it via Steam, and restores vanilla on game exit.
setlocal
cd /d "%~dp0"
if not exist "%~dp0launch-modded.ps1" (
    echo ERROR: launch-modded.ps1 not found next to this file.
    pause
    endlocal
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launch-modded.ps1" %*
endlocal
