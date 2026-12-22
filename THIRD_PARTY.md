# Third-Party Attribution

This package is an original integration layer. It does not bundle, vendor, or
modify the upstream repositories listed below. The links record methods that
were read and adapted at the workflow level; each upstream project remains
under its own license and terms.

- [GitHub Spec Kit](https://github.com/github/spec-kit)
- [OpenSpec](https://github.com/Fission-AI/OpenSpec)
- [Superpowers](https://github.com/obra/superpowers)
- [Agent Skills](https://agentskills.io/)
- [claude-obsidian](https://github.com/AgriciDaniel/claude-obsidian)
- [SwarmVault](https://github.com/swarmclawai/swarmvault)
- [Remember Anything](https://github.com/FrancescoSaverioZuppichini/remember-anything)
- [Agentic Local Brain](https://github.com/agent-creativity/agentic-local-brain)
- [Obsidian Claude PKM](https://github.com/ballred/obsidian-claude-pkm)
- [Obsidian OpenAgent](https://github.com/nikitaclicks/obsidian-openagent)
- [PaperBrain](https://github.com/DannyWANGD/PaperBrain)
- [OpenViking](https://github.com/volcengine/OpenViking)
- [Hindsight](https://github.com/vectorize-io/hindsight)
- [Mem0](https://github.com/mem0ai/mem0)
- [Letta Code](https://github.com/letta-ai/letta-code)
- [agent-memory](https://github.com/tigerless-labs/agent-memory)
- [Dataview](https://github.com/blacksmithgu/obsidian-dataview)
- [larksuite/lark-openapi-mcp](https://github.com/larksuite/lark-openapi-mcp) (MIT; optional connector)
- [larksuite/oapi-sdk-python](https://github.com/larksuite/oapi-sdk-python) (MIT; optional connector)
- [baidu-netdisk/mcp](https://github.com/baidu-netdisk/mcp) (MIT; optional connector)
- [gorakhargosh/watchdog](https://github.com/gorakhargosh/watchdog) (Apache-2.0; optional local watcher)
- [docling-project/docling](https://github.com/docling-project/docling) (MIT; optional parser)
- [run-llama/liteparse](https://github.com/run-llama/liteparse) (Apache-2.0; optional parser)
- [microsoft/markitdown](https://github.com/microsoft/markitdown) (MIT; optional parser fallback)
- [ocrmypdf/OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF) (MPL-2.0; separate optional worker)

WeChat Moments source research (no code bundled):

- [Atlasoin/wechat-moments-exporter](https://github.com/Atlasoin/wechat-moments-exporter) (no verified license file; research reference only)
- [lisoleg/wechat-moments-exporter](https://github.com/lisoleg/wechat-moments-exporter) (README claims MIT; no verified license file; research reference only)
- [LC044/WeChatMsg](https://github.com/LC044/WeChatMsg) (README claims MIT; no verified license file in the checked branch; research reference only)
- [qwe11223/wechat-exporter-mac](https://github.com/qwe11223/wechat-exporter-mac) (MIT; external macOS chat exporter, not a bundled Moments connector)
- [yipeng641/WechatExporter](https://github.com/yipeng641/WechatExporter) (closed-source product documentation; external option only)
- [drriguz/wechat_sns_export](https://github.com/drriguz/wechat_sns_export) (current [`master` HEAD `241f69d`](https://github.com/drriguz/wechat_sns_export/commit/241f69dcca230e1894780c1d2c175b7417c47abb) has no verified license; its database decryptor consumes externally acquired keys and the README points to a separate running-process key scanner. Historical commit [`5562ce2`](https://github.com/drriguz/wechat_sns_export/commit/5562ce228c096c754d4d19d26adb483c34661a76) had Apache-2.0; no code is bundled.)
- [BlueMatthew/WechatExporter](https://github.com/BlueMatthew/WechatExporter) (GPL-2.0; external compatibility reference only)
- [caigee-cmd/wechat-insight](https://github.com/caigee-cmd/wechat-insight) (MIT; separate local chat-analysis layer)

Check the current upstream repository before copying code, documentation, or
assets into a derivative project.

## Optional Chinese retrieval

[BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) (MIT) provides the encoder.
The optional [Xenova ONNX conversion](https://huggingface.co/Xenova/bge-small-zh-v1.5)
runs with ONNX Runtime, Tokenizers and NumPy. The package contains no model weights,
tokenizer assets or third-party runtimes. See [deployment instructions](DEPLOYMENT.md).
