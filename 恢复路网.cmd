@echo off
REM One-click restore of the crash-rescue roadnet snapshot onto your save.
REM Roads/buildings are kept, cars are cleared (they respawn in game).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\RestoreRoadnet.ps1"
pause
