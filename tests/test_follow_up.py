"""Fictional return visits through the installed CLI, in a fresh process each time."""
from datetime import date, datetime, time, timedelta
from pathlib import Path
import re
import unittest

import test_first_week as first_week


class FollowUp(unittest.TestCase):
    setUp = first_week.FirstWeek.setUp
    cli = first_week.FirstWeek.cli
    draft = first_week.FirstWeek.draft

    def visit_on(self, first_save, day):
        """Backdate only the first entry of a new fictional card, before any edits."""
        card = Path(first_save["project"])
        start = date.today() - timedelta(days=day - 1)
        stamp = datetime.combine(start, time(12)).astimezone().isoformat(timespec="seconds")
        text, count = re.subn(r"^## \d{4}-\d{2}-\d{2}T.+$", "## " + stamp,
                              card.read_text(encoding="utf-8"), flags=re.M)
        self.assertEqual(count, 1)
        card.write_text(text, encoding="utf-8")

    def feedback(self, project, outcome, note):
        revision = self.cli("resume", "--project", project)["revision"]
        self.cli("feedback", "--project", project, "--revision", revision,
                 "--outcome", outcome, "--note", note, "--confirm")

    def test_start_day_two_budget_and_scope_when_another_matter_appears(self):
        self.assertEqual(self.cli("follow-up")["mode"], "start")
        first = self.draft("海报", "海报初稿", "背景选蓝灰", "核对展期", "--minutes", 15)
        self.visit_on(first, 2)
        today = self.cli("follow-up", "--minutes", 15)
        self.assertEqual(today["mode"], "today")
        self.assertEqual(today["selected"]["project"], "海报")
        self.assertEqual(today["selected"]["next_action"], "核对展期")
        self.assertIsNone(self.cli("follow-up", "--minutes", 10).get("selected"))

        self.draft("花园", "花园记录", "山茶新芽", "测量枝长")
        choose = self.cli("follow-up")
        self.assertEqual(choose["mode"], "choose")
        for detail in ("背景选蓝灰", "核对展期", "山茶新芽", "测量枝长"):
            self.assertNotIn(detail, str(choose))
        named = self.cli("follow-up", "--project", "海报")
        self.assertEqual(named["selected"]["next_action"], "核对展期")
        for detail in ("花园", "山茶新芽", "测量枝长"):
            self.assertNotIn(detail, str(named))

    def test_middle_of_title_offers_only_matching_names_before_selection(self):
        name = "周六旧书交换通知"
        first = self.draft(name, "短版", "活动在一楼", "联系物业")
        self.assertIn(str(self.workspace), first["return_prompt"])
        self.assertIn(name, first["return_prompt"])
        self.draft("招聘", "岗位", "不相关的内容", "确定人数")
        short = ("--project", "旧书交换")
        preview = self.cli("follow-up", *short)
        self.assertEqual(preview["project_candidates"], [name])
        self.assertEqual(preview["mode"], "choose")
        self.assertIsNone(self.cli("resume", *short)["revision"])
        self.assertEqual(self.draft("旧书交换", "误建", "不要串场", "去现场", fail=True)["code"],
                         "project_ambiguous")
        self.draft("周日旧书交换", "群公告", "活动在二楼", "核对另一场")
        for cmd in ("resume", "follow-up"):
            result = self.cli(cmd, *short)
            self.assertEqual(set(result["project_candidates"]), {name, "周日旧书交换"})
            for detail in ("招聘", "一楼", "二楼", "联系物业", "核对另一场"):
                self.assertNotIn(detail, str(result))
        exact = self.cli("follow-up", "--project", name)
        self.assertEqual(exact["selected"]["current_artifact"]["path"], "成果/短版.md")
        self.assertEqual(self.cli("follow-up", "--project", "书")["candidate_count"], 0)
        self.assertEqual(len(list((self.vault / "事项").glob("*.md"))), 3)

    def test_event_time_can_recover_draft_but_cannot_schedule_unverified_action(self):
        saved = self.draft("周六活动", "通知", "下午开场", "问能否 13:30 提前进场")
        self.visit_on(saved, 2)
        check = self.cli("follow-up")
        self.assertEqual((check["mode"], check["review_type"]), ("review", "time"))
        self.assertEqual(check["current_artifact"]["path"], "成果/通知.md")
        self.assertIsNone(check["selected"])
        self.assertNotIn("13:30", str(check))
        self.draft("家务", "清单", "个人安排", "明天联系")
        self.assertNotIn("current_artifact", self.cli("follow-up", "--all"))
        Path(saved["artifact"]).write_text("手改待确认", encoding="utf-8")
        changed = self.cli("follow-up", "--project", "周六活动")
        self.assertEqual(changed["mode"], "review")
        self.assertNotIn("current_artifact", changed)
        self.assertNotIn("review_type", changed)

    def test_day_three_revision_keeps_first_date_and_page_preserves_current_draft(self):
        first = self.draft("观鸟会", "通知甲", "地点待定", "核对公园入口")
        self.visit_on(first, 3)
        current = self.draft("观鸟会", "通知乙", "在南门集合", "查看路线", kind="活动通知")
        card, draft = Path(current["project"]), Path(current["artifact"])
        before = card.read_bytes(), draft.read_bytes()
        args = ("follow-up", "--project", "观鸟会", "--kind", "活动通知")
        preview = self.cli(*args)
        self.assertEqual(preview["mode"], "organize")
        self.assertIsInstance(preview["token"], str)
        self.assertTrue(preview["token"])
        self.assertIn("观鸟会", preview["page"])
        self.assertFalse(list((self.vault / "主题").rglob("*.md")))
        saved = self.cli(*args, "--save-page", preview["token"])
        page = Path(saved["saved_page"])
        self.assertFalse(page.is_absolute())
        self.assertTrue((self.vault / page).resolve().is_relative_to(self.vault / "主题"))
        self.assertEqual((self.vault / page).read_text(encoding="utf-8").strip(), preview["page"].strip())
        self.assertEqual((card.read_bytes(), draft.read_bytes()), before)
        again = self.cli(*args)
        self.assertEqual(again["mode"], "today")
        self.assertEqual(again["selected"]["next_action"], "查看路线")

    def test_stale_page_cannot_be_saved_after_a_new_draft(self):
        self.visit_on(self.draft("布展", "草图甲", "拟用展板", "量展板宽度"), 4)
        args = ("follow-up", "--project", "布展", "--mode", "organize")
        old = self.cli(*args)
        self.draft("布展", "草图乙", "改用画框", "量画框宽度")
        self.cli(*args, "--save-page", old["token"], fail=True)
        self.assertFalse(list((self.vault / "主题").rglob("*.md")))
        fresh = self.cli(*args)
        self.assertEqual(fresh["mode"], "organize")
        self.assertNotEqual(fresh["token"], old["token"])

    def test_due_today_precedes_automatic_organization_on_day_six(self):
        first = self.draft("借书", "书单", "已挑好两本书", "确认馆藏", "--due", date.today().isoformat())
        self.visit_on(first, 6)
        result = self.cli("follow-up")
        self.assertEqual(result["mode"], "today")
        self.assertEqual(result["selected"]["next_action"], "确认馆藏")

    def test_holds_are_quiet_and_hand_edit_never_repeats_the_old_action(self):
        for status, name in (("paused", "搭景"), ("waiting", "排练"), ("done", "校对")):
            with self.subTest(status=status):
                self.visit_on(self.draft(name, name, "清单已列好", "复核清单", "--status", status), 4)
                result = self.cli("follow-up", "--project", name)
                self.assertEqual(result["mode"], "quiet")
                self.assertIsNone(result.get("selected"))
        first = self.draft("展签", "展签初稿", "原尺寸十厘米", "打印旧尺寸")
        self.visit_on(first, 3)
        Path(first["artifact"]).write_text("尺寸有变，先别印", encoding="utf-8")
        result = self.cli("follow-up", "--project", "展签")
        self.assertEqual(result["mode"], "review")
        self.assertNotIn("打印旧尺寸", str(result))

    def test_week_starts_on_day_seven_and_ack_survives_a_new_process(self):
        self.visit_on(self.draft("讲座", "讲稿", "试讲版", "听录音"), 7)
        args = ("follow-up", "--project", "讲座")
        preview = self.cli(*args)
        self.assertEqual(preview["mode"], "week")
        self.assertEqual(preview["weekly"]["counts"]["unknown"], 1)
        self.assertEqual(self.cli(*args)["mode"], "week")
        self.cli(*args, "--ack", preview["token"])
        self.assertNotEqual(self.cli(*args)["mode"], "week")

    def test_week_counts_confirmed_use_nonuse_and_no_feedback_in_requested_scope(self):
        self.draft("展览", "说明", "说明已拟", "核对展品编号")
        self.draft("集市", "摊位", "决定摆陶杯", "检查杯底")
        self.draft("散步", "路线", "途经小河", "核对里程")
        self.feedback("展览", "used", "现场使用了说明")
        self.feedback("集市", "unused", "换了木雕")
        named = self.cli("follow-up", "--project", "展览", "--mode", "week")
        for detail in ("集市", "换了木雕", "散步", "途经小河"):
            self.assertNotIn(detail, str(named))
        full = self.cli("follow-up", "--all", "--mode", "week")
        for result, expected in ((named, (1, 0, 0)), (full, (1, 1, 1))):
            self.assertEqual(result["mode"], "week")
            counts = result["weekly"]["counts"]
            self.assertEqual(tuple(counts[key] for key in ("used", "unused", "unknown")), expected)

    def test_approved_sources_are_grouped_originals_and_hand_edits_survive(self):
        name = "布展"
        source = self.source / "须知.md"
        source.write_text("已确认周六进场\n待确认插座位置\n要求佩戴胸牌\n", encoding="utf-8")
        plan = self.cli("plan", "--source", source, "--project", name)
        self.cli("build", "--confirm", plan["confirm"])
        first = self.draft(name, "实物单", "胸牌已装好", "询问供电")
        self.visit_on(first, 3)
        original = source.read_bytes()
        args = ("follow-up", "--project", name, "--mode", "organize")
        preview = self.cli(*args)
        for clue in ("进展线索", "待核对", "背景线索", "须知.md · L2"):
            self.assertIn(clue, preview["page"])
        page = self.vault / self.cli(*args, "--save-page", preview["token"])["saved_page"]
        page.write_text("我补充的现场提醒", encoding="utf-8")
        second = self.cli(*args)
        saved = self.cli(*args, "--save-page", second["token"])
        self.assertTrue(saved["merge_required"])
        self.assertEqual(page.read_text(encoding="utf-8"), "我补充的现场提醒")
        self.assertEqual(original, source.read_bytes())
        source.write_text("进场取消", encoding="utf-8")
        stale = self.cli(*args)
        self.assertEqual(stale["mode"], "review")
        self.assertNotIn("询问供电", str(stale))
        self.cli(*args, "--save-page", second["token"], fail=True)

    def test_new_project_uses_only_confirmed_rule_and_honors_removal(self):
        self.visit_on(self.draft("西区", "灯具", "准备台灯", "询问摊位", kind="出摊清单"), 7)
        self.feedback("西区", "used", "先看待确认栏，记得问插座")
        review = self.cli("follow-up")
        self.assertEqual(review["reflection"]["kind"], "出摊清单")
        self.assertIsNone(review["selected"])
        self.assertEqual(self.cli("standards")["kinds"], [])
        add = ("standards", "--kind", "出摊清单", "--add", "先列待确认的事")
        pending = self.cli(*add)
        self.draft("春日集", "摊位卡", "已交报名表", "确认开摊时间", kind="出摊清单")
        args = ("follow-up", "--project", "春日集")
        self.assertFalse(self.cli(*args)["selected"]["standards"])
        self.cli(*add, "--confirm", pending["confirm"])
        now = self.cli(*args)
        self.assertEqual(now["selected"]["standards"], "先列待确认的事")
        for detail in ("西区", "台灯", "插座"):
            self.assertNotIn(detail, str(now))
        remove = ("standards", "--kind", "出摊清单", "--remove", 1)
        self.cli(*remove, "--confirm", self.cli(*remove)["confirm"])
        self.assertFalse(self.cli(*args)["selected"]["standards"])

    def test_late_visit_and_changed_feedback_require_a_fresh_preview(self):
        self.visit_on(self.draft("春游", "通知", "南门见", "核实人数"), 10)
        late = self.cli("follow-up")
        self.assertEqual(late["mode"], "week")
        self.assertEqual(late["weekly"]["total"], 0)
        self.assertIsNone(late["reflection"])
        self.feedback("春游", "unused", "还没决定集合地点")
        self.cli("follow-up", "--ack", late["token"], fail=True)
        changed = self.cli("follow-up")
        self.assertEqual(changed["weekly"]["counts"]["unused"], 1)
        self.cli("follow-up", "--ack", changed["token"])
        self.assertEqual(self.cli("follow-up")["mode"], "today")
        self.assertEqual(self.cli("follow-up", "--mode", "week")["mode"], "week")
