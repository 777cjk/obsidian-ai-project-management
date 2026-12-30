# 0.12.0-rc12 · 自动建库后的项目接续

- 修复只说“我回来了”时，已保存的通用资料依据被误报缺失的问题。只核对该事项上次匹配或引用过的通用资料版本。来源变化时仍暂停旧安排。
- 原版 rc11 可在工作区备份副本上升级，已有笔记和工具备份保留。

# 0.12.0-rc11 · 一次授权自动建库

- 首页两行交给本机 AI。搭好后展示可选范围，同意后在同一任务内自动扫描、分类、分批提取文档文字。原件不动。只列清单、逐份选择和口述仍然可用。
- 从资料地图检索出处，用待核对的线索主动聊第一件事。个人背景仍由本人确认。中断可接续同一份清单，不自动扫描新文件。
- 支持从原版 rc10 的备份副本升级。保留旧版笔记和手写指引，已有工作区使用新版 .tools/FIRST_RUN.md 查看自动建库步骤。

# 0.12.0-rc10 · 桌面 AI 连续保存与换客户端接续

- 在选好的空文件夹内准备工作区，免去对上级目录的写入要求。macOS 优先用 ditto 解压中文模板。补充授权被拒、未发出的消息和换客户端时的接续步骤。
- 写入改用系统文件锁。进程退出自动释放，保存后无需删除临时锁目录。遇到旧版残留标记仍停止写入，不自动清除。
- 原版 rc9 支持在备份副本上预览升级。不要用不同版本同时写同一个工作区。

# 0.12.0-rc9 · Windows 中文资料与换对话接续

- 让 Windows PowerShell 5.1 默认读取的工作区指引显示中文。带空格、方括号的路径按原样处理。
- 已确认的文本资料和已有稿件支持带字节序标记的 UTF-16。保留来源原始字节，确认后才识别编码。无法识别时保留原件，不猜编码。
- 已授权给具体事项的简短通知，最多保留六行线索，减少漏掉第二行随身物品或最后一行待定安排的情况。
- 支持原版 rc8 工作区副本升级。保留旧库自定义的 AGENTS.md，接续时可查新版 .tools/FIRST_RUN.md。

# 0.12.0-rc8 · 选完文件先预览，重启后仍能找回稿件

- 把选中文件后先展示范围、再单独确认的步骤移到 AI 工作区入口。预览只核对文件信息，不读选中原件的正文。
- 部分原件的设备编号改变时，单个事项可先找回已核对的本地稿件。暂停旧行动，重新获得许可并核对前不采用该来源。
- 支持在原版 rc7 副本预览升级。手改入口保留，升级后可从 .tools/workspace/AGENTS.md 查看新版指引。

# 0.12.0-rc7 · 从一个链接开始，换个对话还能找到原稿

- 只发网址时先确认是否搭建，默认不扫描。搭建和留稿回执提供能在新对话使用的接续提示，指向外层工作区。
- 只记得事项名中间几个字也能找候选。确认前不读候选稿件、不另建事项。活动时间与行动截止分开处理。
- 支持在原版 rc6 副本预览升级，保留个人笔记和手改入口。已有入口需要新指引时，让 AI 读新版工作区的 .tools/FOLLOW_UP.md。

# 0.12.0-rc6 · 一套模板和只记进度

- [工作区原件](assets/workspace/) 直接给人和 AI 阅读。首次搭建、空白包、纯 Markdown 共用三套框架。
- 只改事项进度可保留现用稿与反馈。周回顾分开列示进度与稿件，等待、暂停和完成状态需明确恢复。
- 支持在原版 rc5 副本预览升级，列明缺页，同意后只补缺项。旧首页、框架和手写笔记保留。

# 0.12.0-rc5 · 回来时继续做事

- 在同一工作区说“我回来了”，桌面 AI 按 [回访指引](FOLLOW_UP.md) 接着最新稿做一步。用已登记的日期判断何时整理和回顾，明确任务、时间和当天截止优先。
- 允许后可在「主题」单独留一页带出处的资料清单，或仅记录这次看过的日期。先预览再写，拒绝可以只在聊天里看。
- 周回顾按当前版本的实际反馈提出一条改进。同类任务复用本人确认的工作标准，不把一次反馈自动升级为习惯。
- 新工作区和空白包以 Markdown 为入口，继续用你现有的 AI 对话。原版 rc4 支持在副本预览升级，旧版手写说明和欢迎页不覆盖。升级后可直接让桌面 AI 读 .tools/FOLLOW_UP.md。

