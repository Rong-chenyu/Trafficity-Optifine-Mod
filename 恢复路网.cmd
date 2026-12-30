@echo off
REM Safe roadnet restore: adds a NEW rescue slot, never overwrites existing saves.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\RestoreRoadnet.ps1" %*
pause
