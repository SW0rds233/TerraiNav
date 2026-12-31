"""C+ Hangzhou. Region inputs are [latitude, longitude], independent of a screen or grid."""
import json
from pathlib import Path
import unittest

from test_manual_review import ReviewFixture, edit

SAMPLE = json.loads((Path(__file__).parents[1] / "contracts/hangzhou-region.json").read_text("utf-8"))
SHAPE = {k: SAMPLE[k] for k in ("crs", "vertices", "shape")}


def area(**extra):
    return {**dict(kind="region", geometry=SHAPE, category="clue", reason="沿岸可能在施工",
                   origin="巡查记录", valid_from="2026-12-28", valid_to="2027-01-05",
                   excluded=SAMPLE["excluded"]), **extra}


class LocalFixture(ReviewFixture):
    def propose(self, op, revision=1):
        response = self.send("preview", revision, spatial=op)
        self.assertEqual(response.status_code, 200, response.data[:280])
        return response.json["preview"]

    def accept(self, op, revision=1, key=None):
        preview = self.propose(op, revision)
        result = self.send("apply", revision, spatial=op, preview_id=preview["preview_id"],
                           request_id=key or f"save-{revision}")
        self.assertEqual(result.status_code, 200, result.data[:300])
        return result.json["view"]


class RegionReview(LocalFixture, unittest.TestCase):
    def test_clip_exclude_and_regrid(self):
        self.create_branch()
        raw = self.send("regions/match", geometry=SHAPE)
        self.assertEqual(raw.status_code, 200, raw.data[:180])
        match = raw.json["match"]
        self.assertEqual([m["cell_id"] for m in match["matches"]], [7, 8, 9])
        for m in match["matches"]:
            self.assertAlmostEqual(m["fraction"], SAMPLE["coverage"][str(m["cell_id"])], places=5)
        preview = self.propose(area())
        self.assertEqual(self.view()["revision"], 1)
        self.assertNotIn("local", self.view()["result"])
        self.assertEqual(preview["result"]["patrol_points"], self.source["patrol_points"])
        self.assertEqual(self.send("apply", spatial=area(excluded=[]), preview_id=preview["preview_id"],
                                   request_id="mismatch").status_code, 409)
        current = self.accept(area())
        self.assertEqual(current["notes"], {})
        self.assertEqual(current["result"]["cells"], self.source["cells"])
        self.assertEqual(len(self.calls), 15)
        region = current["result"]["local"]["regions"][0]
        self.assertEqual(region["geometry"], SHAPE)
        self.assertEqual(region["excluded"], [9])
        self.assertEqual([m["cell_id"] for m in region["matches"]], [7, 8])
        self.assertEqual(region["valid_to"], "2027-01-05")
        ref = dict(branch_id=self.branch_id, revision=2, region_id=region["id"])
        self.create_branch(rows=6, cols=10)
        catalog = self.client.get(self.branch_url + "/regions/sources", headers=self.headers)
        self.assertEqual(catalog.json["sources"][0]["reference"], ref)
        new = self.send("regions/match", reference=ref).json["match"]
        self.assertEqual(new["geometry"], SHAPE)
        self.assertAlmostEqual(new["area_m2"], region["area_m2"], delta=0.02)
        self.assertEqual([m["cell_id"] for m in new["matches"]], [23, 24, 25, 26, 33, 34, 35, 36])
        self.assertNotIn("local", self.view()["result"])
        copied = self.accept(dict(kind="region", reference=ref, excluded=[23]))
        adopted = copied["result"]["local"]["regions"][0]
        self.assertEqual(adopted["reference"], ref)
        self.assertEqual(adopted["reason"], region["reason"])
        self.assertLess(adopted["area_m2"], region["area_m2"])

    def test_lifecycle_isolated_from_parent_notes(self):
        self.create_branch()
        first = self.accept(area(category="must"))
        self.assertEqual(first["summary"]["must"], [])
        self.assertEqual(first["result"]["local"]["regions"][0]["category"], "must")
        items = [edit(2, "note", "add")]
        kept = self.apply(self.preview(items, 2), items, 2).json["view"]
        self.assertEqual(kept["result"]["local"], first["result"]["local"])
        undo = self.send("preview", 3, undo_revision=2).json["preview"]
        final = self.send("apply", 3, undo_revision=2, preview_id=undo["preview_id"], request_id="undo")
        self.assertNotIn("local", final.json["view"]["result"])
        self.assertIn("2", final.json["view"]["notes"])
        self.assertEqual(self.view(2)["result"]["local"], first["result"]["local"])

    def test_bad_and_out_of_scope_boundaries_rejected(self):
        self.create_branch()
        a, b, c, d = SHAPE["vertices"]
        for invalid in (dict(SHAPE, vertices=[a, c, b, d], shape="freehand"),
                        dict(SHAPE, vertices=[a, b, b]), dict(SHAPE, crs="EPSG:3857"),
                        dict(SHAPE, vertices=[a, b, [100, 80]]), dict(SHAPE, vertices=[a] * 200)):
            self.assertEqual(self.send("regions/match", geometry=invalid).status_code, 400)
        self.assertEqual(self.send("regions/match", geometry=SHAPE, user=self.other).status_code, 404)
        self.assertEqual(self.send("regions/match", geometry=SHAPE, revision=2).status_code, 409)
        for op in (area(excluded=[15]), area(excluded=[7, 8, 9]), area(valid_to="2026-01-01"),
                   area(score=100), area(category="fact")):
            self.assertEqual(self.send("preview", spatial=op).status_code, 400)
        self.assertEqual(self.view()["revision"], 1)

    def test_only_positive_area_counts_and_freehand_concavity(self):
        self.create_branch()
        cell = self.source["cells"][7]
        (north, west), (south, east) = cell["nw"], cell["se"]
        lat, lon = cell["center"]
        vertices = [[north, west], [north, east], [lat, east], [lat, lon], [south, lon], [south, west]]
        for shape in ("freehand", "polygon"):
            result = self.send("regions/match", geometry=dict(SHAPE, shape=shape, vertices=vertices))
            hits = result.json["match"]["matches"]
            self.assertEqual([m["cell_id"] for m in hits], [8])
            self.assertAlmostEqual(hits[0]["fraction"], .75, delta=.0001)
