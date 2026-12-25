param(
    [switch]$NoBrowser,
    [int]$Port = 8765
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    Write-Host 'First run: missing .venv. Run .\scripts\bootstrap.ps1 first.' -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path 'apps\web\dist\index.html')) {
    Write-Host 'Building Vue3 interface...' -ForegroundColor Cyan
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    npm run build:web
    $buildCode = $LASTEXITCODE
    $ErrorActionPreference = $previous
    if ($buildCode -ne 0) { exit $buildCode }
}
$env:PYTHONPATH = Join-Path $root 'services\engine'
$env:PYTHONUTF8 = '1'
$argsList = @('-m', 'jianxia', '--port', "$Port")
if ($NoBrowser) { $argsList += '--no-browser' }
# Start-Process avoids Windows PowerShell treating uvicorn's normal stderr logs as terminating errors.
$engine = Start-Process -FilePath $py -ArgumentList $argsList -WorkingDirectory $root -NoNewWindow -PassThru -Wait
exit $engine.ExitCode
