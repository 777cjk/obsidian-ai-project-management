[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

$Py = Get-Command py -ErrorAction SilentlyContinue
if ($null -ne $Py) {
    $PyArgs = @("-3")
} else {
    $Py = Get-Command python -ErrorAction SilentlyContinue
    if ($null -eq $Py) {
        throw "Python 3.10 or newer is required. Install it from https://www.python.org/downloads/windows/"
    }
    $PyArgs = @()
}

& $Py.Source @PyArgs (Join-Path $Root "scripts\verify.py") $Root
if ($LASTEXITCODE -ne 0) { throw "Package verification failed" }

Push-Location $Root
try {
    & $Py.Source @PyArgs -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw "Python test suite failed" }
} finally {
    Pop-Location
}

Write-Host "Windows package verification passed"
