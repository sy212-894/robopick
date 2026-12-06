# 직원 전용 도구 입구를 켠다 (8-3). 도구가 있는 직원만: 리서처 8811, 분석가 8812, 검수자 8813. 총괄(8814)은 도구가 없어 켜지 않는다.
# 사용: curation-agent 폴더에서  powershell -ExecutionPolicy Bypass -File scripts\start_employees.ps1
$Repo = Split-Path $PSScriptRoot -Parent
function Test-Port([int]$Port) {
    $c = New-Object Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $Port); return $true } catch { return $false } finally { $c.Close() }
}
$roles = @{ researcher = 8811; analyst = 8812; reviewer = 8813 }
foreach ($r in $roles.Keys) {
    if (Test-Port $roles[$r]) { Write-Host "$r 이미 켜져 있음"; continue }
    $cmd = "`$Host.UI.RawUI.WindowTitle='직원 입구 $r'; Set-Location '$Repo'; `$env:PYTHONIOENCODING='utf-8'; conda run --no-capture-output -n curation python -m curation_tools.employee_server --role $r"
    Start-Process powershell -ArgumentList '-NoExit', '-Command', $cmd -WindowStyle Minimized
    Write-Host "$r 시작 ($($roles[$r]))"
}

# 깨우기 유실 복구 감시 (8-5 안정화). 이미 떠 있으면 중복 실행하지 않는다.
if (-not (Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*paperclip.watchdog*' })) {
    $cmd = "`$Host.UI.RawUI.WindowTitle='Paperclip 감시'; Set-Location '$Repo'; `$env:PYTHONIOENCODING='utf-8'; conda run --no-capture-output -n curation python -m paperclip.watchdog --loop"
    Start-Process powershell -ArgumentList '-NoExit', '-Command', $cmd -WindowStyle Minimized
    Write-Host "감시 시작"
}
