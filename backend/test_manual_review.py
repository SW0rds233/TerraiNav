"""Hangzhou C.1. Tests use local pixels and a model double, never online requests."""
import json
import unittest
from pathlib import Path

from test_terrain_evidence import EvidenceFixture, api


CASES = json.loads((Path(__file__).parent.parent / "contracts/hangzhou-review.json").read_text("utf-8"))["cases"]


def edit(cell_id, field, action="set", **kwargs):
    return dict(cell_id=cell_id, field=field, action=action, reason="对照杭州现场记录",
                origin="巡查记录", observed_at=None, applies=True, **kwargs)


class ReviewFixture(EvidenceFixture):
    def create_branch(self, **options):
        self.source = self.run_map(**options)
        return self.archive_copy()

    def archive_copy(self):
        self.initial_calls = len(self.calls)
        response = self.client.post(self.url + "/archive", headers=self.headers,
                                    json=dict(name="西湖复核", revision=self.source["revision"]))
        self.history_url = "/api/history/" + str(response.json["history_id"])
        api.TASKS.pop(self.task_id)
        self.root_url = self.history_url + "/reviews"
        response = self.client.post(self.root_url, headers=self.headers, json=dict(request_id=f"start-{self.task_id}"))
        self.assertEqual(response.status_code, 200, response.data[:300])
        self.branch_id = response.json["view"]["branch_id"]
        self.branch_url = "/api/reviews/" + self.branch_id
        return response.json["view"]

    def send(self, path, revision=1, user=None, **payload):
        return self.client.post(self.branch_url + "/" + path, headers=user or self.headers,
                                json=dict(base_revision=revision, **payload))

    def preview(self, edits, revision=1):
        response = self.send("preview", revision, edits=edits)
        self.assertEqual(response.status_code, 200, response.data[:300])
        return response.json["preview"]

    def apply(self, preview, edits, revision=1, key="apply"):
        return self.send("apply", revision, edits=edits, request_id=key, preview_id=preview["preview_id"])

    def view(self, revision=None):
        suffix = "?revision=" + str(revision) if revision else ""
        response = self.client.get(self.branch_url + suffix, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.data[:300])
        return response.json["view"]


