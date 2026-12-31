"""Authenticated preview, freeze and replay using Hangzhou temporary checkpoints."""
import copy
from uuid import uuid4
from unittest.mock import patch
import unittest

from inspection import capture_region
import test_facilities
from test_registration import tile
from test_budget_planner import CASE


def configure(snap, points, temporary, must, facilities=(), start=1):
    return dict(version=3, name="杭州核查", snapshot=snap, start=start, points=points, due=[],
                facilities=list(facilities), temporary=temporary, speed=4, budget=58, classified=False,
                pointInfo={str(i): dict(name="核查点"+str(i), items="") for i in points},
                planning=dict(mode="timed", strategy="smart", objective="coverage", required=must,
                              dwell={str(i): 60 for i in points}, weights={str(i): 1 for i in points},
                              postponed={}))


def temporary(i, position, issue=None):
    return dict(id=i, lat=position[0], lng=position[1], issue=issue)


def lightweight(record):
    snap = record["snapshot"]
    data = {k: record[k] for k in ("version", "start", "points", "due", "speed", "budget", "planning", "temporary")}
    if "handoff" in record:
        data["handoff"] = record["handoff"]
    data["snapshot"] = {k: snap[k] for k in ("rows", "cols", "bounds", "cells")}
    return data


class Freeze(unittest.TestCase):
    setUp = test_facilities.FacilityTest.setUp
    save = test_facilities.FacilityTest.save
    register = test_facilities.FacilityTest.register
    check_result = test_facilities.FacilityTest.check_result

    def draft(self):
        cells = capture_region(CASE["bounds"], 16, 3, 5, tile)[1]
        snap = dict(rows=3, cols=5, bounds=CASE["bounds"], cells=cells, image="data:image/png;base64,fixture")
        ids = [-i for i in CASE["cells"]]
        return configure(snap, ids, [temporary(i, cells[-i-1]["center"]) for i in ids], [-15])

    def preview(self, record, status=200):
        response = self.client.post(self.base+"/plan", headers=self.a, json=lightweight(record))
        self.assertEqual(response.status_code, status, response.data[:160])
        return response.json

    def test_freeze_history_does_not_solve_again_or_register_temporary_points(self):
        record = self.draft()
        self.assertEqual(self.client.post(self.base+"/plan", json=lightweight(record)).status_code, 401)
        plan = self.preview(record)
        self.assertEqual(plan["selected"]["visits"], [-15])
        record["planKey"] = plan["key"]
        ticket = dict(id=str(uuid4()), name="杭州", record=record)
        for _ in range(2):
            self.assertEqual(self.client.post(self.base, headers=self.a, json=ticket).status_code, 200)
        url = self.base+"/"+ticket["id"]
        with patch("terrainav.planning.records.solve", side_effect=AssertionError("unexpected replay calculation")):
            self.check_result(url, -15, "核查点-15", 15)
            self.assertEqual(self.client.put(url+"/results/-2", headers=self.a, json=dict(
                status="已完成", note="", revision=0, reviewDate="")).status_code, 400)
            saved = self.client.get(url, headers=self.a).json
            self.assertEqual(saved["plan"], plan)
            self.assertEqual(saved["temporary"], record["temporary"])
            self.assertNotIn("planKey", saved)
            self.assertEqual(self.client.get(url, headers=self.b).status_code, 404)
            self.assertEqual(self.client.get(self.base+"/facilities", headers=self.a).json, [])
            self.assertEqual(len(self.client.get(self.base, headers=self.a).json), 1)

    def test_stale_input_forged_route_and_budget_overrun(self):
        draft = self.draft()
        plan = self.preview(draft)
        draft["planKey"] = plan["key"]
        self.assertEqual(self.save(dict(draft, plan=dict(plan, selected={})))[0].status_code, 400)
        for change in (dict(budget=59), dict(speed=5), dict(start=2)):
            self.assertEqual(self.save(dict(draft, **change))[0].status_code, 409)
        draft["planning"]["dwell"]["-15"] += 1
        self.assertEqual(self.save(draft)[0].status_code, 409)
        draft["budget"] = 57
        fail = self.preview(draft)
        self.assertIsNone(fail["selected"])
        self.assertEqual(self.save(dict(draft, planKey=fail["key"]))[0].status_code, 400)
        draft["budget"] = 58
        draft["planning"]["strategy"] = "nearest"
        conflict = self.preview(draft)
        self.assertEqual(conflict["status"], "conflict")
        self.assertEqual(self.save(dict(draft, planKey=conflict["key"]))[0].status_code, 400)

    def test_validate_point_identity_spatial_data_and_dwell(self):
        record = self.draft()
        def reject(edit):
            bad = copy.deepcopy(record)
            edit(bad)
            self.preview(bad, 400)
        reject(lambda r: r["temporary"][0].update(id=15))
        reject(lambda r: r["temporary"][0].update(lat=30.1))
        reject(lambda r: r["temporary"][0].update(issue="forged"))
        reject(lambda r: r["snapshot"]["cells"][14].update(missing="无图"))
        reject(lambda r: r["snapshot"]["cells"][0].update(center=[0, 0]))
        reject(lambda r: r["planning"]["dwell"].update({"-15": -60}))
        reject(lambda r: r["planning"]["weights"].update({"-15": True}))
        reject(lambda r: r["planning"].update(required=[-15, -15]))
        reject(lambda r: r["planning"].update(mode="unknown"))
        reject(lambda r: r.update(budget=True))

    def test_due_includes_required_and_new_dates_do_not_change_the_frozen_sequence(self):
        record = self.draft()
        record["planning"]["mode"] = "due"
        record["due"] = [-2]
        plan = self.preview(record)
        self.assertEqual(plan["eligible"], [-15, -2])
        self.assertEqual(plan["selected"]["visits"], [-15])
        record["planning"]["mode"] = "all"
        record["budget"] = 1
        plan = self.preview(record)
        self.assertEqual(len(plan["selected"]["visits"]), 5)
        self.assertAlmostEqual(plan["selected"]["seconds"]/60, 67.46, places=2)
        response, url = self.save(dict(record, planKey=plan["key"]))
        self.assertEqual(response.status_code, 200)
        self.check_result(url, -2, "核查点-2", 2)
        self.assertEqual(self.client.get(url, headers=self.a).json["plan"], plan)
