"""Fictional first-party exports. No network or personal workspace."""
import hashlib
import json
import unittest

import test_friend_workflow as friend


def piece(uid="rain", variant="notes", title="门前的雨", body="她把黄伞放在门口，停下来听雨。"):
    return dict(schema="creative-work/v1", id=uid, variant=variant, title=title, body=body)


def identity(row):
    return dict(id=row["id"], variant=row["variant"],
                body_sha256=hashlib.sha256(row["body"].encode()).hexdigest())


def published(**kwargs):
    row = piece(**kwargs)
    row["publication"] = dict(**identity(row), status="published", verified=True,
                              post_id="notes:123", published_at="2026-07-01T08:00:00+08:00")
    row["metrics"] = [dict(id=row["id"], variant=row["variant"], post_id="notes:123",
                           captured_at=f"2026-07-01T00:{n:02d}:00Z", values={"views": n, "likes": 0})
                      for n in (49, 7, 26)]
    return row


def review(row, decision):
    row["review"] = dict(**identity(row), confirmed=True, decision=decision,
                         recorded_at="2026-07-02T00:00:00Z", note="我想保留进门之前的声音。")
    return row


class CreativeTests(unittest.TestCase):
    cli = friend.FriendWorkflowTests.cli
    build = friend.FriendWorkflowTests.build
    project = ("--project", "雨天练习")

    def setUp(self):
        friend.FriendWorkflowTests.setUp(self)
        self.cli("init")
        self.script = self.workspace / ".tools" / "assistant.py"

    def write(self, row, name="作品"):
        path = self.source / (name + ".json")
        path.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def ask(self, *args, **kwargs):
        return self.cli("recall", *self.project, *args, **kwargs)

    def test_publication_is_versioned_and_feedback_is_a_snapshot(self):
        self.write(published())
        self.write(piece(variant="speech", title="口播", body="黄伞落在街角。"), "另一稿")
        self.build(*self.project)
        reply = self.ask("--query", "黄伞")
        self.assertFalse(reply["requires_review"])
        self.assertEqual(reply["revision"], self.cli("resume", *self.project)["revision"])
        a, b = sorted(reply["hits"], key=lambda w: w["variant"])
        self.assertEqual(a["publication"]["post_id"], "notes:123")
        self.assertEqual(a["snapshots"], 3)
        self.assertEqual([m["values"]["views"] for m in a["metrics"]], [7, 49])
        self.assertEqual(a["metrics"][0]["values"]["likes"], 0)
        self.assertIsNone(b["publication"])
        self.assertFalse(b["metrics"])
        self.assertEqual(self.ask()["hits"][0]["variant"], "notes")
        self.assertEqual(self.ask("--query", "海上垂钓")["status"], "insufficient")
        self.assertIn("BGE", self.ask("--query", "黄伞", "--model-dir", self.home, fail=True)["error"])

    def test_reject_cross_version_post_metrics_and_unconfirmed_review(self):
        rows = [review(published(uid=str(i)), "revise") for i in range(11)]
        for i, row in enumerate(rows):
            row["publication"]["post_id"] = str(i)
            for m in row["metrics"]:
                m["post_id"] = str(i)
        rows[0]["publication"]["verified"] = False
        rows[1]["publication"]["body_sha256"] = "0" * 64
        rows[2]["metrics"][0]["variant"] = "video"
        rows[3]["metrics"][0]["post_id"] = "other"
        rows[4]["metrics"][0]["body_sha256"] = "x"
        rows[5]["metrics"][0]["captured_at"] = "2026-06-30T23:59:59Z"
        rows[6]["metrics"][0]["values"]["likes"] = True
        rows[7]["review"]["confirmed"] = False
        rows[8]["review"]["variant"] = "video"
        rows[9]["review"]["post_id"] = "another"
        rows[10]["schema"] = "creative-work/v2"
        for i, row in enumerate(rows):
            self.write(row, str(i))
        self.build(*self.project)
        reply = self.ask()
        self.assertEqual(reply["status"], "review")
        self.assertEqual(reply["gap_count"], len(rows))
        self.assertFalse(reply["hits"])

    def test_conflicting_publications_and_duplicate_drafts_are_withheld(self):
        self.write(published(), "一")
        self.write(published(variant="speech", body="不同正文"), "二")
        self.write(piece("two"), "三")
        self.write(piece("two", body="不同修订"), "四")
        self.write(piece("ok"), "五")
        self.build(*self.project)
        r = self.ask("--query", "听雨")
        self.assertEqual(r["gap_count"], 4)
        self.assertEqual([h["id"] for h in r["hits"]], ["ok"])
        self.assertIsNone(r["hits"][0]["next_check"])

    def test_project_only_pages_and_review_choices(self):
        self.write(review(piece("a"), "keep"))
        self.write(review(piece("b"), "revise"), "补拍")
        self.write(review(piece("c", body="不要复用这句"), "exclude"), "撤回")
        self.write({"title": "外部参考", "body": "黄伞"}, "来源")
        self.build(*self.project)
        self.assertEqual(self.ask()["hits"][0]["review"]["decision"], "revise")
        first = self.ask("--browse-page", 1, "--limit", 1)
        self.assertEqual(first["excluded"], 1)
        self.assertEqual(first["next_page"], 2)
        second = self.ask("--browse-page", 2, "--limit", 1)
        self.assertIsNone(second["next_page"])
        self.assertEqual({first["hits"][0]["id"], second["hits"][0]["id"]}, {"a", "b"})
        self.assertFalse(self.ask("--query", "不要复用")["hits"])
        self.assertFalse(self.cli("recall", "--project", "另一个项目", "--query", "黄伞")["hits"])
        self.ask("--browse-page", 0, fail=True)
        self.ask("--browse-page", 1, "--query", "听雨", fail=True)

    def test_excerpt_drift_and_stale_save(self):
        body = "白墙" * 170 + "听雨" + "路边" * 40
        path = self.write(piece(title="听雨", body=body))
        self.build(*self.project)
        initial = self.ask("--query", "听雨")
        hit = initial["hits"][0]
        quote = hit["evidence"]
        self.assertTrue(quote["clipped"] and quote["in_body"] and quote["in_title"])
        self.assertIn("听雨", quote["quote"])
        self.assertTrue(body.startswith(quote["quote"], quote["offset"]))
        (self.vault / "成果" / "夜雨.md").write_text("试拍稿", encoding="utf-8")
        save = ["save", *self.project, "--artifact", "成果/夜雨.md", "--result", "待拍",
                "--evidence", "原文", "--next", "核对现场", "--ref", hit["ref"], "--revision", initial["revision"]]
        self.assertTrue(self.cli(*save)["readback"])
        self.assertFalse(self.ask()["requires_review"])
        path.write_text("{}", encoding="utf-8")
        now = self.ask("--query", "听雨")
        self.assertTrue(now["requires_review"])
        self.assertFalse(now["hits"])
        self.cli(*save, fail=True)

    def test_map_and_brief_show_the_export_with_correct_source_lines(self):
        self.write(piece())
        other = piece("other", title="下雪了", body="两行足迹。")
        (self.source / "紧凑.json").write_text(json.dumps(other), encoding="utf-8")
        self.build(*self.project)
        page = self.cli("brief", *self.project)["page"]
        for path in (self.vault / "资料地图.md", self.vault / page):
            text = path.read_text(encoding="utf-8")
            for expected in ("门前的雨", "停下来听雨", "L5", "L6", "下雪了", "两行足迹", "L1"):
                self.assertIn(expected, text)
            self.assertNotIn("L1　{", text)
        h = next(h for h in self.cli("resume", *self.project)["hits"] if "作品.json" in h["source"])
        self.assertEqual(h["signals"], [[5, "摘要", piece()["title"]], [6, "摘要", piece()["body"]]])

    def test_unassigned_and_conflicts(self):
        self.write(piece())
        self.build()
        self.assertEqual(self.ask("--query", "黄伞")["works"], 0)
        (self.source / "待办.md").write_text("- [ ] 确认档期\n- [x] 确认档期", encoding="utf-8")
        self.build(*self.project)
        reply = self.ask()
        self.assertEqual(reply["status"], "review")
        self.assertIsNone(reply["hits"][0]["next_check"])
