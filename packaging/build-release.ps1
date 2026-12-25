$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

Write-Host '=== generate brand keys ==='
node packaging\generate-keys.cjs
if ($LASTEXITCODE -ne 0) { throw 'generate-keys failed' }

Write-Host '=== make installer icon ==='
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\make-ico.ps1
if ($LASTEXITCODE -ne 0) { throw 'make-ico failed' }

Write-Host '=== assemble GPU runtime ==='
node packaging\assemble.cjs
if ($LASTEXITCODE -ne 0) { throw 'assemble failed' }

Write-Host '=== seal runtime ==='
node packaging\seal.cjs
if ($LASTEXITCODE -ne 0) { throw 'seal failed' }

Write-Host '=== compile Inno installer ==='
$outDir = Join-Path $PSScriptRoot 'dist'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$iscc = @(
  $env:JIANXIA_ISCC,
  'C:\Program Files\Inno Setup 7\ISCC.exe',
  'C:\Program Files (x86)\Inno Setup 7\ISCC.exe'
) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (-not $iscc) { throw '找不到 Inno Setup 编译器 ISCC.exe，可设置 JIANXIA_ISCC' }
& $iscc 'packaging\剑侠AI卡点工具安装.iss'
if ($LASTEXITCODE -ne 0) { throw 'ISCC failed' }

Write-Host '=== done ==='
Get-Item (Join-Path $outDir '剑侠AI卡点工具-v1.00-setup.exe') | Select-Object FullName, Length, LastWriteTime
