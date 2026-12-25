$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$base = 'http://127.0.0.1:18765'
$work = 'D:\剑侠AI卡点工具\data'
$audioJson = curl.exe -s -F "file=@$work\accept-tone.wav;type=audio/wav" "$base/api/v1/assets/audio?transient=true"
Write-Output "AUDIO=$audioJson"
$audio = $audioJson | ConvertFrom-Json
$analyzeFile = Join-Path $work 'accept-analyze.json'
(@{ audio_id = $audio.id; mode = 'beat' } | ConvertTo-Json -Compress) | Set-Content -LiteralPath $analyzeFile -Encoding ascii
$analyze = curl.exe -s -H 'Content-Type: application/json' --data-binary "@$analyzeFile" "$base/api/v1/analyze"
Write-Output "ANALYZE=$analyze"
$mediaJson = curl.exe -s -F "files=@$work\accept-frame.png;type=image/png" "$base/api/v1/assets/media?transient=true"
Write-Output "MEDIA=$mediaJson"
$media = $mediaJson | ConvertFrom-Json
$renderFile = Join-Path $work 'accept-render.json'
(@{
  audio_id = $audio.id
  media_ids = @($media.items[0].id)
  mode = 'image'
  aspect = 'landscape'
  fps = 24
  transition = 'fade'
  lut = 'cinema'
  fx_mode = 'off'
  seed = 1
} | ConvertTo-Json -Compress) | Set-Content -LiteralPath $renderFile -Encoding ascii
$jobJson = curl.exe -s -H 'Content-Type: application/json' --data-binary "@$renderFile" "$base/api/v1/render"
Write-Output "RENDER=$jobJson"
$job = $jobJson | ConvertFrom-Json
$view = $null
for ($i = 0; $i -lt 90; $i++) {
  Start-Sleep -Seconds 2
  $view = (curl.exe -s "$base/api/v1/jobs/$($job.id)") | ConvertFrom-Json
  if ($view.status -in @('succeeded', 'failed', 'cancelled')) { break }
}
Write-Output ("RENDER_STATUS=" + $view.status)
Write-Output ("RENDER_ERROR=" + $view.error)
Write-Output ("RENDER_RESULT=" + ($view.result | ConvertTo-Json -Compress))
$vocalFile = Join-Path $work 'accept-vocal.json'
(@{ audio_id = $audio.id; output_format = 'wav' } | ConvertTo-Json -Compress) | Set-Content -LiteralPath $vocalFile -Encoding ascii
$vocalJson = curl.exe -s -H 'Content-Type: application/json' --data-binary "@$vocalFile" "$base/api/v1/vocal/separate"
Write-Output "VOCAL=$vocalJson"
$vocal = $vocalJson | ConvertFrom-Json
$vview = $null
for ($i = 0; $i -lt 120; $i++) {
  Start-Sleep -Seconds 2
  $vview = (curl.exe -s "$base/api/v1/jobs/$($vocal.id)") | ConvertFrom-Json
  if ($vview.status -in @('succeeded', 'failed', 'cancelled')) { break }
}
Write-Output ("VOCAL_STATUS=" + $vview.status)
Write-Output ("VOCAL_ERROR=" + $vview.error)
Write-Output ("VOCAL_RESULT=" + ($vview.result | ConvertTo-Json -Compress))
