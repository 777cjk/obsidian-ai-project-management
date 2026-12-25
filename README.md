# 个人 AI 助理 · 0.11.0 候选版

让能读写本机文件的桌面 AI 接着上一次的工作。你可以先用一件小事试用，无需先整理整个知识库。

1. **做一份稿。** 对 AI 说「青苔约拍暂定东门集合，雨天方案没定。写一份行前通知，先别发。」
2. **改一处事实。** 说「场地方刚确认改到西门，请保留初稿，另存修订版。」
3. **换个对话。** 在同一工作区说「继续青苔约拍，打开最新稿，告诉我还有什么没定。」检查 AI 打开的文件是否写着西门，是否还记得雨天方案待确认。

如果有两场约拍，让 AI 分开登记。已登记的稿件会核对归属。手改后，AI 应先阅读改动。保存时遇到目录冲突，事项卡仍可独立接续。[保存与恢复说明](FIRST_RUN.md#保存后如何判断结果)

说「继续我的摄影练习」，助理会先看上次的稿子、本人复盘和原文。如果有值得接着做的事，只提一件。你可以说「下周一再提」「这次做完了」或「这版别再提醒」。等你下次接着做这件事时，它才会再看。

**虚构练习中，上次拍的是她绕线的手，成片到这里就停了。** 今天可以先写下一个问题，留到下次获准拍摄时问她。「你绕完线的时候，想自己接着动，还是希望我给你个提示？」她想要提示，就直接给。这里的追问是提议，原稿只写到了她在找线头。

「上次拍照时，手不知道往哪儿放，我是怎么引导的？」选几篇自己的作品交给助理。它会回查原话，分清哪版有发布记录、哪版只有草稿，再给出一个下次能试的问题。即使问法和旧稿没有相同关键词，桌面 AI 也能按页读原文，核对每句引文的出处。试拍之后，你可以把反例和改动留给下一次对话。

[用两份虚构作品试一次](examples/创作记忆.md) · [看旧任务如何接续](examples/接续演练.md)

[看建议的选择依据与暂缓方式](FIRST_RUN.md#接续时只提一件事)

**从一件事开始。** 已有 Obsidian 库就指定一张项目卡，只读接续。没有库就让助理创建独立的工作目录。两条路径都保留原件。

**第一次用电脑里的 AI？** 先安装并登录能读写本机文件的桌面 AI，例如 [ChatGPT 桌面端](https://chatgpt.com/download/)。选择能处理本地文件的模式。如果只能在网页聊天，先让它帮你找本地工作入口。[Obsidian](https://obsidian.md/download) 可以稍后安装。

**Windows 首次配置**　维护者先在干净 Windows 桌面按 [配置提示词](WINDOWS_SETUP_PROMPT.md) 验证候选包。先核对版本，再检查 Python 和创建「我的助理」。无需 Git Bash 或 WSL。[选项与故障处理](DEPLOYMENT.md#windows-powershell)

**已有源码或工作区时发给 AI**

> 请按工作区内的 .tools/FIRST_RUN.md 或源码根目录的 FIRST_RUN.md 帮我接上个人 AI 助理 0.11.0。先查版本和已有工作区。选我正在做的一件事，已有库只关联我指定的卡片。先让我看到要读的资料范围，得到同意再整理。做一份能直接用的草稿，告诉我依据和下一步。保留原件，不发送、不付费。

[首次使用](FIRST_RUN.md) · [已有库与旧版升级](FIRST_RUN.md#已有资料如何接上) · [查看改期演练](examples/接续演练.md)

**怎么知道接好了？** 打开「我的助理 → 我的知识库 → 从这里开始」。让助理改一处事实，再在同一「我的助理」文件夹开新对话，说「继续」加上那件事的名字。看它能否找到改过的成果，说出还有什么没定。使用本地试用包时先确认 VERSION 为 0.11.0。GitHub 主分支的版本可能不同。

| 你想做的事 | 可以直接说 |
|---|---|
| [创作记忆](examples/创作记忆.md) | 我之前怎么写过这件事？找出原稿、发布版本和当时的反馈，分开写一份口播和一份内部复盘。 |
| [回看老选题](examples/旧题新答.md) | 一年前我怎么讲镜头紧张？后来哪条反馈让我改了想法？给我一条这次能拍出来的区别。 |
| [核对微信约定](FIRST_RUN.md#从微信核对约定) | 从我指定的聊天导出里查「东门」。谁先提的，后来有没有改地点？列出前后两次的时间和出处，等我确认。 |
| 理清一个项目 | 从两次会议里找出已经敲定的三件事。谁还没答复？起草一封跟进邮件。 |
| 建自己的知识库 | 从我选的文件夹里按主题整理笔记。观点冲突时把两处原文放在一起，链接回原件。 |
| 带着经验做下一件事 | 以后给客户的行前通知，末尾单列没确定的事。下一场也按这个标准写。 |

**微信怎么接？** 把已保存的合并转发 ZIP、聊天记录 TXT 或微信流笔记交给本机助理，按事项关联。以后直接问「当时怎么说的，后来改了吗？」每次查询都回到原件。聊天窗口、官方迁移备份、图片和语音没有自动接入。

**资料与费用**　 脚本只在本地处理，私库和原件快照留在你的电脑。桌面 AI 可能把交给它的内容传给所用模型，请先选择允许处理的材料。脚本不需要 API 密钥。小样本可直接请桌面 AI 核对原文。换说法初筛可选本机中文 BGE，需单独准备模型和依赖。模型、账号或第三方服务的费用由你使用的工具决定。自动批量整理需要 Python 3.10+，没有时可先用文件工具完成一件事。支持 UTF-8 文本及 DOCX、XLSX、PPTX 的可提取文字。文字型 PDF 可选用本地 pypdf，默认关闭。图片、扫描页和影音需要另外取得可读文本。

[AI 操作指南](FIRST_RUN.md) · [虚构约拍示例](examples/README.md) · [部署与回退](DEPLOYMENT.md) · [版本记录](RELEASE.md)

---

# Obsidian AI Project Management

A portable Agent Skill for using an Obsidian vault as the canonical project context for AI work.

It gives an agent a small, auditable workflow:

```text
project card -> 2–3 current evidence files -> one judgment -> one artifact -> verification -> result receipt
```

The package is designed to work with Codex, Claude Code, and other agents that support the open Agent Skills format. It does not require a particular router, dashboard, model provider, or second project database.

## What it includes

- bounded context and progressive disclosure;
- a canonical project-card contract;
- a portable context package and result receipt;
- temporary four-file change packages for high-impact work;
- a source → candidate → reviewed asset → application knowledge pipeline;
- a dependency-free executable `init → ingest → review → query → record-result`
  canary loop with private raw snapshots and cited receipts;
- a bounded first-run `profile_scan.py` that discovers common document roots,
  previews scope, excludes sensitive/cache paths, extracts text from Markdown,
  text, JSON/CSV/YAML/HTML and common OOXML documents, and builds reviewable
  personal-background/project-map candidates;
- a research-backed knowledge-base methods baseline covering PARA, Zettelkasten,
  local-first vaults, hybrid retrieval, context layers, review queues, and
  graph/RAG boundaries;
- an optional source-ingest adapter for local files, Feishu, Baidu Netdisk, and document parsers;
- a dependency-free WeChat Moments JSON/JSONL adapter that stages private, unreviewed Obsidian candidates;
- provenance, freshness, contradiction, and token-budget retrieval guidance;
- a dated GitHub and public X/Twitter community-research snapshot;
- privacy and host-adaptation guidance;
- source attribution for Spec Kit, OpenSpec, Superpowers, and Agent Skills.

## Optional developer installation from this checkout

Requirements: Git and Python 3.10 or newer. The package uses only the Python
standard library; the version requirement is for validation and the local
knowledge-loop runner.

```bash
cd obsidian-ai-project-management
cat VERSION
python3 --version
scripts/verify.sh
scripts/install.sh \
  --target "$HOME/.codex/skills/obsidian-ai-project-management"
```

For Claude Code, use
`"$HOME/.claude/skills/obsidian-ai-project-management"` as the install target.
If upgrading, add `--replace`; the previous copy is moved to a timestamped
backup. The installer does not edit host configuration or restart the agent.
After installation, start a new agent session and explicitly ask it to use
`obsidian-ai-project-management` with one selected Markdown folder. Confirm the
Skill is loaded before asking it to ingest personal material.

Then configure the host adapter with the user's Obsidian vault root and
project-card directory. Start with one real project card and one current
evidence file before enabling automatic routing or writeback. The skill does
not assume that a host exposes a checkpoint command; without one, it returns a
proposed payload for review.

The smallest context package looks like this:

```yaml
context_version: 2
project_card: "/path/to/vault/projects/example.md"
owner_project: "Example project"
intent: "Continue the current project"
requested_artifact: "One visible result"
acceptance:
  pass: "The result can be opened and verified"
writeback: "checkpoint_preview"
```

## First Run: Build Personal Context

For a zero-setup friend workflow, use the bounded profile scanner. It looks
for common document roots under the user's home directory (Desktop, Documents,
Downloads, Pictures, Obsidian, and AI workspace), plus any explicitly supplied
folder. It shows a private scope preview before it reads document contents.

```bash
python3 scripts/profile_scan.py plan \
  --workspace /path/to/private-staging/profile
python3 scripts/profile_scan.py status \
  --workspace /path/to/private-staging/profile
```

Inspect `scan-plan.json` and its root/count summary. After the person confirms
the scope, collect the selected sources:

```bash
python3 scripts/profile_scan.py collect \
  --workspace /path/to/private-staging/profile \
  --confirm-scope
```

This reuses the existing immutable raw/candidate staging loop and writes two
unreviewed candidates: a personal-background candidate and a project-map
candidate. It excludes credentials, `.env` files, SSH/Keychain/browser/WeChat
data, caches, binaries, and oversized files by default. DOCX/PPTX/XLSX visible
text is extracted locally with the standard library; PDF and image files are
reported in the preview as metadata-only and are not parsed in this release.

Read both candidate files, then approve them together:

```bash
python3 scripts/profile_scan.py review-profile \
  --workspace /path/to/private-staging/profile \
  --decision approve \
  --confirm
python3 scripts/profile_scan.py context \
  --workspace /path/to/private-staging/profile \
  --context-budget 12000
```

The scanner produces source-cited drafts and heuristic categories; it does not
replace the agent's synthesis. Have Codex read the source candidates in batches,
correct the personal background/project map using evidence, and show the draft
for a human accuracy check before approval. To make future Codex sessions
automatically discover the approved profile, install a managed pointer into
the user's global Codex instructions after approval:

```bash
python3 scripts/profile_scan.py install-codex-context \
  --workspace /path/to/private-staging/profile --confirm
```

This preserves existing `~/.codex/AGENTS.md` rules and creates a timestamped
backup. To remove only the managed block later:

```bash
python3 scripts/profile_scan.py remove-codex-context --confirm
```

Approval creates the stable private files
`knowledge/profile-context.md`, `knowledge/project-map.md`, and
`knowledge/profile-context.json`. A later Codex turn should read the bounded
`context` output together with the current canonical project card. The context
pack contains source citations and unknowns; it does not replace a current
project card or the user's latest instruction. The package never edits the
original files or writes the host's canonical Obsidian Vault automatically.

For source collection, read [references/ingest-adapter.md](references/ingest-adapter.md)
and use the sibling `obsidian-knowledge-ingest` adapter. It stages manifests and
candidates without changing the canonical vault. Connector OAuth, parser
dependencies, and platform scopes remain explicit host configuration.

For architecture decisions, read
[references/methods-benchmark.md](references/methods-benchmark.md). It records
what mature personal-knowledge and RAG projects actually do, which parts this
Skill adopts, and which heavier components stay deferred until a real canary
proves they are needed.

For the latest public ecosystem comparison, read
[references/community-research-2026-09-30.md](references/community-research-2026-09-30.md).
GitHub stars, README claims, and public social posts are discovery signals;
they do not replace a clean friend-vault canary.

## Run The Functional Canary

The repository now contains a small runnable loop that proves the core
knowledge lifecycle without installing a vector database or sending files to a
cloud service:

```bash
python3 scripts/knowledge_loop.py init --workspace /path/to/private-staging
python3 scripts/knowledge_loop.py status --workspace /path/to/private-staging
python3 scripts/knowledge_loop.py ingest \
  --workspace /path/to/private-staging \
  --source /path/to/explicit/source-folder \
  --label friend-vault
```

Review one emitted file under `candidates/`, then approve it explicitly:

```bash
candidate_path="PASTE_ONE_FULL_CANDIDATE_PATH_HERE"
python3 scripts/knowledge_loop.py review \
  --workspace /path/to/private-staging \
  --candidate "$candidate_path" \
  --decision approve \
  --summary "人工确认的可复用结论"
```

Replace the variable value with one complete path from the `candidates` array
printed by `ingest` (for example, `candidates/<filename>.md`). Do not prepend
`candidates/` a second time.

Query approved assets and record whether the result was useful:

```bash
python3 scripts/knowledge_loop.py query \
  --workspace /path/to/private-staging \
  --query "来源正文中出现的关键词"
python3 scripts/knowledge_loop.py record-result \
  --workspace /path/to/private-staging \
  --receipt receipts/query-<id>.json \
  --project "当前项目" \
  --result "实际采用后的结果" \
  --result-observed unknown \
  --decision-changed unknown \
  --human-usefulness unknown
```

At any point, `status` is a read-only view of the next lifecycle step. The
same result is available as `next`; neither command creates a workspace or
changes the manifest. A new workspace reports `init`, an ingested candidate
reports `review`, an approved asset reports `query`, and an unrecorded query
receipt reports `record-result`.

The `knowledge_loop.py` runner still reads an explicitly selected file or
folder, while `profile_scan.py` provides the bounded common-root discovery
entry point above. Both keep raw snapshots and candidates private and do not
modify canonical Obsidian notes. Check the query receipt's citations before recording an outcome; set
`human-usefulness` to `useful` or `not_useful` only after a person judges the
result. The agent can summarize and categorize selected sources into
reviewable candidates; the runner itself preserves source text and does not
autonomously summarize it. Keep the staging workspace separate from the
canonical vault. Start with a small, non-sensitive folder and expand only
after reviewing the first results. This is a bounded profile scan, not an
unrestricted full-disk reader; the live-WeChat reader, semantic index, graph
backend, OCR, and automatic canonical writeback are not silently enabled.

For a user's own exported WeChat Moments, use the portable adapter:

```bash
python3 scripts/moments_to_candidate.py \
  --input /path/to/moments.json \
  --output-dir /path/to/private-staging/wechat-moments \
  --self-name "Your nickname"
```

It accepts exported JSON or JSONL and emits a normalized JSONL file, a
SHA-256 manifest, and an unreviewed candidate Markdown note. See
[references/wechat-moments.md](references/wechat-moments.md) for the current
GitHub source matrix and the boundary between an export tool and this Skill.
Raw WeChat databases, running-process extraction, and automatic canonical
vault writes are intentionally outside the portable package.

Validate a checkout with the included command:

```bash
scripts/verify.sh
```

GitHub Actions additionally runs Anthropic's upstream Agent Skills validator
from a pinned source and verifies its SHA-256.

For a dependency-free local check and an explicit host install with a
timestamped replacement backup, use [DEPLOYMENT.md](DEPLOYMENT.md):
`scripts/verify.sh` and `scripts/install.sh`.

## Privacy

The public package contains placeholders only. Keep personal vault paths, customer information, credentials, local service URLs, and host-specific commands in a separate ignored adapter.

## License

This integration package is released under the [MIT License](LICENSE). The
upstream projects listed in the attribution table keep their own licenses; see
[references/source-methods.md](references/source-methods.md) and check each
upstream repository before copying code or extending this skill.

## Before Publishing A Vault Adapter

Keep private vault paths, customer information, credentials, local service
URLs, and host-specific commands in an ignored adapter such as
`private-adapter/`. Publish this portable package separately from any personal
Obsidian vault. Run the skill validator and a repository-wide secret/path scan
before pushing.
