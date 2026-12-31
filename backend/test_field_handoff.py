"""Boundary cases for old records, source identity and feedback without reclassification."""
import gzip
import json
import unittest
from uuid import uuid4

import inspection_history
import test_field as field
import test_plan_handoff as base
from models import InspectionResult, InspectionRun
from test_handoff import RUNS


class FieldSources(unittest.TestCase):
    setUp = base.PlanHandoff.setUp
    draft = base.PlanHandoff.draft
    preview = base.PlanHandoff.preview

    def test_immutable_review_link_with_multiple_sources_and_temporary_point(self):
        c = self.case
        r = self.draft(c.transfer())
        r["points"].append(-1)
        r["temporary"] = [base.temporary(-1, r["snapshot"]["cells"][5]["center"], "cell:6:must")]
        r["planning"]["required"].append(-1)
        r["planning"]["dwell"]["-1"] = 90
        r["planning"]["weights"]["-1"] = 1
        r["pointInfo"]["-1"] = dict(name="现场核实", items="格 06")
        r["planKey"] = self.preview(r)["key"]
        run = str(uuid4())
        res = c.client.post(RUNS, headers=c.headers, json=dict(id=run, name=r["name"], record=r))
        self.assertEqual(res.status_code, 200, res.data[:240])
        url = RUNS+"/"+run
        original = c.client.get(url, headers=c.headers).json
        items = c.client.get(url+"/field", headers=c.headers).json["items"]
        keys = {(i["point"], i["evidence"]["item"]["key"]): i["id"] for i in items}
        self.assertIn((-1, "cell:6:must"), keys)
        number = keys[(2, "cell:8:clue")]
        put = lambda body: c.client.put(url+f"/issues/{number}", json=body, headers=c.headers)
        for data in [dict(note=""), dict(verdict="也许"), dict(status="已解决", reviewDate=""),
                     dict(status="需复查", reviewDate=""), dict(revision=True), dict(reviewDate="2026-02-30")]:
            self.assertEqual(put(dict(field.check(), **data)).status_code, 400)
        self.assertEqual(put(field.check(status="无法核实", note="现场遮挡", verdict="未核实")).status_code, 200)
        path = RUNS+"/field/evidence/"+str(c.link["history_id"])
        data = {i["id"]: i for i in c.client.get(path, headers=c.headers).json["items"]}
        self.assertEqual(data[number]["evidence"]["source"], c.link)
        self.assertEqual(data[number]["events"][0]["note"], "现场遮挡")
        self.assertEqual(data[keys[(2, "cell:8:must")]]["status"], "待核验")
        self.assertEqual(c.client.get(path, headers=c.other).json["items"], [])
        self.assertEqual(original, c.client.get(url, headers=c.headers).json)
        self.assertEqual(c.view()["result"]["cells"], c.source["cells"])
        self.assertEqual(len(c.calls), 15)


class EarlierHistory(unittest.TestCase):
    setUp = field.setup

    def test_legacy_import_is_explicit_idempotent_and_keeps_old_point_identity(self):
        snapshot = field.sample(self)["snapshot"]
        r = dict(version=1, points=[8], start=1, due=[], snapshot=snapshot, speed=4, budget=58)
        run = str(uuid4())
        with inspection_history.get_db() as db, db.begin():
            db.add(InspectionRun(id=run, name="旧格心", user_id=1, payload=gzip.compress(json.dumps(r).encode())))
            db.flush()
            db.add(InspectionResult(run_id=run, point_id=8, point_name="旧格心", revision=3,
                                    note="现场记录", status="发现异常", review_date=field.TODAY))
        get = lambda path: self.client.get(self.base+path, headers=self.a).json
        self.assertEqual(get("/"+run+"/field")["items"], [])
        self.assertEqual(get("/field/queue")["legacy"][0]["point"], 8)
        url = self.base+"/"+run+"/field"
        imported = self.client.post(url, headers=self.a).json
        self.assertEqual(self.client.post(url, headers=self.a).json, imported)
        i, = imported["items"]
        self.assertEqual(i["name"], "旧格心")
        self.assertIsNone(i["events"][0]["recorded"])
        self.assertIsNone(i["facility"])
        self.assertEqual((i["cell"], i["revision"], i["events"][0]["note"]), (8, 3, "现场记录"))
        self.assertFalse(get("/field/queue")["legacy"])
        self.assertEqual(get("/"+run), r)
