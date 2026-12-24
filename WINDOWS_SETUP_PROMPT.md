# Windows 首次部署提示词

把这个仓库下载到 Windows 电脑后，把下面内容发给能执行本地命令、读写本地文件的桌面 AI：

````text
你现在在 Windows 电脑上，正在部署这个仓库里的个人 AI 助理。

请先确认你拥有本地命令执行权限和本地文件读写权限。然后在仓库根目录执行下面的 PowerShell 片段：

```powershell
$hostArg = if (Test-Path (Join-Path $HOME ".codex")) { "codex" } elseif (Test-Path (Join-Path $HOME ".claude")) { "claude" } else { "none" }
if ($hostArg -eq "none") {
    .\setup-windows.cmd -AgentHost none
} else {
    .\setup-windows.cmd -AgentHost $hostArg -InstallSkill
}
```

如果脚本报告缺少 Python，请先通过 Python 官方安装程序安装 Python 3.10 或更新版本，再重新执行这条命令。不要使用 Git Bash 或 WSL 代替 Windows 入口。

脚本完成后，打开它输出的“我的助理”工作区，先阅读其中的 FIRST_RUN.md 和 AGENTS.md。

首次读取个人资料前，先向我展示准备读取的目录、文件类型、数量和排除项，等我确认后再继续。保留原文件，不删除、不移动、不上传、不发送消息、不付费。先用一个真实但可控的小任务确认助理能读到本地资料并回读结果。

如果没有 Codex 或 Claude 的本地 Skill 目录，不要自行猜测宿主配置。直接使用独立工作区完成首次任务，并告诉我还需要哪个桌面 AI 权限。
````

这个入口会检查 Python、验证仓库、创建独立工作区，并在检测到 Codex 或 Claude 目录时安装 Skill。它不会覆盖已有 Skill，遇到已存在的安装目录会停下并要求明确使用 `-ReplaceSkill`。它不能替用户登录桌面 AI，也不能替用户授予系统文件权限。
