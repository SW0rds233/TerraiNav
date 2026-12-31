"""Hangzhou. Drive dispatch and execution through the same public endpoints as the workbench."""
import json
import unittest
from pathlib import Path
from uuid import uuid4

import test_field as field


HZ = json.loads((Path(__file__).parents[1] / "contracts/hangzhou-execution.json").read_text("utf8"))


class Execution(unittest.TestCase):
    setUp = field.setup
    register = field.Field.register
    observation_pair = field.Field.observation_pair
    preview = field.Field.preview
    freeze = field.Field.freeze
    items = field.Field.items
    queue = field.Field.queue
    put = field.Field.put

    def read(self, path):
        result = self.client.get(self.base+path, headers=self.a)
        self.assertEqual(result.status_code, 200, result.data[:160])
        return result.json

    def ticket(self, record, name="杭州合并复查"):
        return dict(id=str(uuid4()), name=name, record=dict(record, planKey=self.preview(record)["key"]))

    def send(self, body, code=200):
        response = self.client.post(self.base, headers=self.a, json=body)
        self.assertEqual(response.status_code, code, response.data[:180])
        return response.json

    def test_two_open_drafts_compete_for_one_issue_without_partial_freeze(self):
        r = self.observation_pair()
        first = self.ticket(dict(r, fieldRefs=r["fieldRefs"][1:]), "先查标识")
        second = self.ticket(r)
        self.assertEqual(self.send(first), self.send(first))
        conflict = self.send(second, 409)
        self.assertIn("已安排", conflict["error"])
        self.preview(r, 409)
        self.assertEqual(len(self.read("")), 3)
        loose, assigned = self.queue()
        self.assertFalse(loose.get("dispatch"))
        self.assertEqual(assigned["dispatch"]["run"], first["id"])
        self.assertEqual(assigned["dispatch"]["point"], 1)
        self.assertEqual(self.items(assigned["originRun"])[0]["dispatch"]["run"], first["id"])
        self.put(assigned["originRun"], assigned["id"], field.check(1), 409)
        self.assertEqual(self.preview(dict(r, fieldRefs=r["fieldRefs"][:1]))["selected"]["visits"], [1])

    def act(self, run, revision, payload, expected=200, user=None):
        result = self.client.put(self.base+"/"+run+"/execution", headers=user or self.a,
                                 json=dict(payload, revision=revision))
        self.assertEqual(result.status_code, expected, result.data[:200])
        return result.json

    def test_resume_at_station_preserves_issue_history_and_excludes_waiting_time(self):
        r = self.observation_pair()
        run = self.freeze(r, HZ["name"])
        saved = self.read("/"+run)
        steps = HZ["steps"]
        for k in range(3):
            self.act(run, k, steps[k])
        self.client = self.client.application.test_client()
        paused = self.read("/"+run+"/field")["execution"]
        self.assertEqual((paused["state"], paused["current"], paused["revision"]), ("paused", 1, 3))
        self.assertEqual(self.act(run, 2, steps[2])["execution"], paused)
        changed = self.act(run, 2, dict(steps[2], note="另一个窗口"), 409)
        self.assertEqual(changed["current"]["execution"], paused)
        self.assertEqual(next(t["execution"] for t in self.read("") if t["id"] == run), "paused")
        self.assertTrue(all(i["dispatch"]["run"] == run for i in self.queue()))
        self.act(run, 3, steps[3])
        self.put(run, r["fieldRefs"][0]["id"], field.check(1, "已解决", field.HZ["outcome"], "", "无判读"))
        self.act(run, 4, steps[4])
        result = self.act(run, 5, steps[5])
        self.assertEqual(result["execution"]["state"], "completed")
        self.assertEqual(result["execution"]["finished"], [1])
        self.assertEqual(len(result["execution"]["events"]), 6)
        for key, value in HZ["expected"].items():
            self.assertEqual(result["timing"][key], value)
        self.assertAlmostEqual(result["timing"]["differenceSeconds"], 470.0016, places=2)
        self.assertEqual(self.act(run, 5, steps[5]), result)
        self.assertEqual(self.read("/"+run), saved)
        remaining, = self.queue()
        self.assertEqual(remaining["anomaly"], "A-2")
        self.assertFalse(remaining.get("dispatch"))
        self.preview(dict(r, fieldRefs=r["fieldRefs"][1:]))

    def manual(self, run, code):
        t = field.HZ["visit"]
        body = dict(revision=0, departed=t["departed"], returned=t["returned"], visits=[
            dict(point=1, arrival=t["arrival"], finished=t["finished"])])
        result = self.client.put(self.base+"/"+run+"/timing", headers=self.a, json=body)
        self.assertEqual(result.status_code, code, result.data[:220])
        return result.json

    def test_cancel_requires_reason_releases_claims_and_cannot_overwrite_manual_log(self):
        r = self.observation_pair()
        run = self.freeze(r)
        step = HZ["steps"][0]
        self.act(run, 0, step, 404, self.b)
        self.act(run, True, step, 400)
        self.act(run, 0, step)
        self.manual(run, 400)
        self.act(run, 1, dict(step, action="cancel"), 400)
        cancel = dict(step, action="cancel", note="现场临时封闭")
        response = self.act(run, 1, cancel)
        self.assertEqual(response["execution"]["state"], "cancelled")
        self.assertIsNone(response["timing"])
        report = self.client.get(self.base+"/"+run+"/report", headers=self.a).get_data(as_text=True)
        self.assertIn("未登记到站 · F-1", report)
        self.assertIn("现场临时封闭", report)
        self.assertNotIn("现场实绩", report)
        self.assertFalse(any(i.get("dispatch") for i in self.queue()))
        self.assertEqual(self.act(run, 1, cancel), response)
        self.put(run, r["fieldRefs"][0]["id"], field.check(1), 400)
        self.act(run, 2, step, 400)
        self.manual(run, 400)
        other = self.freeze(r)
        self.manual(other, 200)
        self.assertFalse(any(i.get("dispatch") for i in self.queue()))
        self.act(other, 0, step, 409)
        view = self.read("/"+other+"/field")["execution"]
        self.assertTrue(view["manual"])
        self.assertEqual(view["events"], [])
        self.assertEqual((view["state"], view["finished"]), ("completed", [1]))

    def test_skip_needs_reason_releases_open_issues_and_does_not_compare_unmatched_legs(self):
        r = self.observation_pair()
        r["points"].append(-1)
        r["temporary"] = [field.temporary(-1, r["snapshot"]["cells"][1]["center"])]
        r["pointInfo"]["-1"] = dict(name="现场抽查", items="核对入口")
        r["planning"]["required"].append(-1)
        r["planning"]["dwell"]["-1"] = 60
        r["planning"]["weights"]["-1"] = 1
        r["planning"]["strategy"] = "entered"
        run = self.freeze(r)
        url = "/"+run
        before = self.read(url)
        self.assertEqual(before["plan"]["selected"]["visits"], [1, -1])
        start, arrival, pause, resume, finish, back = HZ["steps"]
        self.act(run, 0, arrival, 400)
        self.act(run, 0, start)
        self.act(run, 1, dict(arrival, point=-1), 400)
        self.act(run, 1, dict(arrival, action="skip"), 400)
        self.act(run, 1, dict(arrival, action="skip", note="<script>临时围挡</script>"))
        self.assertEqual(self.put(run, r["fieldRefs"][0]["id"], field.check(1), 400)["error"],
                         "该任务已取消或该站已跳过，请从今日队列重新安排")
        self.act(run, 2, back, 400)
        self.act(run, 2, dict(arrival, point=-1, at=start["at"]), 400)
        self.act(run, 2, pause)
        self.act(run, 3, dict(arrival, point=-1, at=resume["at"]), 400)
        self.act(run, 3, resume)
        self.act(run, 4, dict(arrival, point=-1, at=resume["at"]))
        self.act(run, 5, dict(finish, point=-1, note=""), 400)
        temp = next(i for i in self.items(run) if i["point"] == -1)
        self.put(run, temp["id"], field.check(0, "已完成", "入口畅通", "", "无判读"))
        self.act(run, 5, dict(finish, point=-1, note=""))
        data = self.act(run, 6, back)
        self.assertEqual(data["execution"]["skipped"], [1])
        self.assertEqual(data["execution"]["finished"], [-1])
        self.assertFalse(data["timing"]["completeRoute"])
        self.assertIsNone(data["timing"]["differenceSeconds"])
        self.assertEqual(data["timing"]["visits"][0]["travelSeconds"], 900)
        self.assertEqual(self.read(url), before)
        self.assertEqual(len(self.queue()), 2)
        self.assertFalse(any(i.get("dispatch") for i in self.queue()))
        html = self.client.get(self.base+url+"/report", headers=self.a).get_data(as_text=True)
        for expected in ("逐站记录", "跳过 F-1", "暂停 5.00 分钟", "&lt;script&gt;", "计划与实际到访点不同"):
            self.assertIn(expected, html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("较计划", html)

    def test_preserve_prior_observations_and_omit_unvisited_placeholders(self):
        snap = field.sample(self)["snapshot"]
        f = self.register(snap)
        record = field.configure(snap, [1], [], [], [f])
        start, arrival = HZ["steps"][:2]
        cancel = dict(start, action="cancel", note="任务改期")
        skip = dict(arrival, action="skip", note="绕行")
        for action in (cancel, skip):
            run = self.freeze(record)
            item, = self.queue()
            self.act(run, 0, start)
            self.act(run, 1, action)
            self.assertEqual(self.queue(), [])
            self.assertEqual(self.items(run)[0]["id"], item["id"])
            self.put(run, item["id"], field.check(), 400)
        run = self.freeze(record)
        item, = self.queue()
        self.act(run, 0, start)
        self.put(run, item["id"], field.check(day=""))
        self.act(run, 1, skip, 400)
        self.act(run, 1, cancel)
        self.assertEqual(self.queue()[0]["id"], item["id"])
        revised = self.put(run, item["id"], field.check(1, "需复查"))
        self.assertEqual(revised["reviewDate"], field.DAY)

    def test_existing_followup_must_claim_its_items_before_start(self):
        from inspection_history import get_db
        from models import FieldDispatch
        r = self.observation_pair()
        old = self.freeze(r)
        # Simulate an F-era row, before the new table existed.
        with get_db() as db, db.begin():
            db.query(FieldDispatch).filter_by(run_id=old).delete()
        other = self.freeze(r)
        self.act(old, 0, HZ["steps"][0], 409)
        self.assertEqual(self.read("/"+old+"/field")["execution"]["revision"], 0)
        self.act(other, 0, dict(HZ["steps"][0], action="cancel", note="保留原班次"))
        self.act(old, 0, HZ["steps"][0])
        self.assertEqual({i["dispatch"]["run"] for i in self.queue()}, {old})
