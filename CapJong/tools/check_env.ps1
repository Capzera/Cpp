param([switch]$Verbose)

$ErrorActionPreference = 'Continue'
$ok = $true
function Result($name, $status, $detail) {
    $mark = switch ($status) { 'PASS' { '[ OK ]' } 'WARN' { '[WARN]' } 'FAIL' { '[FAIL]' } }
    $script:ok = $script:ok -and ($status -ne 'FAIL')
    Write-Output ("{0} {1,-28} {2}" -f $mark, $name, $detail)
}

Write-Output '=== CapJong 环境自检 ==='
Write-Output ''

# --- GPU ---
Result 'NVIDIA GPU' 'PASS' (& nvidia-smi --query-gpu=name --format=csv,noheader 2>$null)

$smi = & nvidia-smi --query-gpu=name,memory.total,memory.used,compute_cap --format=csv,noheader 2>$null
if ($smi) {
    $parts = $smi -split ','
    $totalMB = [int]($parts[1] -replace '[^0-9]', '')
    $usedMB = [int]($parts[2] -replace '[^0-9]', '')
    $cap = $parts[3].Trim()
    $capNum = [double]$cap
    Result 'GPU 显存' 'WARN' ("总 {0} MB / 已用 {1} MB / 可用 {2} MB / SM {3}" -f $totalMB, $usedMB, ($totalMB - $usedMB), $cap)
    if ($capNum -lt 7.5) {
        Result 'GPU 架构' 'FAIL' "SM $cap 低于 7.5，torch 需 cu118+；RTX 5080 应为 12.0"
    }
    elseif ($capNum -ge 9.0) {
        Result 'GPU 架构' 'PASS' "SM $cap (Blackwell) —— 必须用 cu128 及以上的 torch"
    }
    else {
        Result 'GPU 架构' 'PASS' "SM $cap"
    }
}

# --- Python ---
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
    $v = & python --version 2>&1
    Result '系统 Python' 'WARN' "$v (建议用独立 3.12 venv)"
}

$venvPy = 'D:\CapJongData\venv\Scripts\python.exe'
if (Test-Path $venvPy) {
    $v = & $venvPy --version 2>&1
    Result '项目 venv' 'PASS' "$v @ $venvPy"
    $torchInfo = & $venvPy -c "import torch;print(torch.__version__, torch.version.cuda, torch.cuda.is_available())" 2>&1
    if ($torchInfo -match 'True') {
        Result 'PyTorch CUDA' 'PASS' "$torchInfo"
        $sm = & $venvPy -c "import torch;print(torch.cuda.get_device_capability(0))" 2>&1
        Result 'GPU 架构支持' 'PASS' "sm_$($sm -replace '\(|\)', '')"
        $free = & $venvPy -c "import torch;f,t=torch.cuda.mem_get_info();print(int(f//1048576), int(t//1048576))" 2>&1
        Result '真实可用显存' 'WARN' "$free MB (free/total) —— 以此为准，非 nvidia-smi"
    }
    else {
        Result 'PyTorch CUDA' 'FAIL' "$torchInfo"
    }
    # libriichi 编译产物在 Mortal 源码的 target\release，且需重命名为 libriichi.pyd
    $lrDir = 'D:\CapJongData\mortal-src\target\release'
    $lrPyd = Join-Path $lrDir 'libriichi.pyd'
    if (Test-Path $lrPyd) {
        $lr = & $venvPy -c "import sys;sys.path.insert(0, r'$lrDir');import libriichi;from libriichi.consts import obs_shape,ACTION_SPACE;print('ok', libriichi.__file__, 'obs_shape(v4)=', obs_shape(4), 'ACTION_SPACE=', ACTION_SPACE)" 2>&1
        if ($lr -match 'ok') { Result 'libriichi' 'PASS' $lr } else { Result 'libriichi' 'FAIL' "$lr" }
    }
    else {
        Result 'libriichi' 'FAIL' "缺少 $lrPyd（M0 任务：PYO3_PYTHON 指向 venv 后 cargo build -p libriichi --lib --release，再重命名为 libriichi.pyd）"
    }

    # --- 权重兼容性（D-001 成败判定点）---
    $weights = 'D:\CapJongData\models\mortal_298k.pth'
    if (Test-Path $weights) {
        $wv = & $venvPy "d:\CapJong\tools\verify_weights.py" --weights $weights 2>&1
        $last = ($wv | Select-String -Pattern '兼容' | Select-Object -Last 1)
        if ($last) {
            $okLine = ($wv | Select-String -Pattern '\[FAIL\]').Count -eq 0
            if ($okLine) { Result '权重兼容性' 'PASS' "$($last.Line.Trim())" }
            else { Result '权重兼容性' 'FAIL' "$($last.Line.Trim())" }
        }
        else {
            Result '权重兼容性' 'FAIL' 'verify_weights.py 未产出结论'
        }
    }
    else {
        Result '权重兼容性' 'WARN' "缺少 $weights（下载 VoidShine/mortal-298k）"
    }
}
else {
    Result '项目 venv' 'FAIL' "缺少 $venvPy（M0 任务：创建 3.12 venv）"
}

# --- Rust ---
$cargo = Get-Command cargo -ErrorAction SilentlyContinue
if ($cargo) {
    $rv = & rustc --version 2>&1
    Result 'Rust' 'PASS' "$rv"
}
else { Result 'Rust' 'FAIL' 'cargo 不在 PATH' }

# --- MSVC ---
$vs = 'C:\Program Files\Microsoft Visual Studio\18\Community'
if (Test-Path $vs) { Result 'MSVC' 'PASS' $vs } else { Result 'MSVC' 'WARN' 'VS 2026 未在预期路径' }

# --- 磁盘 ---
foreach ($d in @('C:\', 'D:\')) {
    $drv = Get-PSDrive -Name $d.TrimEnd(':') -ErrorAction SilentlyContinue
    if ($drv) {
        $freeGB = [math]::Round($drv.Free / 1GB, 1)
        $status = if ($freeGB -lt 20) { 'FAIL' } elseif ($freeGB -lt 60) { 'WARN' } else { 'PASS' }
        Result "磁盘 $d 可用" $status "$freeGB GB"
    }
}

# --- 项目目录 ---
$root = Split-Path -Parent $PSScriptRoot
$size = (Get-ChildItem $root -File -Recurse -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
$sizeMB = [math]::Round($size / 1MB, 2)
Result '项目目录体积' $(if ($sizeMB -gt 200) { 'WARN' } else { 'PASS' }) "$sizeMB MB (上限 200 MB)"

# --- 数据目录 ---
if (Test-Path 'D:\CapJongData') {
    $ds = (Get-ChildItem 'D:\CapJongData' -File -Recurse -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    Result '数据目录体积' 'PASS' ("{0} GB @ D:\CapJongData" -f [math]::Round($ds / 1GB, 2))
}
else { Result '数据目录' 'WARN' 'D:\CapJongData 不存在' }

# --- 服务器 ---
$sshOk = $false
try {
    $t = & ssh -o BatchMode=yes -o ConnectTimeout=8 root@49.232.147.9 'echo ok' 2>$null
    if ($t -match 'ok') { $sshOk = $true }
} catch { }
Result '服务器 SSH' $(if ($sshOk) { 'PASS' } else { 'WARN' }) '49.232.147.9'

Write-Output ''
if ($ok) { Write-Output '结论: 通过' } else { Write-Output '结论: 存在 FAIL 项，见上' }
