"""No external model is used. Exercise disclosure, provider isolation and adoption."""
import unittest
from unittest.mock import patch

from test_manual_review import ReviewFixture, api, edit


class Rejudge(ReviewFixture, unittest.TestCase):
    def test_one_cell_disclosure_lock_and_repeat(self):
        self.create_branch()
        items = [edit(4, "boundary", "confirm", lock=True)]
        self.apply(self.preview(items), items)
        payload = dict(cell_ids=[4], fields=["boundary"], clue="核实东侧是否只有一条边界")
        response = self.send("rejudge/plan", 2, **payload)
        self.assertEqual(response.status_code, 200, response.data[:200])
        plan = response.json["plan"]
        self.assertEqual(plan["calls"], 1)
        self.assertEqual(plan["items"][0]["locked"], ["boundary"])
        self.assertEqual(len(self.calls), 15)
        self.assertEqual(self.send("rejudge", 2, **payload, plan_id="wrong", send_ids=[4], request_id="ask").status_code, 409)
        self.assertEqual(len(self.calls), 15)

        prompts = []
        def inspect(image, cell, prompt):
            self.assertEqual(cell, 4)
            prompts.append((image.size, prompt))
            return [dict(boundary=dict(verdict="support", value="单一", evidence="仅东侧一条边界"), score=0)]

        with patch.object(self.analyzer, "observe_cell", inspect):
            def ask():
                return self.send("rejudge", 2, **payload, plan_id=plan["plan_id"], send_ids=plan["send_ids"], request_id="ask")
            reply = ask()
            self.assertEqual(reply.status_code, 200, reply.data[:300])
            advice = reply.json["items"][0]
            self.assertEqual(advice["fields"]["boundary"]["value"], "单一")
            self.assertEqual(ask().json["items"][0]["status"], "cached")
            self.assertEqual(self.send("rejudge/plan", 2, **payload).json["plan"]["calls"], 0)
        self.assertEqual(len(prompts), 1)
        (w, h), prompt = prompts[0]
        self.assertEqual([w * 5, h * 3], self.source["image_size"])
        self.assertNotIn("private-example", prompt)
        self.assertNotIn("多条道路交会", prompt)
        self.assertIn(payload["clue"], prompt)
        self.assertEqual(self.view()["result"]["cells"][3]["score"], 100)
        pending = [edit(4, "boundary", "accept_ai", advice_id=advice["advice_id"])]
        self.assertEqual(self.preview(pending, 2)["outcomes"][0]["status"], "conflict")
        rejected = [edit(4, "boundary", "reject_ai", advice_id=advice["advice_id"])]
        current = self.apply(self.preview(rejected, 2), rejected, 2, "reject").json["view"]
        self.assertEqual(current["result"]["cells"][3]["score"], 100)
        self.assertEqual(current["edits"][0]["advice"]["value"], "单一")

    def test_partial_failure_abstention_and_explicit_adoption(self):
        self.create_branch()
        params = dict(cell_ids=[8, 10, 12], fields=["boundary"], clue="现场记录显示林地与步道有一处交界")
        self.assertEqual(self.send("rejudge/plan", user=self.other, **params).status_code, 404)
        self.assertEqual(self.send("rejudge/plan", **dict(params, clue="")).status_code, 400)
        self.assertEqual(self.send("rejudge/plan", **dict(params, fields=["score"])).status_code, 400)
        self.assertEqual(self.send("rejudge/plan", user={"Authorization": self.headers["Authorization"]},
                                   **params).status_code, 400)
        plan = self.send("rejudge/plan", **params).json["plan"]
        self.assertEqual(plan["calls"], 3)
        calls = []
        def inspect(image, cell, prompt):
            calls.append(cell)
            if cell == 12:
                raise TimeoutError("private-example")
            if cell == 10:
                return [dict(boundary=dict(verdict="insufficient", value=None, evidence="看不清"))]
            return [dict(boundary=dict(verdict="support", value="单一", evidence="东侧一段步道"))]
        with patch.object(self.analyzer, "observe_cell", inspect):
            def ask():
                return self.send("rejudge", **params, plan_id=plan["plan_id"], send_ids=plan["send_ids"], request_id="batch")
            response = ask()
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b"private-example", response.data)
            answers = response.json["items"]
            self.assertEqual([v["status"] for v in answers], ["complete", "complete", "failed"])
            self.assertEqual(ask().status_code, 200)
            self.assertEqual(calls, [8, 10, 12])
            self.assertEqual(self.send("rejudge/plan", **params).json["plan"]["calls"], 1)
        self.assertEqual(self.view()["result"], self.source)
        candidates = [edit(8, "boundary", "accept_ai", advice_id=answers[0]["advice_id"], value="多处"),
                      edit(10, "boundary", "accept_ai", advice_id=answers[1]["advice_id"]),
                      edit(12, "boundary", "accept_ai", advice_id=answers[0]["advice_id"])]
        preview = self.preview(candidates)
        self.assertEqual([o["status"] for o in preview["outcomes"]], ["ready", "failed", "conflict"])
        self.assertEqual(preview["result"]["cells"][7]["score"], 50)
        self.assertIsNone(self.view()["result"]["cells"][7]["score"])
        applied = self.apply(preview, candidates).json["view"]
        self.assertEqual(applied["result"]["cells"][7]["score"], 50)
        self.assertEqual(applied["result"]["cells"][7]["model_status"], "abstained")
        self.assertEqual(applied["edits"][0]["advice"]["evidence"], "东侧一段步道")
        self.assertEqual(self.send("rejudge", **params, plan_id=plan["plan_id"], send_ids=plan["send_ids"], request_id="late").status_code, 409)

    def test_missing_file_sends_nothing_and_notes_are_preserved(self):
        from pathlib import Path
        self.create_branch()
        (self.root / Path(self.source["upload_url"]).name).write_bytes(b"not the archived image")
        params = dict(cell_ids=[15], fields=["features"], clue="核对该格是否施工")
        plan = self.send("rejudge/plan", **params).json["plan"]
        self.assertEqual(plan["calls"], 0)
        self.assertEqual(plan["items"][0]["status"], "skipped")
        self.assertEqual(len(self.calls), 15)
        self.assertFalse(self.view()["image_available"])
        self.assertEqual(self.preview([edit(15, "note", "add")])["outcomes"][0]["status"], "ready")
        self.assertEqual(self.preview([edit(15, "features", value="集中")])["outcomes"][0]["status"], "failed")
        self.assertEqual(self.preview([edit(15, "features", "confirm")])["outcomes"][0]["status"], "failed")

    def test_pending_cell_cannot_expand_an_acknowledged_send_list(self):
        from models import ReviewAdvice
        from terrainav.review.rejudge import _claim

        self.create_branch()
        args = dict(cell_ids=[4, 8], fields=["boundary"], clue="逐格核对林地边界")
        initial = self.send("rejudge/plan", **args).json["plan"]
        second = initial["items"][1]
        self.assertIsNone(_claim(self.session, self.branch_id, 1, second, "elsewhere"))
        plan = self.send("rejudge/plan", **args).json["plan"]
        self.assertEqual(plan["calls"], 1)
        self.assertEqual(plan["send_ids"], [4])
        with self.session.begin() as db:
            db.get(ReviewAdvice, second["advice_id"]).status = "failed"

        def send(ids):
            return self.send("rejudge", **args, send_ids=ids, plan_id=plan["plan_id"], request_id="disclosed")

        answer = [dict(boundary=dict(verdict="support", value="多处", evidence="东侧多段交界"))]
        with patch.object(self.analyzer, "observe_cell", return_value=answer) as observe:
            self.assertEqual(send([4, 8]).status_code, 409)
            self.assertEqual([i["status"] for i in send([4]).json["items"]], ["complete", "skipped"])
            observe.assert_called_once()
            self.assertEqual(observe.call_args.args[1], 4)