# 0.12.0-rc4 · 搭好后做第一件事

- 搭建完成后，桌面 AI 按 [首件事对话指引](FIRST_TASK.md) 直接开口。没方向从具体经历聊起，已有任务直接做，手上有资料先定用途和范围。示例演练由本人选择。
- 工作区内置对话指南和只读 `guide` 提示。日常职责可由本人预览、确认及清除，默认不记录访谈。
- 原版 rc3 可以在副本预览升级。原来的首页、自定义指令和欢迎页保持原样，新指南在 .tools 里。

# 0.12.0-rc3 · 仓库链接搭建试用版

- 给能操作本机的 AI 一条仓库链接和搭建意图。按 [搭建指引](START.md) 自动获取源码，使用已有 Python 3.10+ 建库和自检，无需全局安装。
- 新建工作区带「开始使用.html」。临时样本独立验证保存、改稿和新进程接续，不进入用户事项。重复运行优先复用，旧版或有改动时保留现场。支持原版 rc2 副本预览升级。
- 这份变更记录对应主分支代码。GitHub Releases 列表采用独立发布节奏。自动化测试不能替代真人首周体验。

# 0.12.0-rc2 · 本地候选

- 新入口包含桌面和网页两种方式，邀请示例分初稿、改时间和新对话找回三步。工作区只由桌面模式操作。
- 只匹配到一个较长事项名时也先请本人确认。支持逐项确认、修改和清除个人目标、时间和偏好。
- 事项可登记状态、截止和估时。day 只推荐一件，手改或资料冲突先复核。week 区分当前稿的登记和实际采用，feedback 记录具体版本的本人反馈。
- 同类工作标准可逐条增补和停用，活动通知可查到既有的行前通知做法。原始资料、旧稿和历史标准保留。
- 支持在副本核验原版 rc1 工具再升级。尚未通过干净 Windows 或真人首周体验验收。

# 0.12.0-rc1 · 本地候选

- 从源码生成可直接打开的空白工作区。首页提供项目、主题、复盘三份可修改框架。
- 获准后先列个人目录。电脑清单按九类分页，仅元数据，与正文导入分开。
- 目标和验收随改稿保留。换对话先读简报。共名有多场先选，改动后暂停，匹配来源超过十份可继续翻页。
- 修正了首用示例保存时漏传成果类型的问题。旧工作区升级先在副本预览，保留原件。
- 尚未通过干净 Windows 桌面真人验收。不要用其他版本的自动测试当作这版的结果。

# 0.11.0 候选 · 换对话后找回正确的稿件

