"""Round D. Exercise the real review and inspection endpoints on a private Hangzhou sample."""
import json
from pathlib import Path
import unittest
from uuid import uuid4
from unittest.mock import patch

from test_manual_review import api, edit
from test_region_review import LocalFixture, area
from test_refinement import request

SAMPLE = json.loads((Path(__file__).parents[1] / "contracts/hangzhou-handoff.json").read_text("utf-8"))
ROOT = "/api/inspection_handoffs"
RUNS = "/api/inspection_runs"


def choice(key, ids=(), must=(), action="assign", reason=""):
    return dict(key=key, ids=list(ids), must=list(must), action=action, reason=reason)


class Handoff(LocalFixture, unittest.TestCase):
    def setup_case(self):
        branch = self.create_branch()
        self.link = dict(history_id=branch["history_id"], snapshot_id=self.source["snapshot_id"],
                         source_revision=self.source["revision"], branch_id=self.branch_id, revision=1)
        self.registry = []
        for f in SAMPLE["facilities"]:
            cell = self.source["cells"][f["cell"]-1]
            (n, w), (s, e) = cell["nw"], cell["se"]
            data = dict(name=f["name"], lat=n+(s-n)*f["y"], lng=w+(e-w)*f["x"],
                        items="核对编号", requestId=str(uuid4()))
            r = self.client.post(RUNS+"/facilities", headers=self.headers, json=data)
            self.assertEqual(r.status_code, 200)
            self.registry.append(r.json)

    def add_notes(self):
        notes = [edit(8, "clue", "add"), edit(8, "must", "add"), edit(2, "must", "add", due="2027-01-02"),
                 edit(6, "must", "add"), edit(10, "defer", "add")]
        self.assertEqual(self.apply(self.preview(notes), notes).status_code, 200)
        self.link.update(revision=2)

    def post(self, choices=None, user=None, link=None):
        payload = {"source": link or self.link}
        if choices is not None:
            payload["choices"] = choices
        return self.client.post(ROOT + ("/catalog" if choices is None else ""),
                                headers=user or self.headers, json=payload)

    def catalog(self):
        r = self.post()
        self.assertEqual(r.status_code, 200, r.data[:180])
        return {item["key"]: item for item in r.json["catalog"]["items"]}

    def test_hangzhou_candidate_scope(self):
        self.setup_case()
        self.add_notes()
        items = self.catalog()
        self.assertEqual(items["cell:8:clue"]["options"], [1, 2])
        self.assertEqual(items["cell:2:must"]["score"], 0)
        self.assertEqual(items["cell:2:must"]["options"], [3])
        self.assertEqual(items["cell:2:must"]["due"], "2027-01-02")
        self.assertIsNone(items["cell:8:must"]["score"])
        self.assertFalse(items["cell:6:must"]["options"])
        self.assertEqual(items["cell:10:defer"]["kind"], "defer")
        automatic = [i for i in items.values() if i["kind"] == "auto"]
        self.assertEqual([i["cells"][0] for i in automatic], [p["cell_id"] for p in self.source["patrol_points"]])
        self.assertEqual(self.post(link=dict(self.link, revision=1)).status_code, 409)
        self.assertEqual(self.post(user=self.other).status_code, 404)
        self.assertEqual(self.post(link=dict(self.link, snapshot_id="stale")).status_code, 409)
        self.assertEqual(self.post(link=dict(self.link, branch_id=None, revision=None)).status_code, 200)
        self.assertEqual(self.view()["result"]["cells"], self.source["cells"])
        self.assertEqual(len(self.calls), 15)

    def test_exact_retained_region_and_adopted_child(self):
        self.setup_case()
        edited = self.accept(area(category="must"))
        region = edited["result"]["local"]["regions"][0]
        self.link.update(revision=2)
        item = self.catalog()["region:" + region["id"]]
        # West light inside, east light outside the clip, railing in excluded 09.
        self.assertEqual(item["options"], [1])
        self.assertEqual(item["cells"], [7, 8])
        opts = request()
        plan = self.send("refinements/plan", 2, **opts).json["plan"]
        study = self.send("refinements/start", 2, request_id="D", plan_id=plan["plan_id"], **opts).json["study"]
        for i in plan["scheduled"]:
            study = self.send("refinements/step", 2, request_id="D", child_id=i, study_id=study["id"]).json["study"]
        self.accept(dict(kind="refine", study_id=study["id"]), 2)
        self.link.update(revision=3)
        items = self.catalog()
        self.assertEqual(items["auto:08/2/2/2"]["options"], [2])
        self.assertEqual(items["auto:08/2/2/2"]["score"], 100)
        self.assertEqual(items["manual:8"]["options"], [1, 2])
        self.assertEqual(self.post([choice("auto:08/2/2/2", [1])]).status_code, 400)
        self.assertEqual(self.post([choice("region:" + region["id"], [4], [4])]).status_code, 400)
        self.assertEqual(len(self.calls), 19)

    def choices(self):
        return [choice("cell:8:clue", [1, 2]), choice("cell:8:must", [2], [2]),
                choice("cell:2:must", [3], [3]), choice("auto:04", action="exclude", reason="已现场查验")]

    def transfer(self):
        self.setup_case()
        self.add_notes()
        r = self.post(self.choices())
        self.assertEqual(r.status_code, 200, r.data[:240])
        return r.json["handoff"]

    def read(self, key, user=None):
        return self.client.get(ROOT + "/" + key, headers=user or self.headers)

    def test_repeated_transfer_merges_visits_without_promoting_clues(self):
        with patch.object(api, "_inspection_tile", wraps=api._inspection_tile) as tiles:
            data = self.transfer()
            count = tiles.call_count
            self.assertEqual(data["points"], SAMPLE["selected"])
            self.assertEqual(data["must"], SAMPLE["required"])
            self.assertEqual(sum(2 in item["ids"] for item in data["items"]), 2)
            unresolved = next(i for i in data["items"] if i["key"] == "cell:6:must")
            self.assertEqual(unresolved["action"], "pending")
            self.assertEqual(unresolved["ids"], [])
            self.assertEqual(self.post(self.choices()).json["handoff"], data)
            self.assertEqual(self.post().json["catalog"]["previous"]["id"], data["id"])
            self.assertEqual(self.read(data["id"], self.other).status_code, 404)
            r = self.read(data["id"])
            self.assertEqual(r.status_code, 200, r.data[:200])
            self.assertEqual(r.json["handoff"], data)
            self.assertEqual(r.json["snapshot"]["bounds"], self.source["bounds"])
            self.assertEqual(r.json["start"], 1)
            self.assertIsNone(r.json["snapshot"]["cells"][7]["missing"])
            self.assertEqual(r.json["snapshot"]["cells"][7]["center"], self.source["cells"][7]["center"])
            self.assertEqual(tiles.call_count, count)
            self.assertEqual(len(self.calls), 15)
            self.assertEqual(self.client.get(RUNS+"/scheduled", headers=self.headers).json, [])
            self.assertEqual(self.client.get(RUNS, headers=self.headers).json, [])
        # A pending-only list remains retrievable without inventing a point.
        pending = self.post([]).json["handoff"]
        self.assertEqual(pending["points"], [])
        self.assertEqual(self.read(data["id"]).json["handoff"], data)

    def test_reject_foreign_out_of_scope_and_invented_decisions(self):
        self.setup_case()
        self.add_notes()
        f = dict(self.registry[0], requestId=str(uuid4()))
        foreign = self.client.post(RUNS+"/facilities", headers=self.other, json=f).json["id"]
        ok = choice("cell:8:clue", [1])
        for batch in ([choice("cell:8:clue", [foreign])], [choice("cell:8:clue", [3])],
                      [choice("cell:8:clue", [True])], [choice("cell:8:clue", [1], [2])],
                      [choice("cell:8:clue", [1, 1])], [choice("cell:8:must", [1])],
                      [choice("cell:6:must", [1], [1])], [choice("cell:8:clue", action="exclude")],
                      [choice("auto:08", [1])], [dict(ok, score=100)], [ok, ok]):
            self.assertEqual(self.post(batch).status_code, 400, batch)
        self.assertEqual(self.post([ok], self.other).status_code, 404)
        self.assertEqual(self.client.post(ROOT, json={"source": self.link}).status_code, 401)
        self.assertIsNone(self.post().json["catalog"]["previous"])

    def test_stale_revision_preserves_accepted_handoff_and_cannot_change_it(self):
        data = self.transfer()
        edits = [edit(8, "must", "clear")]
        self.assertEqual(self.apply(self.preview(edits, 2), edits, 2, key="clear").status_code, 200)
        self.assertEqual(self.post(self.choices()).status_code, 409)
        self.link.update(revision=3)
        self.assertNotIn("cell:8:must", self.catalog())
        self.assertIsNone(self.post().json["catalog"]["previous"])
        self.assertEqual(self.read(data["id"]).json["handoff"], data)

    def test_frozen_v2_replay_release_and_ownership(self):
        data = self.transfer()
        original = self.read(data["id"]).json
        base = dict(version=2, name="岸线核查", snapshot=original["snapshot"], start=original["start"],
                    speed=4, budget=58, due=[], points=data["points"], facilities=self.registry[:3],
                    handoff=dict(id=data["id"], released={}))
        key = str(uuid4())

        def save(record, ticket=key):
            return self.client.post(RUNS, headers=self.headers, json=dict(id=ticket, name=record["name"], record=record))

        self.assertEqual(save(base).status_code, 200)
        self.assertEqual(save(base).status_code, 200)
        self.assertEqual(len(self.client.get(RUNS, headers=self.headers).json), 1)
        url = RUNS+"/"+key
        self.assertEqual(self.client.get(url, headers=self.other).status_code, 404)
        saved = self.client.get(url, headers=self.headers).json
        self.assertEqual(saved["handoff"], dict(data, released={}))
        self.assertEqual(saved["points"], [1, 2, 3])
        self.assertEqual(saved["due"], [])
        self.assertEqual(save(dict(base, handoff=dict(base["handoff"], items=[]))).status_code, 400)
        self.assertEqual(save(dict(base, handoff=dict(id="0"*64, released={}))).status_code, 404)
        removed = dict(base, points=[1, 3], facilities=self.registry[::2])
        self.assertEqual(save(removed).status_code, 400)
        removed["handoff"] = dict(id=data["id"], released={"2": "移交下一班"})
        self.assertEqual(save(removed, str(uuid4())).status_code, 200)
        self.assertEqual(self.client.get(url, headers=self.headers).json, saved)

    def test_missing_tile_pending_and_unavailable_original(self):
        with patch.object(api, "_inspection_tile", side_effect=OSError("offline")):
            self.setup_case()
        self.add_notes()
        item = self.catalog()["cell:8:must"]
        self.assertEqual(item["options"], [])
        self.assertEqual(item["blocked"], [1, 2])
        self.assertEqual(self.post([choice("cell:8:must", [1], [1])]).status_code, 400)
        pending = self.post([]).json["handoff"]
        self.assertEqual(pending["points"], [])
        self.assertIsNone(self.read(pending["id"]).json["start"])
        with patch.object(api.ReportFiles, "archived", side_effect=FileNotFoundError):
            recovered = self.read(pending["id"]).json
        self.assertIsNone(recovered["snapshot"])
        self.assertEqual(recovered["handoff"], pending)
        self.assertEqual(len(self.calls), 0)

    def test_inspection_classification_requires_matching_model_owner(self):
        from test_registration import BOUNDS, ZOOM
        body = dict(**BOUNDS, rows=3, cols=5, classify=True, zoom=ZOOM)
        def classify(headers):
            return self.client.post("/api/inspection_snapshot", headers=headers, json=body)
        with patch.object(api, "_inspection_tile") as tiles:
            self.assertEqual(classify(self.other).status_code, 400)
            self.assertEqual(classify({"X-Session-Token": "offline"}).status_code, 400)
            self.analyzer.account_id = None
            self.assertEqual(classify(self.headers).status_code, 400)
            self.assertEqual(classify({"Authorization": "Bearer invalid", "X-Session-Token": "offline"}).status_code, 401)
            tiles.assert_not_called()
        self.analyzer.account_id = 1
        with patch.object(self.analyzer, "classify_land_cover", return_value="道路") as classify_cell:
            self.assertEqual(classify(self.headers).status_code, 200)
        self.assertEqual(classify_cell.call_count, 15)

    def test_browser_preflight_without_identity_never_reads_private_data(self):
        headers = {"Origin":"http://localhost:5173", "Access-Control-Request-Method":"POST",
                   "Access-Control-Request-Headers":"authorization,content-type"}
        for path in (ROOT+"/catalog", ROOT, "/api/reviews/sample/preview"):
            preflight = self.client.options(path, headers=headers)
            self.assertIn(preflight.status_code, (200, 204), path)
            self.assertIn("Authorization", preflight.headers["Access-Control-Allow-Headers"])
            self.assertFalse(preflight.data)
            self.assertEqual(self.client.post(path, json={}).status_code, 401)

    def test_reselect_earlier_choices_becomes_current_without_duplicate_or_overwrite(self):
        from models import InspectionHandoff
        first = self.transfer()
        other = self.post([]).json["handoff"]
        self.assertEqual(self.post().json["catalog"]["previous"]["id"], other["id"])
        self.assertEqual(self.post(self.choices()).json["handoff"], first)
        self.assertEqual(self.post().json["catalog"]["previous"]["id"], first["id"])
        self.assertEqual(self.read(other["id"]).json["handoff"], other)
        with self.session() as db:
            self.assertEqual(db.query(InspectionHandoff).count(), 2)
