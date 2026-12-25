# Windows 首次配置

把下面整段发给已登录、能在这台 Windows 电脑上运行命令和读写本地文件的桌面 AI。它可以自行下载仓库。普通网页聊天无法直接操作本机。

```text
请在这台 Windows 电脑上帮我实际配置个人知识库和 AI 助理。
仓库 https://github.com/777cjk/obsidian-ai-project-management

确认你能在本机运行 Windows 命令和读写文件。已有这份干净源码就复用，否则在独立短路径下载仓库 main，没装 Git 就用 GitHub 的 Download ZIP，完整解压。别覆盖同名目录。读 WINDOWS_SETUP_PROMPT.md 和 DEPLOYMENT.md 的 Windows 部分，核对 VERSION 和入口，使用 Windows PowerShell。

确认当前桌面 AI 是 Codex 或 Claude Code，且只检测到这个客户端目录时，在仓库根目录执行
.\setup-windows.cmd -AgentHost auto -InstallSkill
若两种客户端都装了，把 auto 改为你当前使用的 codex 或 claude。若使用其他 AI、检测结果与当前 AI 不符或无法确定宿主，则改用 .\setup-windows.cmd -AgentHost none。不要改模型、账号、全局规则或系统执行策略。

缺少 Python 3.10+ 时，先征得我同意再通过 Python 官网为当前用户安装，重新打开终端并重试。检查命令退出码。遇到已有不同的技能或旧工作区时保留原件，不自行替换、升级或删库。失败时说清哪一步失败和已完成部分。

成功后用 AI 打开输出的工作区，读 AGENTS.md、.tools\FIRST_RUN.md 和 我的知识库\从这里开始.md。分别告诉我工作区路径、技能文件是否安装、当前客户端是否真的识别。有 Obsidian 时只打开“我的知识库”子目录。缺少 Obsidian 也可以继续。

先问我想做哪件事，可以直接听我口述。需要文件时，只预览我指定的资料范围、类型、数量和排除项，说明桌面 AI 可能把所读内容传给当前模型，等我同意后再读取正文。保留原件，不全盘扫描、不额外上传、不代发、不付费。
请给我一份能直接使用的成果，按内置指南用 save 保留依据和下一步，再用新进程 resume 核对成果与下一步。最后给我一条在同一工作区新对话里可直接说的“继续……”指令。未验证的部分明确标出。
```

默认工作区是用户目录下的「我的助理」。[安装选项和故障处理](DEPLOYMENT.md#windows-powershell)。
