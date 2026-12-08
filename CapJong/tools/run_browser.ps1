<#
    CapJong 浏览器端一键启动（**C 方案**，D-152 / D-157）

    用法：
        .\tools\run_browser.ps1
        .\tools\run_browser.ps1 -Width 1600 -Height 900
        .\tools\run_browser.ps1 -NoLaunch    # 浏览器已开，只接助手

    流程：
        1. 启动 Edge（CDP 9222）+ 降 canvas 分辨率
        2. 启动实时助手（收 WS 帧 -> 切牌建议 -> 页面内箭头）

    前置：
        * 首次运行前建议先执行 tools/precache_merge.py（预载资源，
          否则进排位会卡加载界面）
        * 浏览器里需已登录雀魂
#>
param(
    [int]$Width = 1600,
    [int]$Height = 900,
    [int]$CdpPort = 9222,
    [string]$Model = "suphx",
    [string]$ModelPath = "",
    [switch]$NoLaunch,
    [switch]$NoStatus
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = "D:\CapJongData\venv\Scripts\python.exe"

if (-not (Test-Path $Py)) {
    Write-Host "[!] 找不到 venv: $Py" -ForegroundColor Red
    exit 1
}

Write-Host "=== CapJong 浏览器端助手（C 方案）===" -ForegroundColor Cyan
Write-Host "浏览器窗口: ${Width}x${Height}   模型: $Model"

# ---- 1) 浏览器 ----
if (-not $NoLaunch) {
    Write-Host "[1/2] 启动 Edge (CDP :$CdpPort) ..." -ForegroundColor Yellow
    Start-Process -FilePath $Py `
        -ArgumentList @("$Root\tools\browser_launcher.py",
                        "--cdp-port", "$CdpPort",
                        "--width", "$Width", "--height", "$Height",
                        "--url", "https://game.maj-soul.com/1/") `
        -WorkingDirectory $Root -WindowStyle Hidden

    # 等 CDP 端口起来
    $ok = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try {
            $r = Invoke-WebRequest "http://127.0.0.1:$CdpPort/json/version" `
                -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -eq 200) { $ok = $true; break }
        } catch { }
    }
    if (-not $ok) {
        Write-Host "[!] Edge 没起来（CDP :$CdpPort 无响应）" -ForegroundColor Red
        exit 2
    }
    Write-Host "      Edge 就绪" -ForegroundColor DarkGray
}
else {
    Write-Host "[1/2] 复用已有浏览器" -ForegroundColor DarkGray
}

# ---- 2) 助手：同项目只保留一个实例，避免旧浮窗与覆盖层竞争 ----
Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match '^python(w)?\.exe$' -and
    $_.CommandLine -match 'runtime\.browser_assistant' -and
    $_.ExecutablePath -like 'D:\CapJongData\*'
} | ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
$argsList = @("-u", "-m", "runtime.browser_assistant",
              "--cdp-port", "$CdpPort", "--model", $Model)
if ($ModelPath) { $argsList += @("--model-path", $ModelPath) }
if ($NoStatus) { $argsList += "--no-status" }

Write-Host "[2/2] 启动助手（切牌建议 + 页面内箭头）..." -ForegroundColor Yellow
Push-Location $Root
try {
    & $Py @argsList
}
finally {
    Pop-Location
}
