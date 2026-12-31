# Trafficity locator - finds Steam and the Trafficity game on any drive/library.
# Dot-sourced by launch-modded.ps1 and launcher/InstallMod.ps1.
# Requires PowerShell 5.1+ (Windows PowerShell or pwsh).

function Get-SteamInstallPath {
    $candidates = @()
    foreach ($rk in @("HKCU:\Software\Valve\Steam", "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam", "HKLM:\SOFTWARE\Valve\Steam")) {
        try {
            $p = Get-ItemProperty -Path $rk -ErrorAction Stop
            if ($p.SteamPath) { $candidates += $p.SteamPath }
            if ($p.InstallPath) { $candidates += $p.InstallPath }
        } catch {}
    }
    $candidates += @("C:\Program Files (x86)\Steam", "C:\Program Files\Steam", "D:\Steam", "D:\steam", "E:\Steam", "F:\Steam")
    foreach ($c in $candidates) {
        if ($c -and (Test-Path (Join-Path $c "steam.exe"))) {
            return (Resolve-Path $c).Path
        }
    }
    return $null
}

function Get-SteamLibraryFolders([string]$SteamPath) {
    $libs = New-Object System.Collections.Generic.List[string]
    if ($SteamPath) { $libs.Add((Resolve-Path $SteamPath).Path) }
    if (-not $SteamPath) { return $libs }
    $vdf = Join-Path $SteamPath "steamapps\libraryfolders.vdf"
    if (Test-Path $vdf) {
        try {
            $txt = Get-Content $vdf -Raw -ErrorAction Stop
            $matches = [regex]::Matches($txt, '"path"\s*"([^"]+)"')
            foreach ($m in $matches) {
                $p = $m.Groups[1].Value -replace '\\\\', '\'
                if ($p -and (Test-Path $p)) { $libs.Add((Resolve-Path $p).Path) }
            }
        } catch {}
    }
    return ($libs | Select-Object -Unique)
}

