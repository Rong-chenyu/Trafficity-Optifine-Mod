#!/usr/bin/env pwsh
# Trafficity Optifine Mod - manually restore the ORIGINAL app.asar.
# Auto-detects Steam + game folder (override with -GameDir if needed).
# Usage: powershell -ExecutionPolicy Bypass -File RestoreVanilla.ps1

param(
    [string]$GameDir = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "TrafficityLocator.ps1")

if (-not $GameDir) {
    $GameDir = Find-TrafficityGameDir -SteamPath (Get-SteamInstallPath) -Workspace (Split-Path $PSScriptRoot -Parent)
}
if (-not $GameDir) {
    Write-Host "Game folder not found automatically. Pass -GameDir." -ForegroundColor Red
    exit 1
}

$resDir  = Join-Path $GameDir "resources"
$orig    = Join-Path $resDir "app.asar.original"
$active  = Join-Path $resDir "app.asar"

if (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) {
    Write-Host "ERROR: Trafficity is running. Close it first." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $orig)) {
    Write-Host "app.asar.original backup not found. Use Steam -> Properties -> Installed Files -> Verify integrity of game files." -ForegroundColor Yellow
    exit 1
}

Copy-Item $orig $active -Force
Write-Host "Vanilla restored: $active" -ForegroundColor Green
