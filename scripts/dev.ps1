# Two-process developer mode: FastAPI :8765 + Vite HMR :5173
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$env:PYTHONPATH = Join-Path $root 'services\engine'
$env:PYTHONUTF8 = '1'
$py = Join-Path $root '.venv\Scripts\python.exe'
$backend = Start-Process -FilePath $py -ArgumentList @('-m','jianxia','--no-browser','--port','8765') -WorkingDirectory $root -PassThru -WindowStyle Hidden
Write-Host "Engine PID $($backend.Id) started at http://127.0.0.1:8765"
try {
    npm run dev:web
} finally {
    if (-not $backend.HasExited) { Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue }
}
