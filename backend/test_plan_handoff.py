"""D-to-E source locks, original evidence scope and account isolation."""
import unittest
from uuid import uuid4
import test_handoff as d
from test_plan_freeze import configure, lightweight, temporary


class PlanHandoff(unittest.TestCase):
    def setUp(self):
        fixture = d.Handoff("test_frozen_v2_replay_release_and_ownership")
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.case = fixture

    def draft(self, handoff):
        output = self.case.read(handoff["id"]).json
        snap = output["snapshot"]
        record = configure(snap, handoff["points"], [], handoff["must"],
                           [self.case.registry[i-1] for i in handoff["points"]], output["start"])
        record["handoff"] = dict(id=handoff["id"], released={})
        return record

    def preview(self, record, status=200, headers=None):
        result = self.case.client.post(d.RUNS+"/plan", headers=headers or self.case.headers, json=lightweight(record))
        self.assertEqual(result.status_code, status, result.data[:180])
        return result.json

    def test_assign_pending_must_to_temporary_and_freeze_mixed_task(self):
        case = self.case
        record = self.draft(case.transfer())
        self.assertEqual(self.preview(record)["status"], "unlocated")
        self.preview(record, 404, case.other)
        record["planning"]["required"] = []
        self.preview(record, 400)
        record["planning"]["required"] = [2, 3]
        record["planning"]["postponed"] = {"cell:6:must": "交下一班核查"}
        self.assertEqual(self.preview(record)["status"], "ok")
        record["planning"]["postponed"] = {}
        record["points"] = [1, 2, 3, -1]
        record["temporary"] = [temporary(-1, record["snapshot"]["cells"][5]["center"], "cell:6:must")]
        record["planning"]["dwell"]["-1"] = 90
        record["planning"]["weights"]["-1"] = 1
        self.preview(record, 400)
        record["planning"]["required"] = [2, 3, -1]
        record["pointInfo"]["-1"] = dict(name="现场核实", items="格 06")
        plan = self.preview(record)
        self.assertTrue({2, 3, -1} <= set(plan["selected"]["visits"]))
        record["planKey"] = plan["key"]
        ticket = dict(id=str(uuid4()), name=record["name"], record=record)
        response = case.client.post(d.RUNS, headers=case.headers, json=ticket)
        self.assertEqual(response.status_code, 200, response.data[:200])
        saved = case.client.get(d.RUNS+"/"+ticket["id"], headers=case.headers).json
        self.assertEqual(saved["plan"], plan)
        self.assertEqual(saved["handoff"]["source"], case.link)
        self.assertEqual(len(case.calls), 15)
        record["temporary"][0].update(lat=record["snapshot"]["cells"][0]["center"][0])
        self.preview(record, 400)

    def test_region_intersection_not_just_parent_cell(self):
        case = self.case
        case.setup_case()
        region = case.accept(d.area(category="must"))["result"]["local"]["regions"][0]
        case.link.update(revision=2)
        record = self.draft(case.post([]).json["handoff"])
        record.update(points=[-1])
        record["planning"].update(dwell={"-1":60}, weights={"-1":1}, required=[-1])
        for i, status in [(0, 200), (1, 400), (3, 400)]:
            f = case.registry[i]
            record["temporary"] = [temporary(-1, [f["lat"], f["lng"]], "region:" + region["id"])]
            self.preview(record, status)
