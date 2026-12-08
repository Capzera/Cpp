<#
  用 Windows 内置 OCR（WinRT）读图片里的文字。

  用途：项目里需要"看见"游戏画面来定位 UI 元素，
  但位图读不了。用系统 OCR 把文字转出来就能定位。

  用法：
    powershell -ExecutionPolicy Bypass -File tools\vision\ocr.ps1 -Image "D:\path\to\shot.png"
    powershell -ExecutionPolicy Bypass -File tools\vision\ocr.ps1 -Image "shot.png" -Json
#>
param(
  [Parameter(Mandatory = $true)][string]$Image,
  [string]$Language = "zh-Hans-CN",
  [switch]$Json
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await($op, $resultType) {
  $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($op))
  $task.Wait(-1) | Out-Null
  $task.Result
}

[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.StorageFile, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.IRandomAccessStream, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.SoftwareBitmap, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null

# 选语言（找不到就退回默认引擎）
$engine = $null
foreach ($l in [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) {
  if ($l.LanguageTag -eq $Language) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($l) }
}
if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) { Write-Error "没有可用的 OCR 引擎"; exit 1 }

$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Image)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])

$items = @()
foreach ($line in $result.Lines) {
  $words = @($line.Words)
  if ($words.Count -eq 0) { continue }
  $first = $words[0].BoundingRect
  $last = $words[$words.Count - 1].BoundingRect
  $x0 = [int][Math]::Floor($first.X)
  $y0 = [int][Math]::Floor($first.Y)
  $x1 = [int][Math]::Ceiling($last.X + $last.Width)
  $y1 = [int][Math]::Ceiling($first.Y + $first.Height)

  $witems = @()
  foreach ($w in $words) {
    $r = $w.BoundingRect
    $witems += [PSCustomObject]@{
      text = $w.Text
      x = [int][Math]::Floor($r.X); y = [int][Math]::Floor($r.Y)
      w = [int][Math]::Ceiling($r.Width); h = [int][Math]::Ceiling($r.Height)
    }
  }
  $items += [PSCustomObject]@{
    text = $line.Text; x = $x0; y = $y0
    w = ($x1 - $x0); h = ($y1 - $y0); words = $witems
  }
}

if ($Json) {
  # 用 UTF-8 输出，避免 PowerShell 默认编码把中文搞坏
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
  ConvertTo-Json @{ lines = $items } -Depth 6 -Compress
} else {
  foreach ($it in $items) {
    "{0,5},{1,5} {2,4}x{3,-4}  {4}" -f $it.x, $it.y, $it.w, $it.h, $it.text
  }
}
