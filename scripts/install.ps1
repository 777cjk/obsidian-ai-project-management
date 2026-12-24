[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Target,
    [switch]$Replace,
    [switch]$SkipVerify
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$TargetPath = [System.IO.Path]::GetFullPath($Target)

function Stop-Install([string]$Message, [int]$Code) {
    [Console]::Error.WriteLine($Message)
    exit $Code
}

if ($TargetPath -eq $Root -or $TargetPath.StartsWith($Root.TrimEnd("\") + "\", [System.StringComparison]::OrdinalIgnoreCase)) {
    Stop-Install "Target must be outside the source checkout: $TargetPath" 2
}
if ((Test-Path -LiteralPath $TargetPath) -and -not (Test-Path -LiteralPath $TargetPath -PathType Container)) {
    Stop-Install "Target exists and is not a directory: $TargetPath" 2
}
if ((Test-Path -LiteralPath $TargetPath) -and -not $Replace) {
    Stop-Install "Target exists. Re-run with -Replace to keep a timestamped backup: $TargetPath" 3
}

$Verify = Join-Path $PSScriptRoot "verify.ps1"
if (-not $SkipVerify) {
    & $Verify
    if ($LASTEXITCODE -ne 0) { throw "Source verification failed" }
}

$Parent = Split-Path -Parent $TargetPath
$Name = Split-Path -Leaf $TargetPath
$Staging = Join-Path $Parent ".${Name}.install.$PID"
$BackupRoot = Join-Path $Parent ".${Name}.backups"

New-Item -ItemType Directory -Force -Path $Parent | Out-Null
if (Test-Path -LiteralPath $Staging) { Remove-Item -LiteralPath $Staging -Recurse -Force }
New-Item -ItemType Directory -Path $Staging | Out-Null

try {
    Get-ChildItem -LiteralPath $Root -Force |
        Where-Object { $_.Name -notin @(".git", ".DS_Store") } |
        ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $Staging -Recurse -Force }

    if (Test-Path -LiteralPath $TargetPath) {
        New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null
        $Backup = Join-Path $BackupRoot (Get-Date -Format "yyyyMMddHHmmss")
        if (Test-Path -LiteralPath $Backup) { $Backup = "$Backup-$PID" }
        Move-Item -LiteralPath $TargetPath -Destination $Backup
        Write-Host "Previous installation moved to $Backup"
    }
    Move-Item -LiteralPath $Staging -Destination $TargetPath
    Write-Host "Installed skill to $TargetPath"
} finally {
    if (Test-Path -LiteralPath $Staging) { Remove-Item -LiteralPath $Staging -Recurse -Force }
}
