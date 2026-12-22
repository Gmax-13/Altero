<#
.SYNOPSIS
  Sets up Altero on Windows: Python environment, face models, voice engine,
  and a desktop shortcut.

.DESCRIPTION
  Run from the repository folder:   powershell -ExecutionPolicy Bypass -File .\setup.ps1
  Re-running is safe; finished steps are skipped.

  Needs: Python 3.11-3.14, the Microsoft C++ Build Tools (insightface is
  compiled on install), ffmpeg on PATH (for video files), and for call/stream
  output OBS Studio (virtual camera) and a virtual audio cable.
#>
[CmdletBinding()]
param(
    [switch]$Cpu,           # skip the NVIDIA CUDA packages
    [switch]$NoShortcut
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

$VcclientVersion = "3.0.2"
$VcclientZip = "vcclient-$VcclientVersion-windows-x86_64.zip"
$VcclientUrl = "https://github.com/w-okada/voice-changer/releases/download/v.$VcclientVersion/$VcclientZip"
$VcclientSha256 = "8ddcc30788d26bc35260695142e7b358c37e2785895f7d719b609cae305267d6"
$FaceModels = @{
    "inswapper_128_fp16.onnx" = "https://huggingface.co/hacksider/deep-live-cam/resolve/main/inswapper_128_fp16.onnx"
    "gfpgan-1024.onnx"        = "https://huggingface.co/hacksider/deep-live-cam/resolve/main/gfpgan-1024.onnx"
}

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Magenta }
function Ok($text)   { Write-Host "    $text" -ForegroundColor Green }
function Warn($text) { Write-Host "    $text" -ForegroundColor Yellow }

function Get-File($url, $dest) {
    $tmp = "$dest.part"
    for ($i = 1; $i -le 5; $i++) {
        try {
            & curl.exe -L --fail -s --retry 5 --retry-all-errors -C - -o $tmp $url
            if ($LASTEXITCODE -eq 0) { Move-Item -Force $tmp $dest; return }
        } catch { }
        Warn "Download interrupted (attempt $i), resuming..."
        Start-Sleep -Seconds 3
    }
    throw "Could not download $url"
}

# ---------------------------------------------------------------- python
Step "Python environment"
$py = $null
foreach ($v in "3.12", "3.13", "3.14", "3.11") {
    & py "-$v" -c "import sys" 2>$null
    if ($LASTEXITCODE -eq 0) { $py = $v; break }
}
if (-not $py) { throw "Python 3.11-3.14 not found. Install Python 3.12 from python.org, then re-run." }
if (-not (Test-Path "venv\Scripts\python.exe")) {
    & py "-$py" -m venv venv
    Ok "Created venv with Python $py"
} else { Ok "venv exists" }
$Python = Join-Path $Root "venv\Scripts\python.exe"
& $Python -m pip install --quiet --upgrade pip setuptools wheel

$hasNvidia = [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
if ($hasNvidia -and -not $Cpu) {
    Step "NVIDIA CUDA packages (PyTorch + ONNX Runtime GPU, ~3 GB on first install)"
    & $Python -m pip install -r face\requirements-cuda.txt
    if ($LASTEXITCODE -ne 0) { throw "Installing the CUDA packages failed." }
}

Step "Altero requirements"
& $Python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    Warn "If the error mentions 'Microsoft Visual C++ 14.0', install the C++ Build Tools:"
    Warn "  winget install Microsoft.VisualStudio.2022.BuildTools --override `"--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended`""
    throw "Installing requirements failed."
}
Ok "Python packages installed"

# ---------------------------------------------------------------- face models
Step "Face models"
New-Item -ItemType Directory -Force "face\models" | Out-Null
foreach ($name in $FaceModels.Keys) {
    $dest = Join-Path "face\models" $name
    if (Test-Path $dest) { Ok "$name present"; continue }
    Write-Host "    downloading $name..."
    Get-File $FaceModels[$name] $dest
    Ok "$name downloaded"
}

# ---------------------------------------------------------------- voice engine
Step "Voice engine (VCClient $VcclientVersion)"
$vcDir = "voice\vcclient"
if (Test-Path "$vcDir\vcclient-server.exe") {
    Ok "VCClient present"
} else {
    $tmpDir = Join-Path $env:TEMP "altero-vcclient-$VcclientVersion"
    New-Item -ItemType Directory -Force $tmpDir | Out-Null
    $zip = Join-Path $tmpDir $VcclientZip
    if (-not (Test-Path $zip)) { Get-File $VcclientUrl $zip }
    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
    if ($hash -ne $VcclientSha256) {
        Remove-Item $zip -Force
        throw "VCClient download failed its checksum ($hash). Run setup again."
    }
    $extract = Join-Path $tmpDir "x"
    if (Test-Path $extract) { Remove-Item -Recurse -Force $extract }
    Expand-Archive $zip $extract
    New-Item -ItemType Directory -Force "voice" | Out-Null
    Move-Item (Join-Path $extract "vcclient-$VcclientVersion-windows-x86_64") $vcDir
    Ok "VCClient installed (checksum verified)"
}

# ---------------------------------------------------------------- checks
Step "Checks"
if ((Get-Command ffmpeg -ErrorAction SilentlyContinue) -and (Get-Command ffprobe -ErrorAction SilentlyContinue)) { Ok "ffmpeg found" }
else { Warn "ffmpeg not found (needed for video files):  winget install Gyan.FFmpeg" }
if (Test-Path "$env:ProgramFiles\obs-studio\data\obs-plugins\win-dshow\obs-virtualcam-module64.dll") { Ok "OBS Virtual Camera found" }
else { Warn "OBS Studio not found (needed to send video to other apps):  winget install OBSProject.OBSStudio" }
$cable = Get-PnpDevice -Class AudioEndpoint -Status OK -ErrorAction SilentlyContinue | Where-Object { $_.FriendlyName -match "CABLE|VoiceMeeter" }
if ($cable) { Ok "Virtual audio cable found" }
else { Warn "No virtual audio cable (needed to send the voice to other apps): https://vb-audio.com/Cable/" }

# ---------------------------------------------------------------- shortcut
if (-not $NoShortcut) {
    Step "Desktop shortcut"
    & $Python -m altero.ui.export_icon | Out-Null
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Altero.lnk"))
    $lnk.TargetPath = Join-Path $Root "venv\Scripts\pythonw.exe"
    $lnk.Arguments = "`"$(Join-Path $Root 'main.py')`""
    $lnk.WorkingDirectory = $Root
    $icon = Join-Path $Root "altero\assets\altero.ico"
    if (Test-Path $icon) { $lnk.IconLocation = $icon }
    $lnk.Description = "Altero - live face and voice"
    $lnk.Save()
    Ok "Created Altero shortcut on the desktop"
}

Write-Host "`nAltero is ready. Start it with Altero.bat or the desktop shortcut." -ForegroundColor Cyan
