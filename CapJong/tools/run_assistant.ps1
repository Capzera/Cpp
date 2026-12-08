param(
    [int]$Width = 1600,
    [int]$Height = 900,
    [int]$CdpPort = 9222,
    [string]$Model = "suphx",
    [string]$ModelPath = "",
    [switch]$NoLaunch,
    [switch]$NoStatus
)

& (Join-Path $PSScriptRoot "run_browser.ps1") @PSBoundParameters
