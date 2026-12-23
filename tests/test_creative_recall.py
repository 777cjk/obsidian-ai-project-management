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

    def test_question_returns_separate_originals_even_if_ranking_is_empty(self):
        self.write(published())
        self.write(review(piece("private", body="别显示这段"), "exclude"), "撤回")
        self.build(*self.project)
        reply = self.ask("--query", "拍照时双手放哪儿")
        self.assertFalse(reply["hits"])
        self.assertEqual(reply["status"], "insufficient")
        self.assertNotIn("别显示这段", str(reply))
        page = reply["reading"]
        self.assertEqual((page["total"], page["remaining"], page["next_page"]), (1, 0, None))
        first, = page["passages"]
        self.assertEqual(first["text"], piece()["body"])
        cite = ["--ref", first["ref"], "--revision", reply["revision"]]
        verified = self.ask(*cite, "--quote", "黄伞放在门口")["citation"]
        self.assertEqual(verified["offset"], first["text"].index("黄伞"))
        self.assertEqual(verified["latest_snapshot"]["values"]["views"], 49)
        self.assertEqual(verified["publication"]["post_id"], "notes:123")
        for invalid in ["", "黄伞放在窗边", piece()["title"], "她把…停下来"]:
            self.ask(*cite, "--quote", invalid, fail=True)
        self.ask("--quote", "黄伞", "--ref", first["ref"], fail=True)
        self.cli("recall", "--project", "另一个项目", *cite, "--quote", "黄伞", fail=True)

    def test_versioned_pages_cover_later_works_and_long_text(self):
        for i in range(6):
            self.write(piece(str(i)), str(i))
        long_body = "甲" * 597 + "窗帘后有一只猫。" + "乙" * 1000
        long_path = self.write(review(piece("z", body=long_body), "revise"), "长文")
        self.build(*self.project)
        q = self.ask("--query", "窗口的动物", "--limit", 1)
        page = q["reading"]
        self.assertEqual(len(page["passages"]), 5)
        self.assertEqual(page["remaining"], 4)
        version = ["--revision", q["revision"]]
        lookup = ["--read-page", 2, *version]
        with_more = self.ask(*lookup)["reading"]
        self.assertEqual(with_more["remaining"], 0)
        rows = [r for r in with_more["passages"] if r["id"] == "z"]
        self.assertEqual([r["offset"] for r in rows], [0, 600, 1200])
        self.assertEqual("".join(r["text"] for r in rows), long_body)
        self.assertEqual(rows[0]["correction"]["decision"], "revise")
        cite = ["--ref", rows[0]["ref"], "--quote", "窗帘后有一只猫。", *version]
        self.assertEqual(self.ask(*cite)["citation"]["offset"], 597)
        self.ask("--read-page", 3, *version, fail=True)
        self.ask("--read-page", 2, fail=True)
        self.ask(*lookup, "--query", "黄伞", fail=True)
        long_path.write_text("{}", encoding="utf-8")
        self.assertIsNone(self.ask("--query", "黄伞")["reading"])
        self.ask(*lookup, fail=True)
        self.ask(*cite, fail=True)

    def test_quote_in_another_work_or_unchanged_stamp_is_not_accepted(self):
        import os
        self.write(piece())
        source = self.write(piece("tree", body="树叶落在门口。"), "树")
        self.build(*self.project)
        q = self.ask("--query", "树叶")
        ref = q["hits"][0]["ref"]
        args = ["--ref", ref, "--revision", q["revision"]]
        self.ask(*args, "--quote", "黄伞", fail=True)
        meta = source.stat()
        source.write_bytes(source.read_bytes().replace("树叶".encode(), "梅花".encode()))
        os.utime(source, ns=(meta.st_atime_ns, meta.st_mtime_ns))
        self.ask(*args, "--quote", "树叶", fail=True)
