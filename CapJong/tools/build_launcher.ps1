$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $Compiler)) { throw 'Missing Windows .NET Framework C# compiler.' }
$Release = Join-Path $Root 'release'
New-Item -ItemType Directory -Force -Path $Release | Out-Null
& $Compiler /nologo /target:winexe /reference:System.Windows.Forms.dll "/out:$Release\CapJong.exe" "$PSScriptRoot\CapJongLauncher.cs"
if ($LASTEXITCODE -ne 0) { throw 'Launcher compilation failed.' }
Write-Output "Built $Release\CapJong.exe"