- 首次和后续保存均需要同事项、同类型的 `resume` 版本。上次稿件的实际内容、事项名和工作标准参与版本核对。旧脚本需补传 `--revision`。
- 依据本地事项卡当前及历史链接检查成果归属。连续手改会使旧版本失效。是否已写入只核对最新条目，手改内容保留在历史里。
- 目录或工作标准出错时，单独报告已经写入的事项。新增 `reindex` 命令，仅重建「继续工作」目录。[结果与恢复](FIRST_RUN.md#保存后如何判断结果)
- 支持在工作区副本上从三种已核对的原版 0.10.0 工具组合升级。保留原工具与笔记。[部署与回退](DEPLOYMENT.md)

# 0.10.0 · 查微信里的原话和后续更正

- 同一事项可以关联多份合并转发 ZIP、原生 TXT 和微信流 Markdown。按时间查看关键词、相邻消息和原件编号。导出来源变化会暂停旧建议，解除不会删除原件。
- 微信只读查询与作品、知识库结果分列，默认不展示聊天正文。支持从原版 0.9.0 升级。操作见[微信回查](FIRST_RUN.md#从微信核对约定)。
- 仅限指定导出的文字。客户端登录、全量聊天同步、迁移备份和媒体识别均不在这个工具内。

# 0.9.0 · 接续创作时，先给一件今天能做的事

- 按本次交接、复盘和发布记录选择一项。给出原句、历史快照、缺口、下一步和停止条件。允许桌面 AI 给同一版本补充已核对的外部摘录。
- 可按本机日期暂缓、结束本次动作、停止提醒这版正文或恢复。只有接续时读取，无后台通知。选择与延期机制参考 [Obsidian Repeat](https://github.com/prncc/obsidian-repeat-plugin)，无需安装插件。
- 修复长清单中早期的任务冲突被摘要截掉的问题。多篇作品指向不清、已经结束或未来的反馈不会触发建议。
- 支持从未修改的 0.8.2 工具升级，保留旧工具和笔记。操作与回退见 [首次使用](FIRST_RUN.md) 和 [部署](DEPLOYMENT.md)。

# 0.8.2 · 口语提问时直接读原文

- 创作查询在排序结果之外附上有界的原文页。未匹配时也能逐篇读回。长文可以接着翻页，保留作品版本和字符位置。
- 增加连续引文核对。来源或版本变化、引文错配、存在待复核项时都会停下。只核对原句，回答仍由桌面 AI 根据上下文判断。
- 0.8.1 旧工作区可在备份副本上升级，无需重导。详见 [首次使用](FIRST_RUN.md)。

# 0.8.1 · 看得懂的资料地图

创作导出的摘要在资料地图和默认对照页展示标题与正文，保留原件行号。支持从原版 0.8.0 工作区副本升级，旧摘要刷新见 [首次使用](FIRST_RUN.md)。

# 0.8.0 · 创作记忆

- 新增只读 `recall`。只在指定事项的创作导出内查询，给出原句、版本、发布记录和有时间的指标。重复帖子、错版反馈、变动原件会提示复核。
- 五篇以内让 AI 逐篇找依据。可选离线中文模型仅用于排序。相似度无法判定是否讲过一件事。
- 省略问题时提示一项待复盘的作品。新稿仍经原流程保存，复盘选择由本人明确确认。没有后台推送、平台登录或自动发布。
- 兼容原版 0.6.0、0.7.0、0.7.1 工作区副本升级。见 [练习](examples/创作记忆.md) 和 [部署与回退](DEPLOYMENT.md)。

# 0.7.1 · 长记录回查

- 修正单份材料命中超过 3 行后，后文被忽略却没有提示的问题。默认显示前 3 行和后 2 行，每份附命中数、省略数和过长行号。资料对照页标出需要补读的内容。
- `resume --match-page 1` 起按原文顺序逐页读。翻页时优先核对来源版本和缺口。关键词检索会提示范围内无法复核的通用资料。
- 可在完整备份的副本上从原版 0.6.0、0.7.0 预览升级。未增加网络连接、后台索引或模型依赖。

# 0.7.0 · 个人 AI 助理整合试用版

- 同一入口可关联指定项目卡、已审核知识和已批准的个人背景。版本变化或资料撤回时重新核对，原库保持只读。
- 读取配套采集清单和允许的原件。支持本机文件、飞书妙记已导出逐字稿、百度已下载文件。可选 pypdf 提取文字型 PDF。
- 同名事项用独立全名和目录。多次登记的资料可一起刷新。接续时对照全部命中来源的版本，新增答复和覆盖缺口会暂停旧催办。明确改期可生成带出处的待核对草稿。
- 对原版 0.6.0 的工作区可先预览工具升级，保留原工具和笔记。没有自动迁移旧主库或联网发送功能。

# 0.6.0 · 个人 AI 助理

- 新增中文首用流程、独立私库、按主题跨目录检索和可重用的本地工具。
- 引用原件和提取行，区分变动、漏读、手改与已确认标准。新增 brief 主题对照页、同一任务完成状态对照、成果改版和失效依据提醒。资料摘录按规则生成，语义归纳和成品由使用者的 AI 完成。
- 延续原命令。旧版扫描器使用 --source 时仍会附加默认目录，限定范围请用 --only-sources。新入口默认仅选指定目录。
- 源码试用版。尚无全新 Windows 和 Mac 整机、首次账户登录与真实新手的完整验收。不含付费服务、常驻任务或对外发送。

# obsidian-ai-project-management v0.5.0

Version: `0.5.0` (`v0.5.0`).

## Feature Changes

- Added the bounded `scripts/profile_scan.py` first-run entry point for common
  Desktop/Documents/Downloads/Pictures/Obsidian/AI workspace roots.
- Added private scope previews, credential/cache/browser/WeChat denylist rules,
  file and byte budgets, and an explicit `--confirm-scope` collection gate.
- Added dependency-free visible-text extraction for DOCX, PPTX, and XLSX.
- Added source-cited, unreviewed personal-background and project-map
  candidates, an explicit profile approval gate, stable private
  `profile-context` assets, and bounded read-only Codex context output.
- Added 6 focused scanner tests covering scope preview, privacy exclusion,
  Office text extraction, discovery-budget limits, plan tampering, replaced
  roots, approval, and context output.
- Hardened collection against changed scan plans, directory-root replacement,
  and file/root identity drift between preview and collection.

This release keeps the v0.4.3 source/candidate/review/query/receipt loop and
does not claim friend-machine usefulness until a real canary is observed.

The profile scanner is bounded and local: it does not read passwords, browser
profiles, Keychain, raw WeChat databases, or the entire disk; it does not use
cloud APIs or write canonical Obsidian notes automatically.

---

# Previous v0.4.3 Notes

## Patch Changes

- `status` and `next` now fail closed when manifest entries/history contain
  non-object values, or when query application history contains malformed
  events.
- Markdown application history uses an internal marker so a result containing
  `## Application History` is preserved when later results are appended.

This patch supersedes v0.4.2 without rewriting its published tag.

## What Changed

- Added read-only `status` and `next` commands so a first-time user can see
  whether to initialize, ingest, review, query, or record an application
  result without changing the workspace.
- Hardened the local loop against source/workspace overlap, stale source
  records, ambiguous scopes, unbounded snippets, partial ingest, and lost
  application history.
- Added a dated public GitHub and X/Twitter research snapshot with explicit
  adoption and deferral decisions.

The clean-room friend-vault canary remains the human usefulness gate for this
release; local tests do not promote it to a product-success claim.

## Included

- Portable Agent Skill for Obsidian-backed project context and progress.
- Canonical project-card, bounded-context, verification, and result-receipt
  guidance.
- A source-to-asset pipeline that explicitly treats imported material as
  untrusted evidence, preserves provenance, and separates reviewed assets from
  project application results.
- Updated reuse guidance for the official Feishu CLI, Obsidian Web Clipper,
  and read-only configured Obsidian MCP access.
- Host adaptation, installation, and rollback instructions.
- Dependency-free WeChat Moments JSON/JSONL staging adapter with owner-only
  filtering, deduplication, private normalized output, SHA-256 manifest, and
  unreviewed Obsidian candidate generation.
- GitHub Moments exporter findings refreshed: the historical Apache-2.0 pin is
  distinguished from the current license-unverified HEAD; its decryptor uses
  pre-acquired keys, and no third-party extraction or decryption code is bundled.
- Research-backed knowledge-base methods baseline covering PARA, Zettelkasten,
  local-first Markdown vaults, hybrid retrieval, context layers, review queues,
  query receipts, and explicit GraphRAG/vector-database boundaries.
- Dependency-free `scripts/knowledge_loop.py` canary loop: explicit local
  ingest, immutable raw snapshot, unreviewed candidate, explicit review,
  deterministic keyword query with citations, and application result receipt.
- First-run installation instructions now cover cloning a published tag,
  Python prerequisites, host skill paths, and loading the Skill in a fresh
  agent session; ingest output lists candidate paths directly.
- Owner-only normalized output by default, explicit non-owner opt-in, and
  collision-safe staging that refuses to overwrite existing output files.
- Unattributed records, including the companion bridge's `未知作者`
  placeholder, are excluded by default. `--assume-self` applies only to
  unattributed records and does not override known other authors.
- Background synthesis instructions requiring dated record citations and a
  separate unreviewed knowledge candidate.
- GitHub Actions checks for repository hygiene and Anthropic's pinned Agent
  Skills validator.

## Validation

```bash
scripts/verify.sh
```

The CI workflow fetches the upstream validator at a pinned commit, checks its
SHA-256, and runs it as part of `scripts/verify.sh`.

## Scope

This release contains the portable Skill, its executable local canary loop, and its documentation. It does not
include a configured user's Obsidian vault, credentials, platform OAuth
connections, raw WeChat databases, or a running-process extractor. The sibling
ingest adapter is maintained and installed separately.
