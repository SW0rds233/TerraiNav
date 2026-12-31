"""Hangzhou evidence and retry cases. All images, model calls and DEM requests are local doubles."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from test_registration import BOUNDS, ZOOM, api, tile
from models import Base, User
import terrain_evidence as evidence


def seen(value, detail):
    return dict(value=value, evidence=detail, reason=None)


def unclear(why):
    return dict(value=None, reason=why)


def example(i):
    row = dict(cover=seen("植被", "西侧可见成片树冠"), secondary="道路",
               boundary=seen("单一", "中央有一条连续边界"),
               features=seen("零散", "右侧有一段步道"))
    if i == 2:
        row.update(boundary=seen("未见", "图内全是树冠"), features=seen("未见", "无可见人工构筑物"),
                   secondary=None)
    if i == 4:
        row.update(boundary=seen("多处", "东侧有多段林地边界"),
                   features=seen("集中", "多条道路交会"))
    if i == 6:
        row.update(boundary=unclear("阴影"))
    if i == 8:
        row.update(boundary=unclear("地物混杂"))
    if i == 10:
        row.update(features=unclear("分辨率不足"))
    if i == 11:
        row.update(boundary=seen("未见", "同一块地表"))
    if i == 13:
        row.update(boundary=seen("多处", "两条地表边界"))
    row.update({"ID": 999, "坡度": "89°", "高程": "9999m", "威胁等级": "3级"})
    return [row]


class EvidenceFixture:
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.session = sessionmaker(bind=engine)
        with self.session.begin() as db:
            db.add_all([User(username=name, email=name+"@example.invalid", password_hash="-")
                        for name in ("first", "other")])
        self.calls, self.fetches = [], []
        self.answer = example
        self.heights = lambda points: [20.] * len(points)
        self.analyzer = api.TerrainAnalyzer.__new__(api.TerrainAnalyzer)
        self.analyzer.max_workers = 2
        self.analyzer.model = "fixture"
        self.analyzer.account_id = 1
        self.analyzer.api_key = "private-example"
        self.analyzer._call_api = self.observe
        for mock in (patch.object(api, "UPLOAD_FOLDER", folder.name),
                     patch.object(api, "OUTPUT_FOLDER", folder.name),
                     patch.object(api, "get_db", self.session),
                     patch("database.get_db", self.session),
                     patch("inspection_history.get_db", self.session),
                     patch.dict(api._analyzers, {"offline": self.analyzer}),
                     patch.object(api, "_inspection_tile", tile),
                     patch.object(api, "_fetch_elevations", self.dem)):
            mock.start()
            self.addCleanup(mock.stop)
        self.client = api.app.test_client()
        self.headers = {"Authorization": "Bearer " + api.issue_session(1), "X-Session-Token": "offline"}
        self.other = {"Authorization": "Bearer " + api.issue_session(2), "X-Session-Token": "offline"}

    def observe(self, block, prompt):
        self.calls.append(block["id"])
        self.assertIn("reason", prompt)
        self.assertNotIn("数字°", prompt)
        return self.answer(block["id"])

    def dem(self, points):
        self.fetches.append(len(points))
        return self.heights(points)

    def run_map(self, **options):
        body = dict(**BOUNDS, zoom=ZOOM, rows=3, cols=5, start_point="0,0")
        body.update(options)
        with patch.object(api, "threading"):
            response = self.client.post("/api/analyze_map_region", json=body, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.data)
        self.task_id = response.json["task_id"]
        self.addCleanup(api.TASKS.pop, self.task_id, None)
        api.process_threat_task(self.task_id)
        self.url = "/api/analyze_map_region/" + self.task_id
        payload = self.client.get("/api/task_status/"+self.task_id, headers=self.headers).json
        self.assertEqual(payload["status"], "completed", payload["error"])
        return payload["result"]

    def retry(self, cell, action="model", revision=1, headers=None):
        return self.client.post(self.url+"/retry", headers=headers or self.headers,
                                json=dict(cell_id=cell, action=action, revision=revision))


class EvidenceCase(EvidenceFixture, unittest.TestCase):
    def test_abstain_retains_other_evidence_and_zero_is_not_missing(self):
        result = self.run_map()
        self.assertEqual(result["evidence"]["counts"],
                         dict(success=12, abstained=3, failed=0, not_requested=0))
        self.assertEqual(result["cells"][1]["score"], 0)
        self.assertIsNone(result["cells"][1]["missing"])
        self.assertEqual(result["cells"][3]["score"], 100)
        self.assertEqual(result["cells"][0]["slope_deg"], 0)
        self.assertEqual(result["cells"][0]["elevation_m"], 20)
        for i in (6, 8, 10):
            c = result["cells"][i-1]
            self.assertEqual(c["status"], "abstained")
            self.assertEqual(c["cover"], "植被")
            self.assertEqual(c["facts"][0]["secondary"], "道路")
            self.assertIsNone(result["threat_matrix"][c["row"]][c["col"]])
            self.assertIsNone(c["retry"])
            self.assertEqual(self.retry(i).status_code, 400)
        self.assertTrue(all(p["threat_score"] >= 50 for p in result["patrol_points"]))
        self.assertTrue(all(result["threat_matrix"][r][c] is not None for r, c in result["path_coords"]))
        self.assertEqual(len(self.calls), 15)
        self.assertEqual(self.fetches, [75])
        self.assertNotIn("private-example", json.dumps(result))

    def test_scoring_can_reuse_facts_without_mutating_the_prior_report(self):
        from terrainav.terrain.scoring import assess_cell

        visual = api.evidence.visual_facts("surface", example(1))
        dem = [dict(key="elevation", value=0, status="success"),
               dict(key="slope", value=10, status="success")]
        old = assess_cell({"id": 1}, visual, dem, "surface")
        self.assertNotIn("points", visual[1])
        self.assertEqual(old["score"], 50)
        incomplete = list(old["facts"][:3])
        incomplete[1] = dict(incomplete[1], status="abstained", value=None, reason="阴影")
        new = assess_cell(old, incomplete, old["facts"][3:], "surface")
        self.assertIsNone(new["score"])
        self.assertFalse(any("points" in f or "maximum" in f for f in new["facts"]))
        self.assertEqual(old["facts"][1]["points"], 30)
        self.assertEqual(old["score"], 50)

    def test_mixed_abstention_can_repair_only_failed_fields(self):
        def incomplete(i):
            row = example(i)
            if i == 1:
                row[0].update(boundary=unclear("阴影"), features={})
            return row

        self.answer = incomplete
        self.heights = lambda points: None
        old = self.run_map()
        cell = old["cells"][0]
        self.assertEqual(cell["status"], "abstained")
        self.assertEqual(cell["retry_actions"], ["model", "dem"])
        self.assertIsNone(cell["score"])
        self.assertEqual(self.retry(1, "image").status_code, 400)

        self.heights = lambda points: [21.] * len(points)
        corrected = self.retry(1, "dem").json["result"]
        self.assertEqual(len(self.calls), 15)
        self.assertEqual(corrected["cells"][0]["elevation_m"], 21)
        self.assertEqual(corrected["cells"][0]["retry_actions"], ["model"])
        self.assertEqual(corrected["cells"][0]["facts"][:3], cell["facts"][:3])
        self.answer = lambda i: [dict(example(4)[0], cover=seen("水域", "全图水面"))]
        new = self.retry(1, "model", revision=2).json["result"]
        updated = new["cells"][0]
        self.assertEqual(self.calls[15:], [1])
        self.assertEqual(updated["facts"][:2], cell["facts"][:2])
        self.assertEqual(updated["facts"][2]["value"], "集中")
        self.assertEqual(updated["retry_actions"], [])
        self.assertIsNone(updated["retry"])
        self.assertEqual(updated["quality"], "insufficient")
        self.assertIsNone(updated["score"])
        self.assertEqual(new["cells"][1:], old["cells"][1:])
        self.assertEqual(new["path_coords"], old["path_coords"])

    def test_failed_cell_retry_replay_and_isolation(self):
        def fail(i):
            if i == 12:
                raise TimeoutError("do not echo this provider error")
            return example(i)
        self.answer = fail
        old = self.run_map()
        self.assertEqual(old["cells"][11]["status"], "failed")
        self.assertNotIn("do not echo", json.dumps(old))
        self.answer = example
        self.assertEqual(self.retry(12, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get("/api/task_status/"+self.task_id, headers=self.other).status_code, 404)
        new = self.retry(12).json["result"]
        self.assertEqual(new["revision"], 2)
        self.assertEqual(new["snapshot_id"], old["snapshot_id"])
        self.assertEqual(new["evidence"]["counts"]["success"], 12)
        self.assertEqual(new["cells"][11]["score"], 50)
        self.assertEqual(self.retry(12).json["result"], new)
        self.assertEqual(self.retry(4, revision=1).status_code, 409)
        self.assertEqual(self.retry(12, revision=2).status_code, 400)
        self.assertEqual(new["cells"][:11]+new["cells"][12:], old["cells"][:11]+old["cells"][12:])
        self.assertEqual(self.calls[15:], [12])
        self.assertEqual(self.fetches, [75])

    def test_missing_imagery_is_not_a_refusal_and_recovers_in_place(self):
        with patch.object(api, "_inspection_tile", side_effect=OSError("offline")):
            old = self.run_map()
        self.assertEqual(self.calls, [])
        self.assertEqual(old["evidence"]["counts"]["not_requested"], 15)
        self.assertEqual(old["patrol_points"], [])
        self.assertIsNone(old["path_coords"])
        new = self.retry(4, action="image").json["result"]
        self.assertEqual(self.calls, [4])
        self.assertNotEqual(new["upload_url"], old["upload_url"])
        self.assertEqual(new["cells"][3]["center"], old["cells"][3]["center"])
        self.assertEqual(new["cells"][3]["score"], 100)
        self.assertEqual(new["evidence"]["counts"]["not_requested"], 14)
        self.assertIsNone(new["path_coords"])
        left, top, _, _ = new["cells"][3]["pixel_window"]
        for record, expected in ((old, 0), (new, 255)):
            with Image.open(self.root / Path(record["upload_url"]).name) as image:
                self.assertEqual(image.getpixel((left+10, top+10))[3], expected)
                self.assertEqual(image.getpixel((10, 10))[3], 0)

    def test_dem_outage_keeps_visual_score_and_retry_needs_no_model(self):
        self.heights = lambda points: None
        old = self.run_map()
        self.assertEqual(old["cells"][0]["score"], 50)
        self.assertEqual(old["cells"][0]["quality"], "partial")
        self.assertIsNone(old["cells"][0]["slope_deg"])
        self.heights = lambda points: [16, 12, 25, 30, 45]
        current = self.retry(1, "dem").json["result"]
        cell = current["cells"][0]
        self.assertEqual(cell["quality"], "complete")
        self.assertEqual(cell["elevation_m"], 16)
        self.assertGreater(cell["slope_deg"], 0)
        self.assertEqual(current["threat_matrix"], old["threat_matrix"])
        self.assertEqual(current["path_coords"], old["path_coords"])
        self.assertEqual(current["heatmap_url"], old["heatmap_url"])
        self.assertEqual(self.fetches, [75, 5])
        self.assertEqual(len(self.calls), 15)

    def test_text_ping_does_not_verify_images_or_share_the_model(self):
        model = Mock(base_url="https://example.invalid", model="fixture")
        model._client.chat.completions.create.return_value.choices = []
        with patch.object(api.TerrainAnalyzer, "create_analyzer", return_value=model):
            ping = self.client.post("/api/init", headers=self.headers, json={"api_key": "offline"}).json
        self.assertTrue(ping["text_connected"])
        self.assertFalse(ping["image_verified"])
        body = dict(**BOUNDS, rows=3, cols=5, zoom=ZOOM)
        wrong = dict(self.other, **{"X-Session-Token": ping["session_token"]})
        with patch.object(api, "_inspection_tile") as tile_source:
            self.assertEqual(self.client.post("/api/analyze_map_region", headers=wrong, json=body).status_code, 400)
            tile_source.assert_not_called()
        model._call_api.assert_not_called()

    def test_contours_use_dem_only_and_reject_subsample_scale(self):
        self.headers.pop("X-Session-Token")
        def surface(x, y, z, cols, rows):
            return Image.new("RGB", (cols*256, rows*256), "white")
        with patch.object(api, "_build_contour_image", surface):
            flat = self.run_map(tile_source="demcontour")
            self.assertEqual(flat["cells"][0]["score"], 0)
            self.assertEqual(flat["patrol_points"], [])
            self.assertEqual(flat["evidence"]["model_counts"]["not_requested"], 15)
            small = self.run_map(tile_source="demcontour", rows=10, cols=10)
        self.assertEqual(self.calls, [])
        self.assertEqual(small["evidence"]["counts"]["abstained"], 100)
        self.assertIsNone(small["cells"][0]["slope_deg"])
        self.assertIsNone(small["cells"][0]["retry"])
        self.assertEqual(self.fetches, [75, 100])

    def test_invalid_evidence_is_failure_not_a_silent_default(self):
        for field in [{}, {"value": "多处"}, {"value": "不存在", "evidence": "示例"},
                      {"value": None, "reason": "随意原因"}, {"value": "多处", "reason": "阴影"}]:
            raw = example(1)
            raw[0]["boundary"] = field
            facts = evidence.visual_facts("surface", raw)
            self.assertEqual(facts[1]["status"], "failed")
            self.assertEqual(facts[0]["status"], "success")
        raw = example(1)
        raw[0]["boundary"] = seen("未见", "没有水面")
        self.assertEqual(evidence.visual_facts("shore", raw)[2]["status"], "failed")
        self.answer = lambda i: [{"cover": "错误的协议"}]
        result = self.run_map()
        self.assertEqual(result["evidence"]["counts"]["failed"], 15)
        self.assertEqual(result["threat_matrix"], [[None]*5]*3)
        self.assertEqual(result["patrol_points"], [])

    def test_shore_retry_rechecks_earlier_visible_features(self):
        def partial(i):
            raw = example(i)
            if i == 1:
                raw[0]["boundary"] = {}
            return raw
        self.answer = partial
        old = self.run_map(profile="shore")
        self.assertEqual(old["cells"][0]["status"], "failed")
        self.assertEqual(old["cells"][1]["score"], 0)
        self.answer = lambda i: example(2)  # New boundary conflicts with earlier shoreline features.
        revised = self.retry(1).json["result"]["cells"][0]
        self.assertIsNone(revised["score"])
        self.assertEqual(revised["facts"][2], old["cells"][0]["facts"][2])
        self.assertEqual(revised["facts"][1]["reason"], "临岸地物与岸线判读冲突")
        self.answer = example
        self.assertEqual(self.retry(1, revision=2).json["result"]["cells"][0]["score"], 50)
        self.assertEqual(self.calls[15:], [1, 1])

    def test_shore_retry_validates_only_the_fields_that_will_be_adopted(self):
        self.answer = lambda i: [dict(example(1)[0], features={})] if i == 1 else example(i)
        original = self.run_map(profile="shore")["cells"][0]
        self.assertEqual(original["facts"][1]["value"], "单一")
        self.answer = lambda i: [dict(example(1)[0], boundary=seen("未见", "新判读的交界不会被采纳"))]
        updated = self.retry(1).json["result"]["cells"][0]
        self.assertEqual(updated["facts"][1]["value"], "单一")
        self.assertEqual(updated["facts"][2]["value"], "零散")
        self.assertEqual(updated["score"], 50)

    def test_history_is_idempotent_immutable_and_account_bound(self):
        self.heights = lambda points: None
        original = self.run_map()
        archive = lambda headers: self.client.post(self.url+"/archive", headers=headers,
                                                   json=dict(name="杭州核查", revision=1))
        self.assertEqual(archive(self.other).status_code, 403)
        history_id = archive(self.headers).json["history_id"]
        self.assertEqual(archive(self.headers).json["history_id"], history_id)
        self.heights = lambda points: [12] * len(points)
        self.assertEqual(self.retry(1, "dem").json["result"]["revision"], 2)
        url = f"/api/history/{history_id}"
        self.assertEqual(self.client.get(url, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get(url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(url+"/terrain", headers=self.other).status_code, 404)
        self.assertEqual(self.client.delete(url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(url+"/terrain", headers=self.headers).json["result"], original)
        self.assertEqual(self.client.delete(url, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get(url+"/terrain", headers=self.headers).status_code, 404)