function Find-TrafficityGameDir {
    param(
        [string]$GameDir,
        [string]$SteamPath = (Get-SteamInstallPath),
        [string]$Workspace
    )
    if ($GameDir -and (Test-Path (Join-Path $GameDir "resources\app.asar"))) {
        return (Resolve-Path $GameDir).Path
    }
    # Cached path from a previous launch
    if ($Workspace) {
        $cache = Join-Path $Workspace ".trafficity-path.txt"
        if (Test-Path $cache) {
            $c = (Get-Content $cache -Raw).Trim()
            if ($c -and (Test-Path (Join-Path $c "resources\app.asar"))) {
                return (Resolve-Path $c).Path
            }
        }
    }
    $appId = "5185750"
    foreach ($lib in (Get-SteamLibraryFolders $SteamPath)) {
        $steamapps = Join-Path $lib "steamapps"
        $manifest = Join-Path $steamapps "appmanifest_$appId.acf"
        if (Test-Path $manifest) {
            try {
                $txt = Get-Content $manifest -Raw
                $m = [regex]::Match($txt, '"installdir"\s*"([^"]+)"')
                if ($m.Success) {
                    $candidate = Join-Path $lib ("steamapps\common\" + $m.Groups[1].Value)
                    if (Test-Path (Join-Path $candidate "resources\app.asar")) {
                        return (Resolve-Path $candidate).Path
                    }
                }
            } catch {}
        }
        $candidate2 = Join-Path $lib "steamapps\common\Trafficity"
        if (Test-Path (Join-Path $candidate2 "resources\app.asar")) {
            return (Resolve-Path $candidate2).Path
        }
    }
    return $null
}

function Get-SteamExePath([string]$SteamPath) {
    if ($SteamPath) {
        $exe = Join-Path $SteamPath "steam.exe"
        if (Test-Path $exe) { return $exe }
    }
    try {
        $p = Get-ItemProperty -Path "HKCU:\Software\Valve\Steam" -ErrorAction Stop
        if ($p.SteamExe -and (Test-Path $p.SteamExe)) { return $p.SteamExe }
    } catch {}
    return "steam.exe"
}

function Get-BigFileQuickHash([string]$Path) {
    # Fast fingerprint for ~700MB asar files: length + SHA256 of first/mid/last 1MB.
    $fs = [System.IO.File]::OpenRead($Path)
    try {
        $len = $fs.Length
        $size = [int]1MB
        $buf = New-Object byte[] $size
        $sha = [System.Security.Cryptography.SHA256]::Create()
        $ms = New-Object System.IO.MemoryStream
        $offsets = @([int64]0, [int64][Math]::Max(0, [int64](($len - $size) / 2)), [int64][Math]::Max(0, $len - $size))
        foreach ($off in $offsets) {
            $fs.Seek($off, [System.IO.SeekOrigin]::Begin) | Out-Null
            $read = 0
            while ($read -lt $size) {
                $n = $fs.Read($buf, $read, $size - $read)
                if ($n -le 0) { break }
                $read += $n
            }
            if ($read -gt 0) { $ms.Write($buf, 0, $read) }
        }
        $fs.Seek(0, [System.IO.SeekOrigin]::Begin) | Out-Null
        $hash = ([System.BitConverter]::ToString($sha.ComputeHash($ms.ToArray()))).Replace("-", "")
        return "${len}:$hash"
    } finally {
        $fs.Dispose()
    }
}

function Get-BuildInputStamp {
    param([string]$Workspace, [string]$OrigAsar)
    $relFiles = @(
        "tools\build_modded_asar.py",
        "tools\v233_patch.py",
        "tools\v234_patch.py",
        "tools\v236_patch.py",

        "tools\v237_patch.py",

        "tools\v238_patch.py",

        "tools\v239_patch.py",
        "tools\v240_patch.py",

        "tools\v241_patch.py",
        "tools\v247_patch.py",
        "tools\v2384_patch.py",
        "tools\v2385_pathfix.py",
        "mod\config.json",
        "mod\VERSION"
    )
    $parts = New-Object System.Collections.Generic.List[string]
    foreach ($rf in $relFiles) {
        $fp = Join-Path $Workspace $rf
        if (Test-Path $fp) {
            $h = (Get-FileHash $fp -Algorithm SHA256).Hash
            $parts.Add("$rf=$h")
        }
    }
    if (Test-Path $OrigAsar) {
        $parts.Add("orig=" + (Get-BigFileQuickHash $OrigAsar))
    }
    $joined = ($parts -join "|")
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($joined)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    return ([System.BitConverter]::ToString($sha.ComputeHash($bytes))).Replace("-", "")
}

function Invoke-PythonBuildAsar {
    param([string]$ScriptPath, [string]$Orig, [string]$OutTmp, [string]$Cfg, [string]$BuildLog)
    # IMPORTANT: PowerShell functions return everything written to the output
    # stream. Capture native stdout/stderr into a variable so ONLY our status
    # string ("OK"/"FAILED"/"NO_PYTHON") is returned, and log output to a file.
    $oldEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $py = Get-Command python -ErrorAction SilentlyContinue
    $out = ""
    $code = 0
    if ($py) {
        $out = & $py.Source $ScriptPath $Orig $OutTmp $Cfg 2>&1 | Out-String
        $code = $LASTEXITCODE
    } else {
        $pyl = Get-Command py -ErrorAction SilentlyContinue
        if ($pyl) {
            $out = & $pyl.Source -3 $ScriptPath $Orig $OutTmp $Cfg 2>&1 | Out-String
            $code = $LASTEXITCODE
        } else {
            $ErrorActionPreference = $oldEap
            return "NO_PYTHON"
        }
    }
    $ErrorActionPreference = $oldEap
    try {
        if ($BuildLog) { Set-Content -Path $BuildLog -Value $out -Encoding UTF8 }
    } catch {}
    if ($code -eq 0) { return "OK" }
    Write-Host "----- Python build output (last lines) -----" -ForegroundColor Yellow
    ($out -split "`r?`n") | Select-Object -Last 25 | ForEach-Object { Write-Host $_ }
    Write-Host "--------------------------------------------" -ForegroundColor Yellow
    return "FAILED"
}
function Install-TrafficityMod {
    param(
        [string]$GameDir,
        [string]$Workspace,
        [switch]$Force,
        [switch]$RefreshOriginal
    )
    $resDir = Join-Path $GameDir "resources"
    $orig = Join-Path $resDir "app.asar.original"
    $modded = Join-Path $resDir "app.asar.modded"
    $active = Join-Path $resDir "app.asar"
    $pyScript = Join-Path $Workspace "tools\build_modded_asar.py"
    $cfg = Join-Path $Workspace "mod\config.json"
    if (-not (Test-Path $pyScript)) { throw "Missing build script: $pyScript" }
    if (-not (Test-Path $cfg)) { throw "Missing config: $cfg" }

    # 1. Pristine original handling (also handles interrupted previous launches).
    if (-not (Test-Path $active)) { throw "Game app.asar not found: $active" }
    if (-not (Test-Path $orig)) {
        Copy-Item $active $orig -Force
        Write-Host "已备份原版 app.asar.original" -ForegroundColor Yellow
    } elseif (Test-Path $modded) {
        $hAct = (Get-BigFileQuickHash $active)
        $hOrig = (Get-BigFileQuickHash $orig)
        $hMod = (Get-BigFileQuickHash $modded)
        if ($RefreshOriginal) { Copy-Item $active $orig -Force; $Force = $true; Write-Host "已按显式要求刷新原版基准 app.asar.original。" -ForegroundColor Yellow }
        elseif ($hAct -ne $hOrig -and $hAct -ne $hMod) {
            # Never auto-overwrite pristine backup from an unrecognized active file.
            Write-Host "注意：当前 app.asar 既不是原版基准也不是当前 modded 构建，已忽略，不会污染原版备份（如需按 Steam 更新刷新原版请显式加 -RefreshOriginal）。" -ForegroundColor DarkYellow
        }
    }

    # 2. External mod files -> game resources\mod (only safe when game is closed).
    $modTarget = Join-Path $resDir "mod"
    New-Item -ItemType Directory -Force $modTarget | Out-Null
    New-Item -ItemType Directory -Force (Join-Path $modTarget "logs") | Out-Null
    New-Item -ItemType Directory -Force (Join-Path $modTarget "backups") | Out-Null
    foreach ($mf in @("main-mod.js", "renderer-mod.js", "config.json", "config.minimal.json", "VERSION")) {
        $src = Join-Path $Workspace ("mod\" + $mf)
        if (Test-Path $src) { Copy-Item $src (Join-Path $modTarget $mf) -Force }
    }
    Write-Host "外部模组文件已同步 -> $modTarget" -ForegroundColor Green

    # 3. Build modded asar when inputs changed.
    $stampPath = Join-Path $modTarget "build-stamp.txt"
    $curStamp = Get-BuildInputStamp -Workspace $Workspace -OrigAsar $orig
    $needBuild = $Force -or (-not (Test-Path $modded)) -or (-not (Test-Path $stampPath)) -or ((Get-Content $stampPath -Raw).Trim() -ne $curStamp)
    if ($needBuild) {
        Write-Host "正在从原版构建优化版 app.asar（仅首次或源码更新时执行）..." -ForegroundColor Cyan
        $outTmp = $modded + ".building.tmp"
        if (Test-Path $outTmp) { Remove-Item $outTmp -Force -ErrorAction SilentlyContinue }
        $buildLogPath = Join-Path $modTarget "logs\build-last.log"; $res = Invoke-PythonBuildAsar -ScriptPath $pyScript -Orig $orig -OutTmp $outTmp -Cfg $cfg -BuildLog $buildLogPath
        if ($res -ne "OK") {
            if (Test-Path $outTmp) { Remove-Item $outTmp -Force -ErrorAction SilentlyContinue }
            if ($res -eq "NO_PYTHON" -and (Test-Path $modded)) {
                Write-Host "警告：未找到 Python，沿用已存在的 app.asar.modded。" -ForegroundColor Yellow
            } elseif ($res -eq "NO_PYTHON") {
                throw "构建需要 Python 3。请安装 Python（https://www.python.org/downloads/ ，安装时勾选 Add to PATH）后重试。"
            } else {
                throw "模组构建失败（Python 脚本报错）。原版 app.asar 未受影响，请先解决上面的报错再启动。"
            }
        } else {
            Move-Item $outTmp $modded -Force
            Set-Content $stampPath -Value $curStamp -Encoding ASCII -NoNewline
            Write-Host "app.asar.modded 构建完成。" -ForegroundColor Green
        }
    } else {
        Write-Host "优化版 app.asar 已是最新，无需重新构建。" -ForegroundColor Green
    }
}
