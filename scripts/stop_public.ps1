# 공개 시범을 끈다: Cloudflare 임시 주소와 공개용 중계 서버(8901). 로컬 시연(8900 등)은 그대로 둔다
# 사용: powershell -ExecutionPolicy Bypass -File scripts\stop_public.ps1
Get-Process cloudflared -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.Id -Force; Write-Host "임시 주소 끔 (PID $($_.Id))" }
$pids = netstat -ano | Select-String '127\.0\.0\.1:8901\s+\S+\s+LISTENING\s+(\d+)' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Sort-Object -Unique
if (-not $pids) { Write-Host '8901 꺼져 있음' }
foreach ($p in $pids) { Stop-Process -Id $p -Force; Write-Host "8901 끔 (PID $p)" }
