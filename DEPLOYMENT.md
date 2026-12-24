# Local Deployment

## 0.10.0 试用与回退

先在仓外备份整个旧工作区。在副本上用新版 `scripts/assistant.py --workspace "副本" upgrade` 检查原版 0.6.0、0.7.0、0.7.1、0.8.0、0.8.1、0.8.2 或 0.9.0 的工具文件。预览通过且同意后加 `--confirm`。该操作仅替换副本里的 .tools 并留下 .tools-before-0.10.0。修改过的旧脚本、来源不明的目录和重复升级会被拒绝。旧目录中的手写 AGENTS.md 不会被改写，接续时优先读新版 .tools/FIRST_RUN.md。

回滚时优先重新打开升级前的完整工作区，保留新版新增稿另行核对。不要直接用旧版处理新版确认过的计划和 PDF 快照。对于已有的通用 Obsidian 主库或旧知识工作区，只能在单独位置初始化助理并使用 bind 建立只读关联。详见 [操作说明](FIRST_RUN.md)。

主入口默认只需 Python 3.10 或更新版本。文字型 PDF 选项在本机使用 pypdf 6.21.4 验过，导入前可用 `python3 -c "import pypdf; print(pypdf.__version__)"` 核对当前解释器。没有该包就保留阅读缺口。

For the private workspace follow [FIRST_RUN.md](FIRST_RUN.md). The installer below is optional. Roll back the code with a separate checkout of v0.5.0. Keep the private workspace and its snapshots outside Git. Do not replace the private vault when reverting the code. The original v0.5.0 does not have the new private-workspace commands. Keep its Markdown readable and preserve the embedded tools if you return to the old scanner.

For v0.6.0, use an empty directory outside the source checkout. The embedded .tools copy survives moving the original download. To try an updated copy, back up the whole workspace, verify the new checkout, then run its scripts/assistant.py against a separate copy of the workspace using resume first. A different tool version will not replace the original tools on init. Do not run the older review-profile approval flow against the private .sources directory. That directory is reserved for unreviewed inputs. Keep confirmed background in the vault.

This repository is a portable Agent Skill. Its deployment unit is the skill
directory itself. Python 3.10 or newer is required to install and validate the
package and to run the local knowledge loop. No third-party Python packages, a
database, an API key, or an Obsidian vault are required.

## Get A Release

To install a published release, clone its main branch and install to the host's skill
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

Windows users can use the PowerShell entry points without Git Bash or WSL. The
package still uses the same Python code and keeps the original files outside
the installed skill directory.

```powershell
git clone --branch main https://github.com/777cjk/obsidian-ai-project-management.git
Set-Location obsidian-ai-project-management
py -3 --version
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& .\scripts\verify.ps1
& .\scripts\install.ps1 -Target "$HOME\.codex\skills\obsidian-ai-project-management"
```

The execution-policy change lasts only for the current PowerShell window. It
does not change the computer's persistent policy.

If the friend uses Claude Code, replace the target with
`"$HOME\.claude\skills\obsidian-ai-project-management"`. The install script
refuses to overwrite an existing target unless `-Replace` is supplied. It
moves the previous copy into a timestamped `.backups` folder before replacing
it.

For a first private workspace, use the Python entry directly from PowerShell:

```powershell
$work = Join-Path $HOME "我的助理"
py -3 .\scripts\assistant.py --workspace $work init
```

Then open the workspace with a desktop AI that can read local files and follow
[FIRST_RUN.md](FIRST_RUN.md). The first run must show the proposed source scope
before collecting personal documents.

For a single Windows setup entry, run this from the repository root:

```powershell
.\setup-windows.cmd -AgentHost auto
```

The entry checks Python, verifies the package, creates `我的助理` outside the
checkout, and prints the next local-file AI step. Add `-InstallSkill` when the
friend already has Codex or Claude installed and wants the Skill copied into
that host. The script never logs the user in or grants desktop file permissions.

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

## First-run profile scan

After installation, start a fresh agent session and use the bounded scanner in
the package checkout (or the installed Skill copy):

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
