# 공개 시범: 공개 모드 중계 서버(8901)와 Cloudflare 임시 주소를 켠다 (10단계 C7, specs/10_deploy)
# 사용: powershell -ExecutionPolicy Bypass -File scripts\start_public.ps1
#   접속 코드는 시작할 때 물어본다 (화면에 안 보이고 파일·로그에 안 남는다). 환경 변수 ROBOPICK_ACCESS_CODE가 있으면 그것을 쓴다.
#   Dify, 도구 서버, 보통 중계 서버(8900)는 먼저 scripts\start.ps1로 켜 두어야 한다. 이 스크립트는 그것들을 밖에 열지 않는다.
#   끄기는 scripts\stop_public.ps1
$ErrorActionPreference = 'Stop'
$Repo = Split-Path $PSScriptRoot -Parent
$Cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $Cf) { throw 'cloudflared가 없습니다. 설치 방법은 specs/10_deploy/plan.md의 "사용자 몫"을 보세요' }

function Test-Port([int]$Port) {
    $c = New-Object Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $Port); return $true } catch { return $false } finally { $c.Close() }
}
if (-not (Test-Port 8800)) { throw '도구 서버(8800)가 꺼져 있습니다. 먼저 scripts\start.ps1' }
if (Test-Port 8901) { throw '공개용 중계 서버(8901)가 이미 켜져 있습니다. 먼저 scripts\stop_public.ps1' }

$code = $env:ROBOPICK_ACCESS_CODE
if (-not $code) {
    $sec = Read-Host '접속 코드 (8자 이상, 화면에 안 보임)' -AsSecureString
    $code = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
if ($code.Length -lt 8) { throw '접속 코드는 8자 이상이어야 합니다' }

# 공개용 중계 서버: 환경 변수는 이 새 창에만 적용된다
$env:ROBOPICK_PUBLIC = '1'; $env:ROBOPICK_ACCESS_CODE = $code; $env:WEBAPI_PORT = '8901'
$cmd = "`$Host.UI.RawUI.WindowTitle='공개 중계 서버 8901'; Set-Location '$Repo'; `$env:PYTHONIOENCODING='utf-8'; Remove-Item Env:TZ -ErrorAction SilentlyContinue; conda run --no-capture-output -n curation python -m webapi"
Start-Process powershell -ArgumentList '-NoExit', '-Command', $cmd -WindowStyle Minimized
Remove-Item Env:ROBOPICK_ACCESS_CODE
for ($i = 0; $i -lt 30 -and -not (Test-Port 8901); $i++) { Start-Sleep 2 }
if (-not (Test-Port 8901)) { throw '공개용 중계 서버가 30초 안에 켜지지 않았습니다' }

# 코드 없이는 막혀 있는지 바로 확인한다
$status = try { (Invoke-WebRequest 'http://127.0.0.1:8901/api/support' -UseBasicParsing).StatusCode } catch { $_.Exception.Response.StatusCode.value__ }
if ($status -ne 401) { throw "코드 없는 요청이 401이 아니라 $status 입니다. 공개하지 않습니다" }
Write-Host '      코드 없는 요청은 401로 막힘' -ForegroundColor Green

# Cloudflare 임시 주소 (계정 없음). 주소는 켤 때마다 바뀐다
$log = 'C:\curation-data\logs\cloudflared.log'
Remove-Item $log -ErrorAction SilentlyContinue
Start-Process $Cf -ArgumentList 'tunnel', '--no-autoupdate', '--url', 'http://127.0.0.1:8901', '--logfile', $log -WindowStyle Minimized
$url = $null
for ($i = 0; $i -lt 30 -and -not $url; $i++) {
    Start-Sleep 2
    if (Test-Path $log) { $m = Select-String -Path $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1; if ($m) { $url = $m.Matches[0].Value } }
}
if (-not $url) { throw '임시 주소를 30초 안에 받지 못했습니다. 로그: ' + $log }
Write-Host "공개 주소: $url" -ForegroundColor Green
Write-Host '접속 코드를 아는 사람만 쓸 수 있습니다. 발표가 끝나면 scripts\stop_public.ps1'
