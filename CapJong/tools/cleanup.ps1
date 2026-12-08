param(
    [switch]$DryRun,
    [switch]$ProjectOnly,
    [int]$KeepCaptureDays = 7
)

$ErrorActionPreference = 'Continue'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DataRoot = 'D:\CapJongData'

function Write-Section($title) {
    Write-Output ''
    Write-Output "=== $title ==="
}

$targets = @()
$freed = [long]0

Write-Section 'Python 缓存与临时文件'
$cacheDirs = @(
    (Join-Path $ProjectRoot '__pycache__'),
    (Join-Path $ProjectRoot 'venv'),
    (Join-Path $ProjectRoot '.pytest_cache')
)
Get-ChildItem -Path $ProjectRoot -Directory -Recurse -Filter '__pycache__' -ErrorAction SilentlyContinue |
    ForEach-Object { $cacheDirs += $_.FullName }
Get-ChildItem -Path $ProjectRoot -File -Recurse -Include '*.pyc', '*.pyo' -ErrorAction SilentlyContinue |
    ForEach-Object { $targets += [pscustomobject]@{ FullName = $_.FullName; Length = [long]$_.Length; IsDir = $false } }

Write-Section '构建产物'
Get-ChildItem -Path $ProjectRoot -Directory -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -in @('build', 'dist', '.pytest_cache', '.mypy_cache', 'target', '__pycache__') } |
    ForEach-Object {
        $size = (Get-ChildItem $_.FullName -File -Recurse -ErrorAction SilentlyContinue |
                 Measure-Object -Property Length -Sum).Sum
        $targets += [pscustomobject]@{ FullName = $_.FullName; Length = [long]$size; IsDir = $true }
    }

Write-Section '运行时帧缓存'
if ((-not $ProjectOnly) -and (Test-Path (Join-Path $DataRoot 'captures'))) {
    $cutoff = (Get-Date).AddDays(-$KeepCaptureDays)
    # D-157：浏览器 profile 目录**必须排除**。
    #   `edgeprofile` 里是**预载缓存**（Service Worker CacheStorage，~1.5 GB），
    #   里面的文件时间戳沿用 donor 的旧时间（copy2 保留 mtime），
    #   若按「超过 N 天」清理，会把整个预载缓存删光 —— 而重建它很贵。
    $keepDirs = @(
        (Join-Path $DataRoot 'captures\edgeprofile'),
        (Join-Path $DataRoot 'captures\edgeprof2')
    )
    Get-ChildItem (Join-Path $DataRoot 'captures') -File -Recurse -ErrorAction SilentlyContinue |
        Where-Object {
            $p = $_.FullName
            $excluded = $false
            foreach ($k in $keepDirs) {
                if ($p.StartsWith($k, [System.StringComparison]::OrdinalIgnoreCase)) {
                    $excluded = $true
                    break
                }
            }
            (-not $excluded) -and ($_.LastWriteTime -lt $cutoff)
        } |
        ForEach-Object { $targets += [pscustomobject]@{ FullName = $_.FullName; Length = [long]$_.Length; IsDir = $false } }
}

Write-Section '训练 checkpoint 保留策略'
$runsDir = Join-Path $DataRoot 'runs'
if ((-not $ProjectOnly) -and (Test-Path $runsDir)) {
    Get-ChildItem $runsDir -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $ckpts = Get-ChildItem $_.FullName -File -Recurse -Include '*.pt', '*.pth', '*.safetensors' -ErrorAction SilentlyContinue |
                 Sort-Object LastWriteTime -Descending
        if ($ckpts.Count -gt 4) {
            $ckpts | Select-Object -Skip 3 | ForEach-Object {
                $targets += [pscustomobject]@{ FullName = $_.FullName; Length = [long]$_.Length; IsDir = $false }
            }
        }
    }
}

Write-Section '计划清理清单'
if ($targets.Count -eq 0) {
    Write-Output '（无待清理项）'
}
else {
    $targets | Sort-Object Length -Descending | Select-Object -First 40 |
        ForEach-Object {
            $mb = [math]::Round($_.Length / 1MB, 2)
            Write-Output ("{0,10} MB  {1}" -f $mb, $_.FullName)
        }
    $freed = ($targets | Measure-Object -Property Length -Sum).Sum
    Write-Output ''
    Write-Output ("合计可释放: {0} MB" -f [math]::Round($freed / 1MB, 2))
}

Write-Section '项目目录体积'
$projSize = (Get-ChildItem $ProjectRoot -File -Recurse -ErrorAction SilentlyContinue |
             Measure-Object -Property Length -Sum).Sum
Write-Output ("{0} = {1} MB（上限 200 MB）" -f $ProjectRoot, [math]::Round($projSize / 1MB, 2))
if ($projSize -gt 200MB) {
    Write-Output '!! 超出上限，需清理或迁移大数据到 D:\CapJongData'
}

if ($DryRun) {
    Write-Output ''
    Write-Output '[DryRun] 未执行任何删除。'
    exit 0
}

Write-Section '执行删除'
$deleted = 0
foreach ($t in $targets) {
    if (Test-Path $t.FullName) {
        Remove-Item $t.FullName -Recurse -Force -ErrorAction SilentlyContinue
        if (-not (Test-Path $t.FullName)) { $deleted++ }
    }
}
Write-Output "已删除 $deleted 项，释放约 $([math]::Round($freed / 1MB, 2)) MB"
