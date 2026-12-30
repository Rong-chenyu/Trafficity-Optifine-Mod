@echo off
rem Trafficity Optifine Mod - double-click to play the MODDED game.
rem ASCII-only on purpose: cmd.exe reads this file in the local codepage,
rem so the launcher script is named in ASCII (launch-modded.ps1) and called
rem by exact name. A wildcard here is dangerous: any helper .ps1 in this
rem folder (e.g. _chk.ps1) would be picked up first and the window would
rem flash and exit without launching the game.
setlocal
cd /d "%~dp0"
if not exist "%~dp0launch-modded.ps1" (
    echo ERROR: launch-modded.ps1 not found next to this file.
    pause
    endlocal
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launch-modded.ps1"
endlocal
