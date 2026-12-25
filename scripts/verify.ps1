[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "windows-python.ps1")
$runtime = Find-AssistantPython

Invoke-AssistantPython $runtime @((Join-Path $PSScriptRoot "verify.py"), $Root)
$oldUtf8 = $env:PYTHONUTF8
Push-Location -LiteralPath $Root
try {
    $env:PYTHONUTF8 = "1"
    Invoke-AssistantPython $runtime @("-m", "unittest", "discover", "-s", "tests", "-v")
} finally {
    $env:PYTHONUTF8 = $oldUtf8
    Pop-Location
}

Write-Host "Windows package verification passed"
