"""Hangzhou field records, independent issue lifecycles and immutable inspection histories."""
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from inspection import snapshot
from test_registration import tile
from uuid import uuid4

from test_plan_freeze import Freeze as _Fixture, configure, lightweight, temporary

# Keep unittest discovery limited to these tests.
setup, sample = _Fixture.setUp, _Fixture.draft
del _Fixture
HZ = json.loads((Path(__file__).parents[1] / "contracts/hangzhou-field.json").read_text("utf-8"))
TODAY = datetime.now(timezone(timedelta(hours=8))).date()
DAY = TODAY.isoformat()
PAST = (TODAY - timedelta(days=1)).isoformat()


def check(revision=0, status="发现异常", note="连接件松动", day=DAY, verdict="符合"):
    return dict(revision=revision, status=status, note=note, reviewDate=day, verdict=verdict)


class Field(unittest.TestCase):
    setUp = setup

    def register(self, snap):
        lat, lng = snap["cells"][HZ["cell"]-1]["center"]
        body = dict(lat=lat, lng=lng, name=HZ["facility"], items="检查固定与标识", requestId=str(uuid4()))
        return self.client.post(self.base+"/facilities", headers=self.a, json=body).json

    def preview(self, record, code=200):
        data = lightweight(record)
        if "fieldRefs" in record:
            data["fieldRefs"] = record["fieldRefs"]
        r = self.client.post(self.base+"/plan", headers=self.a, json=data)
        self.assertEqual(r.status_code, code, r.data[:180])
        return r.json

    def freeze(self, record, name="岸线核查"):
        record = dict(record, planKey=self.preview(record)["key"])
        run = str(uuid4())
        r = self.client.post(self.base, headers=self.a, json=dict(id=run, name=name, record=record))
        self.assertEqual(r.status_code, 200, r.data[:200])
        return run

    def items(self, run):
        r = self.client.get(self.base+"/"+run+"/field", headers=self.a)
        self.assertEqual(r.status_code, 200, r.data[:180])
        return r.json["items"]

    def put(self, run, item, body, code=200, user=None):
        r = self.client.put(self.base+f"/{run}/issues/{item}", json=body, headers=user or self.a)
        self.assertEqual(r.status_code, code, r.data[:240])
        return r.json

    def queue(self):
        return self.client.get(self.base+"/field/queue", headers=self.a).json["items"]

    def observation_pair(self):
        snap = sample(self)["snapshot"]
        f = self.register(snap)
        r = configure(snap, [f["id"]], [], [], [f])
        r["pointInfo"][str(f["id"])] = dict(name=f["name"], items=f["items"])
        refs = []
        for k, note in enumerate(HZ["observations"]):
            run = self.freeze(r, f"湖岸巡查 {k+1}")
            item = self.items(run)[0]
            saved = self.put(run, item["id"], check(note=note, day=DAY if k else PAST, verdict="无判读"))
            self.assertEqual(saved["anomaly"], "A-"+str(item["id"]))
            refs.append(dict(id=item["id"], point=f["id"], revision=saved["revision"]))
        r["planning"].update(required=[f["id"]], mode="due")
        r.update(fieldRefs=refs, due=[f["id"]])
        return r

    def test_one_visit_two_origins_resolve_only_one_and_preserve_archive(self):
        r = self.observation_pair()
        before = self.queue()
        self.assertEqual(len(before), 2)
        self.assertEqual(len({i["originRun"] for i in before}), 2)
        self.assertEqual({i["facility"] for i in before}, {1})
        self.assertEqual(self.preview(r)["selected"]["visits"], [1])
        today = self.freeze(r, "合并复查")
        url = self.base+"/"+today
        frozen = self.client.get(url, headers=self.a).json
        self.assertEqual(len(frozen["followups"]), 2)
        self.assertEqual(len(self.items(today)), 2)
        self.assertEqual(self.client.put(url+"/results/1", headers=self.a, json=check()).status_code, 409)
        summary = lambda: next(i["summary"] for i in self.client.get(self.base, headers=self.a).json
                               if i["id"] == today)
        self.assertEqual(summary(), dict(points=1, items=2, anomalies=2, due=2, filled=0))
        first, second = r["fieldRefs"]
        resolved = check(1, "已解决", HZ["outcome"], "", "无判读")
        self.put(today, first["id"], resolved)
        self.assertEqual(summary(), dict(points=1, items=2, anomalies=1, due=1, filled=1))
        self.assertEqual([v["id"] for v in self.queue()], [second["id"]])
        self.assertEqual(self.client.get(url, headers=self.a).json, frozen)
        self.assertEqual(len(self.client.get(self.base+"/scheduled", headers=self.a).json), 1)
        archive = self.client.get(self.base+"/facilities/1/archive", headers=self.a).json
        self.assertEqual(len(archive["items"]), 2)
        self.assertEqual({i["anomaly"] for i in archive["items"]}, {"A-1", "A-2"})
        item = next(i for i in archive["items"] if i["id"] == first["id"])
        self.assertEqual([e["revision"] for e in item["events"]], [1, 2])
        self.assertEqual(item["events"][-1]["run"], today)
        self.assertEqual(archive["lastPassed"]["id"], first["id"])
        self.preview(r, 409)

    def test_conflict_idempotence_and_owner_scope(self):
        r = self.observation_pair()
        first = self.queue()[0]
        run, key = first["originRun"], first["id"]
        correct = check(1, "需复查", "更换中", DAY, "未核实")
        saved = self.put(run, key, correct)
        self.assertEqual(self.put(run, key, correct)["revision"], 2)
        self.put(run, key, check(2, "已完成", "", ""), 400)
        compat = self.base+f"/{run}/results/1"
        self.assertEqual(self.client.put(compat, headers=self.a, json=check(2, "已解决", "", "")).status_code, 400)
        conflict = self.put(run, key, check(1, note="另一个窗口"), 409)
        self.assertEqual(conflict["current"]["note"], "更换中")
        self.assertEqual(len(self.items(run)[0]["events"]), 2)
        self.put(run, key, check(2), 404, self.b)
        self.put(self.queue()[1]["originRun"] if self.queue()[1]["id"] != key else self.queue()[0]["originRun"],
                 key, check(2), 404)
        for path in ("/facilities/1/archive", "/"+run+"/field", "/"+run+"/report"):
            self.assertEqual(self.client.get(self.base+path, headers=self.b).status_code, 404)
        self.assertEqual(self.client.get(self.base+"/field/queue", headers=self.b).json["items"], [])
        self.assertEqual(self.client.get(self.base+"/field/queue").status_code, 401)
        self.assertEqual(saved["anomaly"], "A-"+str(key))

    def test_temporary_promotion_retains_origin_and_no_automatic_matching(self):
        snap = sample(self)["snapshot"]
        run = self.freeze(configure(snap, [-1], [temporary(-1, snap["cells"][7]["center"])], []))
        key = self.items(run)[0]["id"]
        self.put(run, key, check())
        self.assertIsNone(self.queue()[0]["facility"])
        url = self.base+"/"+run+"/temporary/-1/promote"
        req = dict(name="新护栏", items="核对标识")
        first = self.client.post(url, headers=self.a, json=req)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json, self.client.post(url, headers=self.a, json=req).json)
        self.assertEqual(self.client.post(url, headers=self.b, json=req).status_code, 404)
        self.assertEqual(len(self.client.get(self.base+"/facilities", headers=self.a).json), 1)
        self.assertEqual(self.queue()[0]["facility"], first.json["id"])
        self.assertEqual(self.queue()[0]["originPoint"], -1)
        self.assertEqual(self.client.get(self.base+"/"+run, headers=self.a).json["points"], [-1])

    def test_actual_visit_times_and_safe_portable_report(self):
        r = self.observation_pair()
        run = self.freeze(r, "<script>bad()</script>杭州")
        url = self.base+"/"+run
        t = HZ["visit"]
        payload = dict(revision=0, departed=t["departed"], returned=t["returned"], visits=[
            dict(point=1, arrival=t["arrival"], finished=t["finished"])])
        save = lambda x: self.client.put(url+"/timing", headers=self.a, json=x)
        self.assertEqual(save(dict(payload, returned=t["arrival"])).status_code, 400)
        self.assertEqual(save(dict(payload, visits=[dict(payload["visits"][0], point=2)])).status_code, 400)
        actual = save(payload)
        self.assertEqual(actual.status_code, 200)
        self.assertEqual((actual.json["travelSeconds"], actual.json["staySeconds"]), (1740, 180))
        self.assertEqual(save(payload).json["revision"], 1)
        self.assertEqual(save(dict(payload, returned="2026-12-31T09:20")).status_code, 409)
        report = self.client.get(url+"/report", headers=self.a)
        self.assertEqual(report.status_code, 200)
        html = report.get_data(as_text=True)
        for token in ("A-1", "A-2", "湖岸巡查 1", "警示标识脱落", "32.00", "返程 15.00 分钟", "检查 3.00 分钟（较计划 +2.00）", "&lt;script&gt;"):
            self.assertIn(token, html)
        self.assertNotIn("<script>", html)
        self.assertIn("attachment", report.headers["Content-Disposition"])

    def test_only_linked_open_issues_may_be_dispatched_and_preview_cannot_go_stale(self):
        r = self.observation_pair()
        plan = self.preview(r)
        bad = copy.deepcopy(r)
        bad["fieldRefs"][0]["point"] = 2
        self.preview(bad, 400)
        self.preview(dict(r, fieldRefs=r["fieldRefs"]*2), 400)
        self.preview(dict(r, planning=dict(r["planning"], required=[])), 400)
        self.preview(dict(r, fieldRefs=[dict(r["fieldRefs"][0], id=4654)]), 404)
        first = self.queue()[0]
        self.put(first["originRun"], first["id"], check(1, note="已改期", day="2099-02-01"))
        saved = self.client.post(self.base, headers=self.a, json=dict(
            id=str(uuid4()), name="过期任务", record=dict(r, planKey=plan["key"])))
        self.assertEqual(saved.status_code, 409)
        self.assertEqual(len(self.client.get(self.base, headers=self.a).json), 2)

    def test_replay_and_export_use_the_original_png_without_a_tile_service(self):
        region = sample(self)["snapshot"]["bounds"]
        snap = snapshot(region, 16, 3, 5, tile, lambda cells: [0]*len(cells))
        run = self.freeze(configure(snap, [-1], [temporary(-1, snap["cells"][7]["center"])], []))
        url = self.base+"/"+run
        self.assertEqual(self.client.get(url, headers=self.a).json["snapshot"], snap)
        html = self.client.get(url+"/report", headers=self.a).get_data(as_text=True)
        self.assertIn(snap["image"], html)
        self.assertNotIn("https://", html)
        self.assertIn("本次未回填", html)
