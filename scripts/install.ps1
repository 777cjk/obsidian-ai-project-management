[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Target,
    [switch]$Replace,
    [switch]$SkipVerify,
    [switch]$ReuseIdentical
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$TargetPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Target).TrimEnd('\')

function Stop-Install([string]$Message, [int]$Code) {
    [Console]::Error.WriteLine($Message)
    exit $Code
}

function Get-Sha256([string]$Path) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($Path))) -replace "-", "").ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

function Test-PackageCopy([string]$Directory) {
    foreach ($relative in $Files) {
        $item = Join-Path $Directory $relative
        if (-not (Test-Path -LiteralPath $item -PathType Leaf)) { return $false }
        if ((Get-Sha256 $item) -ne (Get-Sha256 (Join-Path $Root $relative))) {
            return $false
        }
    }
    return $true
}

function Test-PathWithin([string]$Parent, [string]$Child) {
    $parentFull = ([IO.Path]::GetFullPath($Parent)).Replace("/", "").TrimEnd("")
    $childFull = ([IO.Path]::GetFullPath($Child)).Replace("/", "").TrimEnd("")
    return $childFull.Equals($parentFull, [StringComparison]::OrdinalIgnoreCase) -or
        $childFull.StartsWith($parentFull + "", [StringComparison]::OrdinalIgnoreCase)
}

if (Test-PathWithin $Root $TargetPath) {
    Stop-Install "Target must be outside the source checkout: $TargetPath" 2
}
$Exists = Test-Path -LiteralPath $TargetPath
if ($Exists -and -not (Test-Path -LiteralPath $TargetPath -PathType Container)) {
    Stop-Install "Target exists and is not a directory: $TargetPath" 2
}
if (-not $SkipVerify) {
    & (Join-Path $PSScriptRoot "verify.ps1")
}

# Only ship the skill's public files, never copy an entire local checkout.
$Files = @("SKILL.md")
foreach ($name in @("AGENTS.md", "START.md", "README.md", "DEPLOYMENT.md", "WINDOWS_SETUP_PROMPT.md",
                    "FIRST_RUN.md", "FIRST_TASK.md", "FOLLOW_UP.md", "RELEASE.md", "THIRD_PARTY.md", "LICENSE", "VERSION", "setup-windows.cmd")) {
    if (Test-Path -LiteralPath (Join-Path $Root $name) -PathType Leaf) { $Files += $name }
}
foreach ($dir in @("agents", "assets", "references", "scripts", "examples", "tests", "changes")) {
    $source = Join-Path $Root $dir
    if (-not (Test-Path -LiteralPath $source -PathType Container)) { continue }
    foreach ($item in (Get-ChildItem -LiteralPath $source -Recurse -File)) {
        if ($item.Extension -notin @(".py", ".md", ".ps1", ".sh", ".yaml", ".yml", ".txt", ".json", ".csv", ".html")) { continue }
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "请使用无链接的干净源码目录。" }
        $Files += $item.FullName.Substring($Root.Length + 1)
    }
}
if ($Exists -and $ReuseIdentical -and (Test-PackageCopy $TargetPath)) {
    Write-Host "Reused existing skill: $TargetPath"
    exit 0
}
if ($Exists -and -not $Replace) {
    Stop-Install "Target exists. Previous files preserved: $TargetPath" 3
}

$Parent = Split-Path -Parent $TargetPath
$Name = Split-Path -Leaf $TargetPath
$Staging = Join-Path $Parent (".${Name}.install." + [guid]::NewGuid().ToString("N"))
$BackupRoot = Join-Path $Parent ".${Name}.backups"
$Backup = $null
[IO.Directory]::CreateDirectory($Staging) | Out-Null
try {
    foreach ($relative in $Files) {
        $dest = Join-Path $Staging $relative
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest)) | Out-Null
        [IO.File]::Copy((Join-Path $Root $relative), $dest)
    }
    if (-not (Test-PackageCopy $Staging)) { throw "技能文件复制校验失败。" }
    if ($Exists) {
        [IO.Directory]::CreateDirectory($BackupRoot) | Out-Null
        $Backup = Join-Path $BackupRoot (Get-Date -Format "yyyyMMddHHmmssfff")
        [IO.Directory]::Move($TargetPath, $Backup)
        Write-Host "Previous installation moved to $Backup"
    }
    try {
        [IO.Directory]::Move($Staging, $TargetPath)
    } catch {
        if ($Backup -and -not (Test-Path -LiteralPath $TargetPath)) {
            [IO.Directory]::Move($Backup, $TargetPath)
        }
        throw
    }
    Write-Host "Installed skill to $TargetPath"
} finally {
    if (Test-Path -LiteralPath $Staging) { Remove-Item -LiteralPath $Staging -Recurse -Force }
}
