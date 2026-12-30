# Local Deployment

## 从链接搭建

请桌面 AI 按 [START.md](START.md) 从同一份主分支源码运行 `scripts/start.py`。Windows、macOS 和 Linux 使用相同入口。默认无全局安装，首次不涉及登录、付费或资料导入。已有旧库必须先核对，禁止自动覆盖。下文的 ZIP、技能安装和 Windows 命令仅用于对应的可选需求。

## 0.12.0-rc12 试用与回退

新建工作区直接使用 Markdown。AI 读外层 `AGENTS.md`，知识库首页在 `我的知识库/从这里开始.md`。让 AI 读 `.tools/FIRST_TASK.md` 带你开始，回来时读 `.tools/FOLLOW_UP.md`。升级只补缺少的入口，不覆盖已有指引。

在干净源码根目录运行 `python3 -B scripts/package_workspace.py ../我的助理.zip` 生成全新空白包。目标已存在时会停止，不接收旧工作区作为输入。完整解压并保留隐藏目录。旧用户保留自己的首页和手写说明，不需要另外建库。

**维护者准备空白包**　从干净源码运行 `python3 -B scripts/package_workspace.py 新文件.zip`。只从新建的空白临时工作区打包。不要把实际使用过的「我的助理」打包。解压到仓库和云同步目录之外的独立位置，用桌面 AI 打开「我的助理」，检查 .tools/VERSION 和首页。无需另外安装全局技能。已用旧版的人保留原目录，在副本上试升级。升级预览会列出需要补的缺页。旧首页和个人笔记保持原样。

主分支试用版请使用同一份完整源码，核对根目录 VERSION 为 0.12.0-rc12。已准备好的「我的助理」优先检查 .tools/VERSION，不要用首次安装命令覆盖。升级后首次保存也需传入同事项、同类型的最新 revision。

先在仓外备份整个旧工作区。在副本上用新版 `scripts/assistant.py --workspace "副本" upgrade` 检查原版 0.6.0、0.7.0、0.7.1、0.8.0、0.8.1、0.8.2、0.9.0、0.10.0、0.11.0、0.12.0-rc1、0.12.0-rc2、0.12.0-rc3、0.12.0-rc4、0.12.0-rc5、0.12.0-rc6、0.12.0-rc7、0.12.0-rc8、0.12.0-rc9、0.12.0-rc10 或 0.12.0-rc11 的工具文件。预览通过且同意后加 `--confirm`。核对预览中的 missing_pages。确认后替换副本里的 .tools，留下 .tools-before-0.12.0-rc12，并补齐缺页。查看 created_pages 后运行 `python3 -B scripts/start.py --workspace "副本绝对路径" --check`，再用一个真实事项名核对最新稿和下一步。修改过的旧脚本、来源不明的目录和重复升级会被拒绝。旧目录中的手写 AGENTS.md 不会被改写，接续时优先读新版 .tools/FIRST_RUN.md。

**换电脑或换 AI**　换 AI 时打开同一外层工作区，先读 AGENTS.md。换电脑前先复制整个独立工作区，包括隐藏的工具、授权快照和反馈。原件、导出文件和外接库可能仍在旧位置。分开验证本地稿件能否打开、外部依据能否回查。路径或文件身份改变时暂停旧安排，确认新位置及范围，重新预览并获准后才关联。不要改记录里的路径来冒充复核成功。

回滚时优先重新打开升级前的完整工作区，保留新版新增稿另行核对。不要直接用旧版处理新版确认过的计划和 PDF 快照。对于已有的通用 Obsidian 主库或旧知识工作区，只能在单独位置初始化助理并使用 bind 建立只读关联。详见 [操作说明](FIRST_RUN.md)。

主入口默认只需 Python 3.10 或更新版本。文字型 PDF 选项在本机使用 pypdf 6.21.4 验过，导入前可用 `python3 -c "import pypdf; print(pypdf.__version__)"` 核对当前解释器。没有该包就保留阅读缺口。

For the private workspace follow [FIRST_RUN.md](FIRST_RUN.md). The installer below is optional. Roll back the code with a separate checkout of v0.5.0. Keep the private workspace and its snapshots outside Git. Do not replace the private vault when reverting the code. The original v0.5.0 does not have the new private-workspace commands. Keep its Markdown readable and preserve the embedded tools if you return to the old scanner.

