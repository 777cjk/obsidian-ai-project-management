# 个人 AI 助理　0.12.0-rc2 · 本地候选

把手边一件事交给 AI，拿到一份能打开的成果。明天换个对话，找到正确的那一稿。到周末，再看哪些真的用上了，哪些做法值得留下。

## 第一次用

**已有「我的助理」空白包**　完整解压到一个独立的本地位置，别合并旧目录。双击里面的「开始使用.html」，用已登录、能操作本机文件的桌面 AI 打开外层「我的助理」。Obsidian 可选，只打开内层「我的知识库」。

**手里是这份源码**　让桌面 AI 打开包含 VERSION 的文件夹，复制下面一段。这个版本保留在候选包里，先别用旧的 GitHub Release 覆盖它。

> 请读这个文件夹的 AGENTS.md 和 FIRST_RUN.md，确认版本为 0.12.0-rc2。先检查是否有已有工作区，没有再在源码外建好「我的助理」，打开知识库首页。先用口述试一件事，不扫描电脑。我准备办一场读书分享会，周五晚七点，地点待定。写一份邀请并保存，先别发。给我能打开的草稿和下次继续的话。

接着说「改到周六，时间不变，另存一版」。在「我的助理」新开对话，只说「继续读书分享会，打开最新稿，还有什么没定？」。**看它能否打开周六那一版，指出地点待定，并保留周五初稿。**

只有网页聊天时，在「开始使用」切到「网页聊天」。试写后手动存下新版和交接，下次一起贴回。网页模式无法代你盘点电脑或核对本机版本。

## 明天和下周怎么用

- **记住我的重点**　「这周的目标是完成试讲。平时每天有 20 分钟。先给我看你准备记住什么。」以后随时可以说「让我看看你记了什么，去掉时间限制」。
- **帮我选一件**　「今天我只有 15 分钟。看看已经登记的事，先做什么？能直接做的先帮我起草。」有明确的近期截止时间和估时，助理才更好判断。等回复或资料有问题的会单列。
- **用结果改进**　「上次的邀请我用了，朋友说待定的地方一眼就看明白了。以后其他活动也这样写。」由你确认哪一版用过、哪条做法值得复用。周末问「过去七天，哪些草稿用过？我接下来练什么？」每件事看当前这一稿，旧版记录仍保留。

## 接下来，选你手边的一件事

| 想做什么 | 直接对助理说 | 到哪里看 |
|---|---|---|
| 整理电脑 | 先列出可以盘点的个人文件夹，等我选。只按文件信息分类，先别读正文。 | 电脑清单 |
| 整理知识 | 用我选的两份资料查这个问题。给我两段有出处的原话和一处分歧。 | 资料地图、主题 |
| 推进项目 | 用项目框架做活动，目标是让报名的人知道怎么来。验收时要看时间、地点和待定项。 | 事项、成果 |
| 收工复盘 | 今天做完了什么？有什么还在等回复？明天只给我留一件事。 | 框架、继续工作 |

清单按后缀分成文档、表格、演示、图像、视频、音频、压缩包、代码和其他。主题根据名称推测，原件留在原处。主要范围是你确认的个人目录。其他盘可另选文件夹。系统、隐藏的顶层目录、链接、凭证和部分应用目录会跳过，访问失败会提示。**盘点只列信息，选中文件并再次同意后才会在本机保存原件快照和可读摘录。** 文件名也可能涉及隐私。桌面 AI 可能把它看到的内容交给所用模型。

换对话时靠本地项目记录、版本和按需检索找回上下文。若有同名场次、原件修改或相互矛盾的待办，先停下来核实。没有后台常驻或无限记忆。脚本需要 Python 3.10+，核心流程无额外依赖，不要求 API 密钥。没有解释器时可以口述做普通草稿，自动检索和版本核对尚不可用。文字 PDF 可选 pypdf，图片和影音只盘点文件信息。

[给桌面 AI 的操作说明](FIRST_RUN.md) · [Windows 源码配置](WINDOWS_SETUP_PROMPT.md) · [已有库、升级和回退](DEPLOYMENT.md) · [两次改稿验收](examples/接续演练.md) · [版本记录](RELEASE.md)

<details>
<summary>旧题新答、创作记忆和微信导出</summary>

「上次拍照时，手不知道往哪儿放，我是怎么引导的？」选几篇自己的作品交给助理。它会回查原话，分清哪版有发布记录、哪版只有草稿，再给出一个下次能试的问题。即使问法和旧稿没有相同关键词，桌面 AI 也能按页读原文，核对每句引文的出处。试拍之后，你可以把反例和改动留给下一次对话。

[用两份虚构作品试一次](examples/创作记忆.md) · [看旧任务如何接续](examples/接续演练.md)

[看建议的选择依据与暂缓方式](FIRST_RUN.md#接续时只提一件事)

**微信怎么接？** 把已保存的合并转发 ZIP、聊天记录 TXT 或微信流笔记交给本机助理，按事项关联。以后直接问「当时怎么说的，后来改了吗？」每次查询都回到原件。聊天窗口、官方迁移备份、图片和语音没有自动接入。

</details>

<details>
<summary>开发者说明、可选工具与旧版个人档案</summary>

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

## Optional legacy profile for a separate staging area

For a separate, opt-in personal profile only, the legacy scanner looks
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

</details>
