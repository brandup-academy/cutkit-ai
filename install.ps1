# CutKit installer for Windows (PowerShell).
#   irm https://raw.githubusercontent.com/brandup-academy/cutkit-ai/main/install.ps1 | iex
# Installs (or updates) CutKit as a Claude Code skill in %USERPROFILE%\.claude\skills\cutkit-ai, installs its Python
# packages (ffmpeg comes with them), and runs the self-test.
#   $env:CUTKIT_DIR = "D:\tools\cutkit-ai"     install somewhere else
#   $env:CUTKIT_SUBTITLES = "1"                also install automatic subtitles and the voice check (faster-whisper)
# Problems stop the installer with a red message; they never close the PowerShell window.
& {
    $ErrorActionPreference = "Stop"
    $Repo = "https://github.com/brandup-academy/cutkit-ai"
    $Dest = if ($env:CUTKIT_DIR) { $env:CUTKIT_DIR } else { Join-Path $env:USERPROFILE ".claude\skills\cutkit-ai" }

    # Find Python 3.9+. The "python" that Windows ships is often only a shortcut to the Microsoft Store, so every
    # candidate is actually run, and anything it prints or any error it raises just means "not this one".
    $Py = $null
    foreach ($cand in @(@("py", "-3"), @("python"), @("python3"))) {
        if (-not (Get-Command $cand[0] -ErrorAction SilentlyContinue)) { continue }
        $pre = @($cand | Select-Object -Skip 1)
        try {
            $ErrorActionPreference = "Continue"
            $ver = & $cand[0] @pre -c "import sys; print(1 if sys.version_info >= (3, 9) else 0)" 2>$null
            if ($LASTEXITCODE -eq 0 -and "$ver".Trim() -eq "1") { $Py = $cand; break }
        } catch { } finally { $ErrorActionPreference = "Stop" }
    }
    if (-not $Py) {
        throw ("CutKit needs Python 3.9 or newer, and it was not found. Install it from https://www.python.org/downloads/ " +
               "(tick 'Add python.exe to PATH') or run:  winget install Python.Python.3.12  -- then open a new PowerShell window and run this installer again.")
    }
    $PyExe = $Py[0]; $PyPre = @($Py | Select-Object -Skip 1)

    New-Item -ItemType Directory -Force -Path (Split-Path $Dest) | Out-Null
    if (Test-Path (Join-Path $Dest ".git")) {
        Write-Host "Updating CutKit in $Dest"
        git -C $Dest pull --ff-only
        if ($LASTEXITCODE -ne 0) { throw "git could not update $Dest (see the message above)." }
    } elseif (Test-Path $Dest) {
        throw "$Dest already exists and is not a CutKit download. Move it away, or set CUTKIT_DIR to install somewhere else."
    } elseif (Get-Command git -ErrorAction SilentlyContinue) {
        Write-Host "Downloading CutKit to $Dest"
        git clone --depth 1 --quiet "$Repo.git" $Dest
        if ($LASTEXITCODE -ne 0) { throw "git could not download CutKit (see the message above)." }
    } else {
        Write-Host "Downloading CutKit (zip) to $Dest"
        $tmp = Join-Path $env:TEMP ("cutkit_" + [guid]::NewGuid())
        New-Item -ItemType Directory -Path $tmp | Out-Null
        Invoke-WebRequest "$Repo/archive/refs/heads/main.zip" -OutFile (Join-Path $tmp "cutkit.zip") -UseBasicParsing
        Expand-Archive (Join-Path $tmp "cutkit.zip") -DestinationPath $tmp
        Move-Item (Join-Path $tmp "cutkit-ai-main") $Dest
        Remove-Item -Recurse -Force $tmp
    }

    $Pkgs = @("pillow", "numpy", "imageio-ffmpeg")
    if ($env:CUTKIT_SUBTITLES -eq "1") { $Pkgs += "faster-whisper" }
    Write-Host ("Installing Python packages: " + ($Pkgs -join " "))
    & $PyExe @PyPre -m pip install --user --quiet --disable-pip-version-check @Pkgs
    if ($LASTEXITCODE -ne 0) { throw "pip could not install the packages (see the message above)." }

    Write-Host "Running the self-test (about two minutes)..."
    & $PyExe @PyPre (Join-Path $Dest "scripts\selftest.py")
    if ($LASTEXITCODE -ne 0) { throw "The self-test reported a FAIL line above. CutKit is installed in $Dest, but check that line before using it." }
    Write-Host ""
    Write-Host "CutKit is installed in $Dest."
    Write-Host "Open Claude Code and describe the ad you want, for example: Make a 15-second ad for my cold brew coffee."
}