class ManualReview(ReviewFixture, unittest.TestCase):
    def test_fill_08_preview_and_apply_remain_separate(self):
        base = self.create_branch()
        self.assertEqual(base["revision"], 1)
        edits = [edit(8, "boundary", value="单一")]
        preview = self.preview(edits)
        changed = preview["result"]["cells"][7]
        self.assertEqual(changed["score"], 50)
        self.assertEqual(changed["facts"][1]["points"], 30)
        self.assertEqual(changed["facts"][2]["points"], 20)
        self.assertEqual(changed["model_status"], "abstained")
        self.assertEqual(preview["result"]["evidence"]["model_counts"], self.source["evidence"]["model_counts"])
        self.assertEqual(preview["result"]["evidence"]["counts"]["success"], 13)
        self.assertEqual(self.view()["result"]["cells"][7]["status"], "abstained")
        applied = self.apply(preview, edits)
        self.assertEqual(applied.status_code, 200, applied.data[:200])
        self.assertEqual(applied.json["view"]["revision"], 2)
        self.assertEqual(self.view()["result"], preview["result"])
        self.assertEqual(self.view(1)["result"], self.source)
        self.assertEqual(self.client.get(self.history_url + "/terrain", headers=self.headers).json["result"], self.source)
        self.assertEqual(len(self.calls), self.initial_calls)

    def test_hangzhou_matrix_from_same_source_and_independent_task(self):
        self.create_branch()
        for case in CASES:
            i = case["cell_id"]
            item = edit(**{k: v for k, v in case.items() if k not in ("before", "after")})
            preview = self.preview([item])
            data = preview["result"]
            self.assertEqual(self.source["cells"][i - 1]["score"], case["before"])
            self.assertEqual(data["cells"][i - 1]["score"], case["after"])
            self.assertEqual(data["start_point"], self.source["start_point"])
            if i == 2:
                self.assertEqual(preview["summary"]["must"], [2])
                self.assertEqual(data, self.source)
            if i == 1:
                self.assertNotIn(1, [p["cell_id"] for p in data["patrol_points"]])
                self.assertEqual(self.view()["result"]["cells"][0]["score"], 50)
            if i == 4:
                self.assertTrue(data["cells"][3]["facts"][1]["locked"])
        self.assertEqual(len(self.calls), 15)

    def test_preview_requires_same_selection_and_correct_owner(self):
        self.create_branch()
        edits = [edit(1, "features", value="未见")]
        preview = self.preview(edits)
        self.assertEqual(self.apply(preview, [edit(1, "features", value="集中")]).status_code, 409)
        self.assertEqual(self.send("preview", edits=[dict(edits[0], score=100)]).status_code, 400)
        self.assertEqual(self.send("preview", edits=[dict(edits[0], cell_id=False)]).status_code, 400)
        self.assertEqual(self.send("preview", edits=edits, user=self.other).status_code, 404)
        self.assertEqual(self.client.get(self.branch_url).status_code, 401)
        self.assertEqual(self.client.get(self.root_url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(self.branch_url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(self.root_url, headers=self.headers).json["branches"][0]["revision"], 1)
        self.assertEqual(self.apply(preview, edits).status_code, 200)
        self.assertEqual(self.apply(preview, edits).json["view"]["revision"], 2)
        self.assertEqual(self.apply(preview, edits, key="stale").status_code, 409)
        self.assertEqual(self.apply(preview, [edit(2, "must", "add")]).status_code, 409)
        self.assertEqual(self.view()["revision"], 2)

    def test_draft_and_partial_selection(self):
        self.create_branch()
        edits = [edit(2, "must", "add", due="2026-12-30"), edit(1, "features", value="错误"),
                 edit(8, "boundary", value="单一", enabled=False), edit(8, "clue", "add")]
        with self.client as client:
            def save(generation):
                return client.put(self.branch_url + "/draft", headers=self.headers,
                                  json=dict(base_revision=1, edits=edits, generation=generation))

            self.assertEqual(save(0).status_code, 200)
            self.assertEqual(save(0).status_code, 409)
            self.assertEqual(save(1).status_code, 200)
        self.assertEqual(self.view()["draft"]["edits"], edits)
        self.assertEqual(self.view()["result"], self.source)
        preview = self.preview(edits)
        self.assertEqual([r["status"] for r in preview["outcomes"]], ["ready", "failed", "skipped", "ready"])
        current = self.apply(preview, edits).json["view"]
        self.assertEqual(current["result"], self.source)
        self.assertEqual(current["summary"]["must"], [2])
        self.assertEqual(current["summary"]["pending"], [8])
        self.assertEqual(current["draft"]["edits"], edits[1:3])
        self.assertEqual(len(current["edits"]), 2)
        self.assertEqual(current["edits"][0]["actor"], 1)
        self.assertEqual(current["edits"][0]["due"], "2026-12-30")

    def test_dispute_lock_release_and_undo_dependencies(self):
        self.create_branch()

        def adopt(items, revision):
            response = self.apply(self.preview(items, revision), items, revision, key=str(revision))
            self.assertEqual(response.status_code, 200, response.data[:250])
            return response.json["view"]

        adopt([edit(4, "boundary", "confirm", lock=True), edit(4, "must", "add")], 1)
        refused = self.preview([edit(4, "boundary", "dispute")], 2)
        self.assertEqual(refused["outcomes"][0]["status"], "conflict")
        self.assertEqual(self.apply(refused, [edit(4, "boundary", "dispute")], 2).status_code, 400)
        adopt([edit(4, "boundary", "unlock")], 2)
        current = adopt([edit(4, "boundary", "dispute")], 3)
        self.assertIsNone(current["result"]["cells"][3]["score"])
        self.assertEqual(current["summary"]["must"], [4])
        self.assertEqual(current["summary"]["pending"], [4])
        self.assertNotIn(4, [p["cell_id"] for p in current["result"]["patrol_points"]])
        self.assertEqual(self.send("preview", 4, undo_revision=2).status_code, 409)
        undo = self.send("preview", 4, undo_revision=4).json["preview"]
        restored = self.send("apply", 4, undo_revision=4, request_id="undo", preview_id=undo["preview_id"])
        self.assertEqual(restored.json["view"]["revision"], 5)
        self.assertEqual(restored.json["view"]["summary"]["pending"], [])
        self.assertEqual(self.view()["result"]["cells"][3]["score"], 100)
        self.assertIsNone(self.view(4)["result"]["cells"][3]["score"])

    def test_missing_imagery_and_measurements_have_separate_limits(self):
        from unittest.mock import patch
        with patch.object(api, "_inspection_tile", side_effect=OSError()):
            self.create_branch()
        preview = self.preview([edit(15, "note", "add"), edit(15, "must", "add"),
                                edit(15, "boundary", value="单一"), edit(15, "slope", value="陡")])
        self.assertEqual([r["status"] for r in preview["outcomes"]], ["ready", "ready", "failed", "failed"])
        self.assertEqual(preview["result"]["cells"][14]["quality"], "missing")
        self.assertIsNone(preview["result"]["cells"][14]["score"])
        self.assertEqual(self.initial_calls, 0)

    def test_relief_requires_measurement_and_scale(self):
        self.create_branch(profile="relief", tile_source="demcontour")
        invalid = self.preview([edit(2, "slope", value=20), edit(3, "features", value="零散")])
        self.assertFalse(invalid["edits"])
        good = self.preview([edit(2, "slope", value=20, unit="°", scale_m=110)])
        self.assertEqual(good["result"]["cells"][1]["score"], 50)
        self.assertEqual(self.calls, [])

    def test_hangzhou_mixed_source_and_retry_before_review(self):
        from unittest.mock import patch
        from test_terrain_evidence import example

        capture = api.capture_region

        def missing_last(*args, **kwargs):
            image, cells = capture(*args, **kwargs)
            cells[14]["missing"] = "影像缺失"
            return image, cells

        def initial(cell):
            if cell == 12:
                raise TimeoutError()
            return example(cell)

        self.answer = initial
        with patch.object(api, "capture_region", missing_last):
            initial_report = self.run_map()
        self.assertEqual([initial_report["cells"][i - 1]["status"] for i in (10, 12, 15)],
                         ["abstained", "failed", "not_requested"])
        self.assertNotIn(15, self.calls)
        self.answer = example
        prior = len(self.calls)
        self.source = self.retry(12).json["result"]
        self.assertEqual(self.calls[prior:], [12])
        self.assertEqual(self.source["cells"][11]["score"], 50)
        self.assertEqual(self.archive_copy()["source_revision"], 2)
        items = [edit(10, "clue", "add"), edit(15, "note", "add")]
        revised = self.apply(self.preview(items), items).json["view"]
        self.assertEqual(revised["result"], self.source)
        self.assertEqual(revised["result"]["cells"][9]["facts"][2]["reason"], "分辨率不足")
        self.assertEqual(revised["result"]["cells"][14]["quality"], "missing")
        plan = self.send("rejudge/plan", 2, cell_ids=[10, 15], fields=["features"],
                         clue="核实是否能辨认地物").json["plan"]
        self.assertEqual([item["status"] for item in plan["items"]], ["send", "skipped"])
        self.assertEqual(self.calls[prior:], [12])

    def test_audit_uses_adopted_values_and_notes_never_replan(self):
        from unittest.mock import patch

        self.create_branch()
        items = [edit(1, "features", value="未见"), edit(4, "boundary", "confirm", value="未见")]
        current = self.apply(self.preview(items), items).json["view"]
        self.assertEqual(current["edits"][1]["value"], "多处")
        with patch("terrainav.review.projection.select_candidates", side_effect=AssertionError("replanned")):
            notes = [edit(4, "must", "add", value="未见", lock=True)]
            preview = self.preview(notes, 2)
            self.assertNotIn("value", preview["edits"][0])
            self.assertNotIn("lock", preview["edits"][0])
            self.assertEqual(current["result"], preview["result"])

    def test_shore_requires_consistent_boundary_and_features(self):
        self.create_branch(profile="shore")
        items = [edit(1, "boundary", value="未见"), edit(1, "must", "add")]
        partial = self.preview(items)
        self.assertEqual([row["status"] for row in partial["outcomes"]], ["conflict", "ready"])
        self.assertEqual(partial["result"], self.source)
        self.assertEqual(partial["summary"]["must"], [1])
        consistent = self.preview(items + [edit(1, "features", value="未见")])
        self.assertEqual(len(consistent["edits"]), 3)
        self.assertEqual(consistent["result"]["cells"][0]["score"], 0)