For v0.6.0, use an empty directory outside the source checkout. The embedded .tools copy survives moving the original download. To try an updated copy, back up the whole workspace, verify the new checkout, then run its scripts/assistant.py against a separate copy of the workspace using resume first. A different tool version will not replace the original tools on init. Do not run the older review-profile approval flow against the private .sources directory. That directory is reserved for unreviewed inputs. Keep confirmed background in the vault.

This repository is a portable Agent Skill. Its deployment unit is the skill
directory itself. Python 3.10 or newer is required to install and validate the
package and to run the local knowledge loop. No third-party Python packages, a
database, an API key, or an Obsidian vault are required.

## Optional host skill from main

To install the optional host integration, clone main and install to the host's skill
directory:

```bash
git clone --branch main https://github.com/777cjk/obsidian-ai-project-management.git
cd obsidian-ai-project-management
python3 --version
scripts/verify.sh
scripts/install.sh \
  --target "$HOME/.codex/skills/obsidian-ai-project-management"
```

For Claude Code, use
`"$HOME/.claude/skills/obsidian-ai-project-management"` as the target. After
installation, start a new agent session and ask it explicitly to use
`obsidian-ai-project-management`. The installer does not modify host settings
or restart an active agent.

### Windows PowerShell

如需验证 Windows 专用入口，可以把 [配置提示词](WINDOWS_SETUP_PROMPT.md) 发给有本机权限的桌面 AI。让它从 [仓库](https://github.com/777cjk/obsidian-ai-project-management) 下载干净源码或 [ZIP](https://github.com/777cjk/obsidian-ai-project-management/archive/refs/heads/main.zip)，解压到短路径，用 Windows PowerShell 在仓库根目录执行以下命令。

```powershell
.\setup-windows.cmd -AgentHost auto -InstallSkill
```

- 入口会实测 Python 3.10+，按顺序查找 `python.exe`、`py.exe -3`、`python3.exe`。缺少解释器时按提示使用 [Python 官网](https://www.python.org/downloads/windows/)，安装后重新打开终端。只用标准库，不要求 Git、WSL、管理员权限或 API 密钥。
- 默认执行包检查，调用 `init` 校验或创建用户目录下的「我的助理」，检查首页、说明文件以及内置命令能否启动。它不会自行导入私人资料。全套开发测试单独运行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\verify.ps1`，执行策略仅限该进程。
- 命令中带 `-InstallSkill` 才安装技能。只检测到一种客户端目录时自动选择。两种都存在时将 `auto` 改为当前的 `codex` 或 `claude`，否则只准备工作区。无宿主或只想用工作区时运行 `.\setup-windows.cmd -AgentHost none`。直接双击也只准备工作区，结束时按任意键关闭窗口。
- Codex 参考[官方目录](https://developers.openai.com/codex/skills/)，新装放在用户目录的 `.agents\skills`，已有旧位置的同名技能时沿用原目录。Claude Code 使用 `.claude\skills`。检测也兼容 `CODEX_HOME` 和 `CLAUDE_CONFIG_DIR`。安装后在对应客户端新开会话，检查是否能找到 `obsidian-ai-project-management`。文件校验通过只代表已落盘。
- AI 打开整个工作区，先读 `AGENTS.md` 和 `.tools\FIRST_RUN.md`。Obsidian 只打开其中的「我的知识库」。首页是「从这里开始.md」。先用一件事试出成果，再在同目录新对话里说「继续」加事项名，核对成果和待办。

**重复运行和恢复**

相同安装内容复用。不会重写手改笔记。已有普通文件夹、标记异常、关键目录缺失或工具版本冲突时，请保留旧库，先备份核对。确需独立新库时可追加 `-Workspace "D:\工作资料\我的助理"`，使用仓库外的空目录。旧版升级请看本页开头，勿把现有 Obsidian 库传给初始化。

同名技能内容不同时保留原件并退出，已成功准备的工作区仍可使用。确认要替换后，才在明确指定客户端的安装命令后加 `-ReplaceSkill`。旧版归档到技能目录旁的 `.obsidian-ai-project-management.backups`，新目录未就位时会尝试恢复旧目录。手动回退请先移开新版，再从备份还原目标目录。工作区和来源资料无需移动。

## Verify a checkout

```bash
scripts/verify.sh
```

The verifier checks the required Skill frontmatter, rejects host-specific
absolute paths and credential-like values, and resolves relative Markdown
links. If the optional official validator is available, pass it explicitly:

```bash
SKILL_VALIDATOR=/path/to/quick_validate.py scripts/verify.sh
```

## Install into a host

The installer requires an explicit final target. It validates the source first
and never copies credentials, vault data, or host configuration:

```bash
scripts/install.sh \
  --target "$HOME/.codex/skills/obsidian-ai-project-management"
```

If a target already exists, installation stops. To upgrade it, request an
explicit replacement; the existing target is moved to a timestamped sibling
backup before the new files are moved into place:

```bash
scripts/install.sh \
  --target "$HOME/.codex/skills/obsidian-ai-project-management" \
  --replace
```

Use the equivalent host-supported skills directory for Claude Code. The
package itself does not edit host settings or restart an agent.

## Optional legacy profile for separate staging

Only use this separate legacy workflow if the person specifically requests a profile. Review the plan before collecting and the candidates before approving. Each step requires its own permission.

```bash
python3 scripts/profile_scan.py plan --workspace /path/to/private-staging/profile
python3 scripts/profile_scan.py status --workspace /path/to/private-staging/profile
python3 scripts/profile_scan.py collect \
  --workspace /path/to/private-staging/profile --confirm-scope
python3 scripts/profile_scan.py review-profile \
  --workspace /path/to/private-staging/profile --decision approve --confirm
python3 scripts/profile_scan.py context \
  --workspace /path/to/private-staging/profile --context-budget 12000
python3 scripts/profile_scan.py install-codex-context \
  --workspace /path/to/private-staging/profile --confirm
```

The plan is a private preview of common document roots. The collect step is the
only step that reads selected document contents, and it requires the explicit
scope confirmation. Credentials, `.env`, SSH/Keychain/browser/WeChat data,
caches, binaries, and oversized files are excluded. Source files and the
canonical Obsidian Vault remain unchanged. Inspect and approve the profile
candidates before letting a later Codex turn use the context pack.
The final command appends a managed pointer to `~/.codex/AGENTS.md`, preserving
and backing up existing instructions. It is optional and requires its own
explicit confirmation. Remove it later with
`python3 scripts/profile_scan.py remove-codex-context --confirm`.

## Rollback

The replacement installer keeps the previous skill under:

```text
<skills-parent>/.obsidian-ai-project-management.backups/<timestamp>/
```

To roll back, remove or move the current target aside and move the selected
backup back to the target path. Keep this operation explicit so an active host
cannot be changed accidentally. Re-run `scripts/verify.sh` against the source
checkout and inspect the restored directory before restarting the host.

## Relationship to the ingest adapter

The core reads v1 manifests produced by the companion obsidian-knowledge-ingest 0.4.0. Existing local exports work without installing a connector. The optional companion source bundle can be kept beside this checkout. Account connections and optional parsers stay opt-in. Use the primary FIRST_RUN.md and keep connector staging outside both repositories.

## 可选的本地中文检索

先试 [两篇练习](examples/创作记忆.md)。五篇以内直接让 AI 逐篇核对。需要更多查找方式时，在仓外单独的 Python 3.12 虚拟环境安装以下已试用组合。模型与依赖的首次准备需联网，查询过程只用本机 CPU。工具不会自动下载，不接受任意模型文件。

~~~sh
python -m pip install numpy==2.5.5 onnxruntime==1.32.0 tokenizers==0.22.2
~~~

在独立目录下保持下表的相对路径。从 [Xenova 的固定转换版本](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781) 获取。使用前工具逐个校验 SHA-256。

| 文件 | SHA-256 |
| --- | --- |
| [tokenizer.json](https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781/tokenizer.json) | `48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26` |
| [onnx/model_quantized.onnx](https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781/onnx/model_quantized.onnx) | `15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc` |

~~~sh
python -B -X utf8 "我的助理/.tools/assistant.py" --workspace "我的助理" recall --project "摄影练习" --query "手不知道怎么放" --model-dir "本地模型目录"
~~~

工具按段落窗口计算相似度，短问题也核对句子，不维护持久向量索引。省略模型参数即可回到基础检索，使用过的私人资料无需再次导入。不同环境的分数可能有差异，请核对原文。
