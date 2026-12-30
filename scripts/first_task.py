"""One optional cue for the host AI. No conversation text, model call, or saved interview."""
from __future__ import annotations

GUIDE = "FIRST_TASK.md"
KNOWN = ("role", "need", "output", "ready")
SOURCES = ("unsure", "oral", "private", "files", "selected", "provided")


def cue(*, known=(), materials="unsure", stuck=False, returning=False):
    """A signal describes the current conversation only. It never authorizes file access."""
    have = set(known)

    def step(mode, hint, question=None):
        return {"mode": mode, "question": question, "instruction": hint}

    if "ready" in have:
        return step("draft", "已有足够信息。直接交可用的第一版，不再访谈，不额外读文件。")
    if not have and returning and not stuck and materials == "unsure":
        return step("return", "按 .tools/FOLLOW_UP.md 接续，别重问背景。",
                    "今天想接着做一件事，还是从最近在忙的事聊起？")
    if not have.intersection(("need", "output")):
        if materials in ("files", "selected", "provided"):
            return step("purpose", "先弄清这些材料要帮本人解决什么，暂不读取文件。",
                        "看完这些材料，你最想解决哪一个问题？")
        if stuck:
            return step("example", "换一个具体场景。仍想不到时给两个贴近生活的小选择，允许先停下。",
                        "回想一下昨天，哪件事让你觉得“怎么又得弄一遍”？")
        if "role" not in have:
            return step("role", "工作、学习、生活都可以，不需要职位或公司名。",
                        "你最近主要在忙什么？说件日常小事就行。")
        return step("need", "结合本人刚说的经历给一两个具体例子。",
                    "这里面有什么事，你最近已经重复做了好几次？")
    if "output" not in have:
        return step("output", "根据困难，先提议一件今天就能用的成果。用本人说过的词替换泛称。",
                    "我先把最费时间的那一步做给你看，行吗？")
    if materials == "files":
        return step("select", "只选最相关的一份。提到材料不等于同意看文件名或正文。",
                    "想先选哪份？选好我先给你看范围，等你确认再打开。也可以只说要点。")
    if materials == "selected":
        return step("preview", "核实列文件信息的授权。只对本人选定的范围做 plan，展示范围后另获同意才 build。")
    if materials in ("oral", "private", "provided"):
        return step("fact", "只用已给的信息。只追问一个会改变结论的事实，能留待定就先做。不要再索取文件。")
    return step("materials", "说明缺哪条信息。有口述就可以做，不要求先整理资料。",
                "手边有能用的一句话、旧稿或记录吗？没有也可以直接讲。")


def after_setup(reused):
    return {
        "guide": ".tools/" + GUIDE,
        "when_unspecified": cue(returning=reused),
        "auto_library": "请求自动建库时先用 auto-library 预览，说明范围与留存，等一次同意后执行。已入库用 resume 查证。",
        "external_files": "列文件名后先说只预览不打开。本人选好后只做 plan，等下一次同意才读正文。",
        "if_task_given": "先用已有信息。能做就做，缺关键事实只问一个。不要让本人再选一遍。",
    }
