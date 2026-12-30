param([string]$GameDir = "")
$root = Split-Path $PSScriptRoot -Parent
$argsList = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $root "launch-modded.ps1"))
if ($GameDir) { $argsList += @("-GameDir", $GameDir) }
& powershell @argsList
