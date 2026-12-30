# 在 Windows 上搭建

直接把下面这句话发给能操作本机的桌面 AI。

~~~text
请把 https://github.com/777cjk/obsidian-ai-project-management 在我的 Windows 电脑上搭好，按 START.md 操作。请你自己完成下载和检查，先不扫描私人文件，搭好后带我做第一件事。
~~~

## 给执行的 AI

按 [START.md](START.md) 先取完整 main 源码，优先用已有的 Python 3.10+ 运行 `scripts\start.py`。无需用户手动下载安装包、打开 PowerShell 或改变系统执行策略。默认不装全局技能。没装 Git 可以由你下载 ZIP 并解压。没有可用解释器时先解释缺口，得到同意后再协助安装。

若用户明确要求验证传统 Windows 入口或单独安装技能，才使用 [Windows 专项说明](DEPLOYMENT.md#windows-powershell)。提前确认目标路径和宿主，不重复建库，不自动替换旧技能。

成功后从返回的工作区读取 `AGENTS.md`、`.tools\FIRST_RUN.md`，只打开本次任务获准内容。已有任务就做出第一稿并在新进程里找回，未提供任务时，按 `.tools\FIRST_TASK.md` 从最近在忙的事开始，一次只问一件。Obsidian 可选。
