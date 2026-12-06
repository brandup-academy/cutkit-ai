# CutKit installer for Windows (PowerShell).
#   irm https://raw.githubusercontent.com/brandup-academy/cutkit-ai/main/install.ps1 | iex
# Installs (or updates) CutKit as a skill for Claude Code, Codex, or both, installs its Python
# packages (ffmpeg comes with them; automatic subtitles use Whisper speech recognition through
# faster-whisper, a separate MIT-licensed project), and runs the self-test.
# With nothing set it installs for every agent it finds on this computer: Claude Code (.claude\skills\cutkit-ai)
# and Codex (.agents\skills\cutkit-ai). If it finds neither, it installs for Claude Code.
#   $env:CUTKIT_AGENT = "claude" | "codex" | "both"   choose the agent yourself
#   $env:CUTKIT_DIR = "D:\tools\cutkit-ai"     install into this one folder instead
#   $env:CUTKIT_SUBTITLES = "0"                leave out automatic subtitles and the voice check (faster-whisper; its speech
#                                              model, about 0.5 GB, downloads the first time subtitles are used, not during install)
#   $env:CUTKIT_ZIP = "1"                      download a zip even if git is installed;  $env:CUTKIT_SKIP_TEST = "1"  skip the self-test
#   $env:CUTKIT_VIDEO = "0"                    skip the HyperFrames setup (Reels, poster covers, motion titles). By default it runs
#                                              scripts\setup_video.py --install: Node.js 22 from nodejs.org into
#                                              %LOCALAPPDATA%\cutkit\node if there is none, FFmpeg through winget, and HyperFrames
# Running it again updates CutKit (git or zip install); your rules\my-preferences.md is never touched.
# Problems stop the installer with a red message; they never close the PowerShell window.
& {
    $ErrorActionPreference = "Stop"
    $Repo = "https://github.com/brandup-academy/cutkit-ai"
    $Targets = @{
        claude = @{ Name = "Claude Code"; Dir = (Join-Path $env:USERPROFILE ".claude\skills\cutkit-ai") }
        codex  = @{ Name = "Codex";       Dir = (Join-Path $env:USERPROFILE ".agents\skills\cutkit-ai") }
    }
    $hasClaude = (Test-Path (Join-Path $env:USERPROFILE ".claude")) -or [bool](Get-Command claude -ErrorAction SilentlyContinue)
    $hasCodex  = (Test-Path (Join-Path $env:USERPROFILE ".codex"))  -or [bool](Get-Command codex  -ErrorAction SilentlyContinue)
    $Agents = @()
    if ($env:CUTKIT_DIR) {
        $Targets["custom"] = @{ Name = "your AI assistant"; Dir = $env:CUTKIT_DIR }
        $Agents = @("custom")
    } elseif (-not $env:CUTKIT_AGENT -or $env:CUTKIT_AGENT -ceq "auto") {
        if ($hasClaude) { $Agents += "claude" }
        if ($hasCodex)  { $Agents += "codex" }
        if ($Agents.Count -eq 0) { $Agents = @("claude") }
    } elseif ($env:CUTKIT_AGENT -ceq "claude") { $Agents = @("claude")
    } elseif ($env:CUTKIT_AGENT -ceq "codex")  { $Agents = @("codex")
    } elseif ($env:CUTKIT_AGENT -ceq "both")   { $Agents = @("claude", "codex")
    } else { throw "CUTKIT_AGENT must be claude, codex or both." }

    # Find Python 3.9+. The "python" that Windows ships is often only a shortcut to the Microsoft Store, so every
    # candidate is actually run, and anything it prints or any error it raises just means "not this one".
    # "python" comes first: it is the one an AI assistant will run later, so the packages must go there. "py -3"
    # picks the newest Python on the computer, which can be too new for the speech recognition packages.
    $Py = $null
    foreach ($cand in @(@("python"), @("py", "-3"), @("python3"))) {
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
    Write-Host ("Using " + (& $PyExe @PyPre --version))

    $Pkgs = @("pillow", "numpy", "imageio-ffmpeg")

    # Download main as a zip and copy it into $Dest; files CutKit does not ship (your preferences, .venv) are kept.
    function Get-CutKitZip($Dest) {
        $tmp = Join-Path $env:TEMP ("cutkit_" + [guid]::NewGuid())
        New-Item -ItemType Directory -Path $tmp | Out-Null
        Invoke-WebRequest "$Repo/archive/refs/heads/main.zip" -OutFile (Join-Path $tmp "cutkit.zip") -UseBasicParsing
        Expand-Archive (Join-Path $tmp "cutkit.zip") -DestinationPath $tmp
        New-Item -ItemType Directory -Force -Path $Dest | Out-Null
        Copy-Item -Path (Join-Path $tmp "cutkit-ai-main\*") -Destination $Dest -Recurse -Force
        Remove-Item -Recurse -Force $tmp
    }

    $First = $null; $Names = @()
    foreach ($agent in $Agents) {
        $Dest = $Targets[$agent].Dir; $Name = $Targets[$agent].Name
        $skill = Join-Path $Dest "SKILL.md"
        $isCutKit = (Test-Path $skill) -and (Select-String -Path $skill -Pattern "^name: cutkit-ai" -Quiet)
        New-Item -ItemType Directory -Force -Path (Split-Path $Dest) | Out-Null
        if ($isCutKit -and (Test-Path (Join-Path $Dest ".git"))) {
            Write-Host "Updating CutKit in $Dest"
            git -C $Dest pull --ff-only
            if ($LASTEXITCODE -ne 0) { throw "git could not update $Dest (see the message above)." }
        } elseif ($isCutKit) {
            Write-Host "Updating CutKit in $Dest (zip download)"
            Get-CutKitZip $Dest
        } elseif (Test-Path $Dest) {
            throw "$Dest already exists and is not a CutKit download. Move it away, or set CUTKIT_DIR to install somewhere else."
        } elseif ((Get-Command git -ErrorAction SilentlyContinue) -and $env:CUTKIT_ZIP -ne "1") {
            Write-Host "Downloading CutKit to $Dest"
            git clone --depth 1 --quiet "$Repo.git" $Dest
            if ($LASTEXITCODE -ne 0) { throw "git could not download CutKit (see the message above)." }
        } else {
            Write-Host "Downloading CutKit (zip) to $Dest"
            Get-CutKitZip $Dest
        }
        if (-not $First) { $First = $Dest }
        $Names += $Name
        Write-Host "CutKit is installed for $Name in $Dest"
    }

    Write-Host ("Installing Python packages: " + ($Pkgs -join " "))
    & $PyExe @PyPre -m pip install --user --quiet --disable-pip-version-check @Pkgs
    if ($LASTEXITCODE -ne 0) { throw "pip could not install the packages (see the message above)." }

    # Subtitles are an extra: if this Python cannot take them, CutKit still installs and says so.
    $SubsNote = $null
    if ($env:CUTKIT_SUBTITLES -ne "0") {
        Write-Host "Installing automatic subtitles (Whisper speech recognition, through faster-whisper)"
        # pip explains a failure on stderr; keep its last lines so the reason can be shown.
        $pipOut = @(); $pipCode = 1
        try {
            $ErrorActionPreference = "Continue"
            $pipOut = & $PyExe @PyPre -m pip install --user --quiet --disable-pip-version-check faster-whisper 2>&1
            $pipCode = $LASTEXITCODE
        } catch { $pipOut = @("$_") } finally { $ErrorActionPreference = "Stop" }
        if ($pipCode -eq 0) {
            $SubsNote = "Automatic subtitles are installed (Whisper speech recognition, through faster-whisper). The speech model, about 0.5 GB, downloads the first time you ask for subtitles."
        } else {
            $why = (@($pipOut | ForEach-Object { "$_".Trim() } | Where-Object { $_ }) | Select-Object -Last 2) -join " "
            $SubsNote = "Automatic subtitles could not be installed on this Python (very new Python versions often cannot take them yet). Everything else works; to try again later:  pip install faster-whisper"
            if ($why) { $SubsNote += "`npip said: $why" }
            $global:LASTEXITCODE = 0
        }
    }

    $VideoNote = $null
    if ($env:CUTKIT_VIDEO -ne "0") {
        Write-Host "Setting up HyperFrames for Reels, poster covers and motion titles..."
        try {
            $ErrorActionPreference = "Continue"
            & $PyExe @PyPre (Join-Path $First "scripts\setup_video.py") --install
            if ($LASTEXITCODE -ne 0) { $VideoNote = "Reels and poster covers still need the step shown above (see the HyperFrames lines). Everything else works now." }
        } catch { $VideoNote = "The HyperFrames setup did not finish: $_" } finally { $ErrorActionPreference = "Stop"; $global:LASTEXITCODE = 0 }
    }

    if ($env:CUTKIT_SKIP_TEST -eq "1") { if ($SubsNote) { Write-Host $SubsNote }; Write-Host "Self-test skipped."; return }
    Write-Host "Running the self-test (about two minutes)..."
    & $PyExe @PyPre (Join-Path $First "scripts\selftest.py")
    if ($LASTEXITCODE -ne 0) { throw "The self-test reported a FAIL line above. CutKit is installed, but check that line before using it." }
    Write-Host ""
    Write-Host ("CutKit is ready for " + ($Names -join " and ") + ".")
    if ($SubsNote) { Write-Host $SubsNote }
    if ($VideoNote) { Write-Host $VideoNote }
    Write-Host 'Open a new chat (in Codex, type $cutkit-ai first) and describe the ad you want, for example: Make a 15-second ad for my cold brew coffee.'
}
