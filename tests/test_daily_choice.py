"""Fictional cross-project snapshots, fixed local time, no private workspace."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from daily_choice import choose
finally:
    sys.path.pop(0)


NOW = datetime(2026, 12, 30, 10, 0)


def row(project="校稿", **fields):
    return {"project": project, "state": "ready", "goal": None, "status": None,
            "next_action": "确认第三段措辞", "due": None, "minutes": None, **fields}


class DailyChoiceTests(unittest.TestCase):
    def test_three_projects_and_no_mutation(self):
        items = [row("初稿", status="waiting"), row("会场", next_action="今天中午前问人数"),
                 row("校稿", next_action="确认标题")]
        before = deepcopy(items)
        result = choose(items, focus="初稿", now=NOW)
        self.assertIs(result["selected"], items[2])
        self.assertEqual(result["groups"]["review"], ["会场"])
        self.assertEqual(result["groups"]["waiting"], ["初稿"])
        self.assertEqual(items, before)

    def test_excluded_states_and_missing_action(self):
        for group, fields in [
            ("review", dict(state="review")), ("unavailable", dict(state="start")),
            ("unavailable", dict(state="choose")), ("unavailable", dict(state="other")),
            ("review", dict(status="other")), ("paused", dict(status="paused")),
            ("done", dict(status="done")), ("waiting", dict(status="waiting")),
            ("no_action", dict(next_action=None)), ("no_action", dict(next_action="  ")),
            ("no_action", dict(next_action="待定")),
        ]:
            with self.subTest(fields=fields):
                result = choose([row(**fields)], now=NOW)
                self.assertIsNone(result["selected"])
                self.assertEqual(result["counts"][group], 1)
        self.assertIsNone(choose([], now=NOW)["selected"])

    def test_legacy_status(self):
        for group, text in [
            ("paused", "暂停"), ("waiting", "等对方回复"), ("waiting", "已问过等回复"),
            ("waiting", "等客户确认"), ("done", "已完成"), ("done", "已结束，无待办"),
            ("ready", "确认对方是否有空"), ("ready", "向客户确认报价"),
        ]:
            with self.subTest(text=text):
                result = choose([row(next_action=text)], now=NOW)
                self.assertEqual(result["counts"][group], 1)

    def test_relative_dates_and_invalid_fields_never_infer_from_mtime(self):
        for fields in [
            dict(next_action="下个月选出第三张。"), dict(next_action="下个星期排练"),
            dict(next_action="明早带样品"), dict(next_action="今天中午前问人数", status="open"),
            dict(next_action="周三核对资料"), dict(next_action="12月29日前完成"),
            dict(due="2026-02-30"), dict(due="2026-12-30T25:11"),
            dict(due="20261230"), dict(due=""), dict(due="2026-12-30T12:00Z"),
            dict(minutes=-1), dict(minutes=True), dict(minutes="10"),
        ]:
            with self.subTest(fields=fields):
                result = choose([row(mtime="2026-12-30", **fields)], now=NOW)
                self.assertIsNone(result["selected"])
                self.assertEqual(result["counts"]["review"], 1)

    def test_today_deadline_over_focus_and_expired(self):
        items = [row("主业", goal="阅读"), row("当天", due="2026-12-30"),
                 row("上午", due="2026-12-30T10:30"), row("中午", due="2026-12-30T12:00"),
                 row("昨天", due="2026-12-29"), row("已过", due="2026-12-30T10:00")]
        result = choose(items, focus="阅读", now=NOW.replace(tzinfo=timezone(timedelta(hours=8))))
        self.assertIs(result["selected"], items[2])
        self.assertEqual(result["counts"]["overdue"], 2)
        self.assertEqual(choose(items, now=NOW.replace(hour=23))["selected"], items[1])

    def test_focus_is_exact_and_future_is_lower(self):
        items = [row("校稿"), row("发布文章", goal="写作训练", due="2027-01-07")]
        for focus in ("写作训练", "发布文章"):
            self.assertIs(choose(items, focus=focus, now=NOW)["selected"], items[1])
        for focus in ("", "写作", "文章"):
            self.assertIs(choose(items, focus=focus, now=NOW)["selected"], items[0])

    def test_budget_and_deadline_fit(self):
        items = [row("短", minutes=5), row("适中", minutes=20), row("长", minutes=25),
                 row("来不及", due="2026-12-30T10:04", minutes=5), row("缺估时")]
        result = choose(items, minutes=20, now=NOW)
        self.assertIs(result["selected"], items[1])
        self.assertEqual(result["counts"]["over_budget"], 2)
        self.assertEqual(result["counts"]["unknown_minutes"], 1)
        self.assertIs(choose(items, minutes=20, focus="短", now=NOW)["selected"], items[0])
        for budget in (0, -1, True, 5.0):
            with self.assertRaises(ValueError):
                choose(items, minutes=budget, now=NOW)

    def test_no_estimate_asks_about_one_ranked_item(self):
        items = [row("草稿"), row("开场", due="2026-12-30T11:00"), row("校稿")]
        result = choose(items, minutes=10, focus="校稿", now=NOW)
        self.assertIsNone(result["selected"])
        self.assertEqual(result["groups"]["unknown_minutes"], ["开场", "校稿", "草稿"])
        self.assertIn("开场", result["reason"])
        self.assertNotIn("校稿", result["reason"])

    def test_groups_are_bounded_and_hide_unselected_details(self):
        items = [row(str(i), status="waiting", next_action="不该显示的细节") for i in range(8)]
        result = choose(iter(items), now=NOW)
        self.assertEqual(result["omitted"]["waiting"], 3)
        self.assertEqual(result["counts"]["waiting"], 8)
        self.assertEqual(len(result["groups"]["waiting"]), 5)
        self.assertNotIn("不该显示的细节", str(result))
        self.assertEqual(sum(result["counts"].values()), len(items))


if __name__ == "__main__":
    unittest.main()
