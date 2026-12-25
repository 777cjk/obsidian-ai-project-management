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
$Root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "windows-python.ps1")
$UserRoot = $env:USERPROFILE
if (-not $UserRoot) { throw "无法确定当前用户目录 USERPROFILE。" }
if (-not $Workspace) { $Workspace = Join-Path $UserRoot "我的助理" }
$WorkspacePath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Workspace)
if ($ReplaceSkill -and (-not $InstallSkill -or $AgentHost -in @("auto", "none"))) {
    throw "替换须同时指定 -InstallSkill 和 -AgentHost codex 或 claude。"
}
if ($InstallSkill -and $AgentHost -eq "none") { throw "-AgentHost none 与 -InstallSkill 不能同时使用。" }

function Resolve-SkillTarget {
    $codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $UserRoot ".codex" }
    $claude = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $UserRoot ".claude" }
    $hasCodex = Test-Path -LiteralPath $codex -PathType Container
    $hasClaude = Test-Path -LiteralPath $claude -PathType Container
    $selected = $AgentHost
    if ($selected -eq "auto") {
        if ($hasCodex -and $hasClaude) {
            Write-Warning "检测到两个客户端。暂用独立工作区，按当前客户端指定 -AgentHost codex 或 claude 后重跑可安装技能。"
            return
        }
        if (-not ($hasCodex -or $hasClaude)) {
            Write-Host "没有检测到客户端目录，使用独立工作区。"
            return
        }
        $selected = if ($hasCodex) { "codex" } else { "claude" }
    }
    $relative = "skills\obsidian-ai-project-management"
    if ($selected -eq "claude") {
        if (-not $hasClaude) { throw "没有找到 Claude Code 目录。可用 -AgentHost none 单独创建工作区。" }
        return Join-Path $claude $relative
    }
    if (-not $hasCodex) { throw "没有找到 Codex 目录。可用 -AgentHost none 单独创建工作区。" }
    $target = Join-Path (Join-Path $UserRoot ".agents") $relative
    $legacy = Join-Path $codex $relative
    if ((Test-Path -LiteralPath $legacy) -and -not (Test-Path -LiteralPath $target)) {
        Write-Host "沿用已有 Codex 技能目录，避免重复安装。"
        return $legacy
    }
    return $target
}

$runtime = Find-AssistantPython
$SkillTarget = if ($InstallSkill) { Resolve-SkillTarget }
if ($SkillTarget) {
    $skillPrefix = [IO.Path]::GetFullPath($SkillTarget).TrimEnd('\') + '\'
    $workspacePrefix = [IO.Path]::GetFullPath($WorkspacePath).TrimEnd('\') + '\'
    if ($skillPrefix.StartsWith($workspacePrefix, [StringComparison]::OrdinalIgnoreCase) -or $workspacePrefix.StartsWith($skillPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "工作区与技能目录不能重叠。"
    }
}

$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    Write-Host "Python: $($runtime.Exe) $($runtime.Prefix)"
    if (-not $SkipVerify) {
        Invoke-AssistantPython $runtime @((Join-Path $PSScriptRoot "verify.py"), $Root)
    }
    # init validates the marker, refuses unknown directories and different tools,
    # and only adds missing files. Never trust the presence of a marker alone.
    $marker = Join-Path $WorkspacePath ".assistant-home"
    if (Test-Path -LiteralPath $marker) {
        foreach ($required in @(".tools\VERSION", ".sources", "我的知识库")) {
            if (-not (Test-Path -LiteralPath (Join-Path $WorkspacePath $required))) {
                throw "已有工作区缺少 $required，已停止。请保留原目录并从备份核对，或用 -Workspace 指定新的空目录。"
            }
        }
    }
    # The CLI prints JSON on both success and failure. Forward failures only,
    # since an edited home page can contain a personal title.
    $prefix = $runtime.Prefix
    $initResult = & $runtime.Exe @prefix -B -X utf8 (Join-Path $PSScriptRoot "assistant.py") --workspace $WorkspacePath init
    if ($LASTEXITCODE -ne 0) { throw "工作区初始化失败。$initResult" }
    $guide = Join-Path $WorkspacePath ".tools\FIRST_RUN.md"
    $start = Join-Path $WorkspacePath "我的知识库\从这里开始.md"
    foreach ($file in @($guide, $start, (Join-Path $WorkspacePath "AGENTS.md"))) {
        if (-not (Test-Path -LiteralPath $file -PathType Leaf) -or (Get-Item -LiteralPath $file -Force).Length -eq 0) {
            throw "工作区入口缺失或为空，请保留原件并检查 $file"
        }
    }
    Invoke-AssistantPython $runtime @((Join-Path $WorkspacePath ".tools\assistant.py"), "--help") | Out-Null
    Write-Host "Workspace: $WorkspacePath"
    Write-Host "Obsidian 首页: $start"
    if ($SkillTarget) {
        & (Join-Path $PSScriptRoot "install.ps1") -Target $SkillTarget -SkipVerify -ReuseIdentical -Replace:$ReplaceSkill
        if ($LASTEXITCODE -ne 0) { throw "工作区已准备，技能安装未完成。请保留原目录并核对提示。" }
        Write-Host "Skill: $SkillTarget （文件已核对，请在客户端确认是否加载）"
    } else {
        Write-Host "Skill: 未安装，使用工作区内置工具。"
    }
    Write-Host "Windows setup complete"
    Write-Host "请用桌面 AI 打开工作区，先读 AGENTS.md 和 $guide"
} finally {
    [Console]::OutputEncoding = $previousEncoding
}
