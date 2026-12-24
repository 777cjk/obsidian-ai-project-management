[CmdletBinding()]
param(
    [string]$Workspace = "",
    [ValidateSet("auto", "none", "codex", "claude")]
    [string]$AgentHost = "auto",
    [switch]$InstallSkill,
    [switch]$ReplaceSkill,
    [switch]$SkipVerify
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

function Invoke-Checked([string]$CommandPath, [string[]]$Arguments) {
    & $CommandPath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $CommandPath"
    }
}

function Resolve-Python {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($null -ne $launcher) {
        return @($launcher.Source, "-3")
    }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($null -ne $python) {
        return @($python.Source)
    }
    throw "Python 3.10 or newer is required. Install it from https://www.python.org/downloads/windows/"
}

$Python = Resolve-Python
if ([string]::IsNullOrWhiteSpace($Workspace)) {
    $Workspace = Join-Path $HOME "我的助理"
}
$WorkspacePath = [System.IO.Path]::GetFullPath($Workspace)
$RootPrefix = $Root.TrimEnd([System.IO.Path]::DirectorySeparatorChar) + [System.IO.Path]::DirectorySeparatorChar
if ($WorkspacePath -eq $Root -or $WorkspacePath.StartsWith($RootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Workspace must be outside the source checkout: $WorkspacePath"
}

if (-not $SkipVerify) {
    Invoke-Checked (Join-Path $PSScriptRoot "verify.ps1") @()
}

$Assistant = Join-Path $Root "scripts\assistant.py"
$Marker = Join-Path $WorkspacePath ".assistant-home"
if (Test-Path -LiteralPath $Marker) {
    Write-Host "Existing assistant workspace preserved: $WorkspacePath"
} else {
    $PythonArgs = @()
    if ($Python.Length -gt 1) {
        $PythonArgs = @($Python[1..($Python.Length - 1)])
    }
    $InitArgs = @($PythonArgs + @($Assistant, "--workspace", $WorkspacePath, "init"))
    Invoke-Checked $Python[0] $InitArgs
    Write-Host "Created assistant workspace: $WorkspacePath"
}

if ($AgentHost -eq "auto") {
    if (Test-Path (Join-Path $HOME ".codex")) {
        $AgentHost = "codex"
    } elseif (Test-Path (Join-Path $HOME ".claude")) {
        $AgentHost = "claude"
    } else {
        $AgentHost = "none"
    }
}

if ($InstallSkill) {
    if ($AgentHost -eq "none") {
        throw "No Codex or Claude host directory was found. Use -AgentHost codex or -AgentHost claude after installing that host."
    }
    $SkillParent = if ($AgentHost -eq "codex") {
        Join-Path $HOME ".codex\skills"
    } else {
        Join-Path $HOME ".claude\skills"
    }
    $SkillTarget = Join-Path $SkillParent "obsidian-ai-project-management"
    $InstallerArgs = @("-Target", $SkillTarget)
    if ($ReplaceSkill) { $InstallerArgs += "-Replace" }
    if ($SkipVerify) { $InstallerArgs += "-SkipVerify" }
    Invoke-Checked (Join-Path $PSScriptRoot "install.ps1") $InstallerArgs
    Write-Host "Installed skill for ${AgentHost}: $SkillTarget"
}

Write-Host "Windows setup complete"
Write-Host "Workspace: $WorkspacePath"
Write-Host "Next: open this folder with a desktop AI that can read local files, then follow FIRST_RUN.md"
