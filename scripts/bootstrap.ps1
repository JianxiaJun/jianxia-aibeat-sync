$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
Write-Host '=== JIANXIA AI Beat Studio bootstrap (CUDA 12.8 / auto CPU fallback) ===' -ForegroundColor Cyan

if (-not (Test-Path '.venv\Scripts\python.exe')) {
    Write-Host '[1/6] Creating isolated Python 3.11 environment...'
    python -m venv .venv
} else { Write-Host '[1/6] Python environment already exists.' }
$py = Join-Path $root '.venv\Scripts\python.exe'

$hasNvidia = ($env:JIANXIA_FORCE_CPU_INSTALL -ne '1') -and ((Get-Command nvidia-smi -ErrorAction SilentlyContinue) -or (Test-Path 'C:\Windows\System32\nvidia-smi.exe'))
Write-Host '[2/6] Installing PyTorch inference runtime (prefer CUDA for NVIDIA 20/30/40/50 series)...'
& $py -m pip install --upgrade pip --quiet --disable-pip-version-check
if ($hasNvidia) {
    # cu128 includes RTX 50 Blackwell sm_120, RTX 30 sm_86 and runs Ada RTX 40.
    # Runtime auto-detects CUDA; a machine without a working NVIDIA GPU still falls back to CPU.
    & $py -m pip install 'torch==2.7.1+cu128' 'torchaudio==2.7.1+cu128' --index-url https://download.pytorch.org/whl/cu128 --disable-pip-version-check --quiet
    if ($LASTEXITCODE -ne 0) { throw 'PyTorch CUDA runtime installation failed' }
} else {
    Write-Host '      No NVIDIA GPU detected: installing CPU PyTorch.'
    & $py -m pip install 'torch==2.11.0' 'torchaudio==2.11.0' --index-url https://download.pytorch.org/whl/cpu --disable-pip-version-check --quiet
    if ($LASTEXITCODE -ne 0) { throw 'PyTorch CPU installation failed' }
}

Write-Host '[3/6] Installing engine dependencies...'
& $py -m pip install -r requirements.txt --disable-pip-version-check --quiet
if ($LASTEXITCODE -ne 0) { throw 'Python dependencies installation failed' }

Write-Host '[4/6] Fetching/verifying Beat This! final0 neural checkpoint...'
& $py scripts\fetch_models.py
if ($LASTEXITCODE -ne 0) { throw 'Model download failed' }

Write-Host '[5/6] Installing Vue3 frontend dependencies...'
npm install --no-audit --no-fund
if ($LASTEXITCODE -ne 0) { throw 'npm install failed' }
if (-not (Test-Path 'node_modules\electron\dist\electron.exe')) {
    Write-Host '      Fetching Electron desktop runtime binary...'
    if (-not $env:ELECTRON_MIRROR) { $env:ELECTRON_MIRROR = 'https://npmmirror.com/mirrors/electron/' }
    node node_modules\electron\install.js
    if ($LASTEXITCODE -ne 0) { throw 'Electron runtime download failed' }
}

Write-Host '[6/6] Building production SPA...'
npm run build:web
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }

Write-Host 'Ready. Run .\run.ps1 or double-click 启动.bat' -ForegroundColor Green
