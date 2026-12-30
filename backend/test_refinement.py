"""C+ targeted service checks using coordinate-encoded Hangzhou tiles."""
import unittest
from unittest.mock import patch

from test_manual_review import api, edit
from test_region_review import LocalFixture, area
from test_terrain_evidence import example, unclear


def request(**changes):
    return {**dict(parent_id=8, size=2, mode="original", budget=16, reason="核对东西两侧是否混有多段地物交界"), **changes}


class Refine(LocalFixture, unittest.TestCase):
    def plan(self, options, v=1):
        response = self.send("refinements/plan", v, **options)
        self.assertEqual(response.status_code, 200, response.data[:210])
        return response.json["plan"]

    def begin(self, options, plan, v=1, key="run"):
        response = self.send("refinements/start", v, **options, plan_id=plan["plan_id"], request_id=key)
        self.assertEqual(response.status_code, 200, response.data[:210])
        return response.json["study"]

    def step(self, study, i, v=1, key="run", action="step"):
        params = dict(study_id=study["id"], request_id=key)
        if action == "step":
            params["child_id"] = i
        response = self.send("refinements/" + action, v, **params)
        self.assertEqual(response.status_code, 200, response.data[:210])
        return response.json["study"]

    def run_detail(self, options, v=1):
        plan = self.plan(options, v)
        study = self.begin(options, plan, v)
        for i in plan["scheduled"]:
            study = self.step(study, i, v)
        return study

    def test_hangzhou_disclose_analyze_adopt_restore(self):
        self.create_branch()
        parent = self.source["cells"][7]
        options = request()
        first = self.plan(options)
        self.assertEqual(first["calls"], 4)
        self.assertEqual(first["parent_window"], parent["pixel_window"])
        self.assertEqual(len(self.calls), 15)
        self.assertEqual(self.send("refinements/start", **request(size=4), plan_id=first["plan_id"],
                                   request_id="changed").status_code, 409)
        study = self.begin(options, first)
        self.assertEqual(self.begin(options, first)["id"], study["id"])
        self.assertEqual(len(self.calls), 15)
        self.assertEqual(self.send("refinements/step", study_id=study["id"], request_id="run",
                                   child_id=2).status_code, 409)
        for i in first["scheduled"]:
            study = self.step(study, i)
        self.assertEqual(study["status"], "complete")
        self.assertEqual(self.calls[15:], [1, 2, 3, 4])
        self.assertEqual(self.plan(options)["calls"], 0)
        self.assertEqual(self.view()["result"], self.source)
        op = dict(kind="refine", study_id=study["id"])
        preview = self.propose(op)
        current = self.accept(op)["result"]
        self.assertEqual(preview["result"], current)
        self.assertEqual(current["cells"], self.source["cells"])
        self.assertIsNone(current["cells"][7]["score"])
        detail = current["local"]
        self.assertEqual(detail["stats"]["leaves"], 18)
        self.assertEqual(detail["stats"]["scored"], 16)
        layer = detail["layers"]["8"]
        self.assertEqual([c["score"] for c in layer["children"]], [50, 0, 50, 100])
        self.assertEqual(len({p["cell_id"] for p in current["patrol_points"]}), len(current["patrol_points"]))
        selected = next(p for p in current["patrol_points"] if p["cell_id"] == 8)
        self.assertEqual(selected["path"], "08/2/2/2")
        self.assertIn(selected["path"], [p["path"] for p in detail["route"]])
        self.assertEqual(self.send("refinements/step", study_id=study["id"], child_id=1,
                                   request_id="run").status_code, 409)
        restored = self.accept(dict(kind="restore", parent_id=8), 2)
        self.assertEqual(restored["result"], self.source)
        self.assertEqual(self.view(2)["result"], current)
        self.assertEqual(len(self.calls), 19)

    def test_cancel_and_retry_only_failed_children(self):
        self.create_branch()
        plan = self.plan(request())
        study = self.begin(request(), plan)
        study = self.step(study, 1)
        self.step(study, 1)
        paused = self.step(study, None, action="pause")
        self.assertEqual(paused["status"], "paused")
        self.assertEqual(self.send("refinements/step", study_id=study["id"], request_id="run",
                                   child_id=2).status_code, 409)
        op = dict(kind="refine", study_id=study["id"])
        self.assertEqual(self.send("preview", spatial=op).status_code, 409)
        self.assertEqual(self.calls[15:], [1])
        resume = self.plan(request())
        self.assertEqual(resume["scheduled"], [2, 3, 4])
        study = self.begin(request(), resume, key="again")

        def answer(i):
            if i == 3:
                raise TimeoutError()
            if i == 4:
                return [dict(example(i)[0], boundary=unclear("地物混杂"))]
            return example(i)
        self.answer = answer
        for i in resume["scheduled"]:
            study = self.step(study, i, key="again")
        self.assertEqual(study["status"], "partial")
        self.assertEqual(self.send("preview", spatial=op).status_code, 409)
        self.assertEqual(self.view()["result"], self.source)
        retry = self.plan(request())
        self.assertEqual(retry["scheduled"], [3])
        self.answer = example
        fixed = self.step(self.begin(request(), retry, key="fix"), 3, key="fix")
        self.assertEqual(fixed["status"], "complete")
        self.assertEqual(self.calls[15:], [1, 2, 3, 4, 3])
        current = self.accept(op)
        self.assertIsNone(current["result"]["local"]["layers"]["8"]["children"][3]["score"])
        self.assertEqual(current["result"]["local"]["stats"]["scored"], 15)

    def test_no_information_no_call_and_privacy(self):
        self.create_branch()
        for opts, why in ((request(parent_id=6), "阴影"), (request(parent_id=10), "分辨率"),
                          (request(budget=0), "预算")):
            plan = self.plan(opts)
            self.assertIn(why, plan["blocked"])
            self.assertEqual(plan["calls"], 0)
            self.assertEqual(self.send("refinements/start", **opts, plan_id=plan["plan_id"],
                                       request_id="denied").status_code, 400)
        for opts in (request(size=3), request(parent_id=False), request(reason=""), request(budget=17)):
            self.assertEqual(self.send("refinements/plan", **opts).status_code, 400)
        self.assertEqual(self.send("refinements/plan", user=self.other, **request()).status_code, 404)
        plan = self.plan(request(size=4, budget=3))
        self.assertEqual(plan["calls"], 3)
        study = self.begin(request(size=4, budget=3), plan)
        url = self.branch_url + "/refinements/" + study["id"] + "/image"
        self.assertEqual(self.client.get(url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 401)
        image = self.client.get(url, headers=self.headers)
        self.assertEqual(image.status_code, 200)
        self.assertIn("no-store", image.headers["Cache-Control"])
        self.assertEqual(len(self.calls), 15)

    def test_four_by_four_geometry_lock_and_mask(self):
        self.create_branch()
        regions = self.accept(area())
        self.assertEqual(regions["revision"], 2)
        edits = [edit(8, "features", "confirm", lock=True)]
        self.apply(self.preview(edits, 2), edits, 2)
        study = self.run_detail(request(size=4), 3)
        self.assertEqual(study["calls"], 16)
        current = self.accept(dict(kind="refine", study_id=study["id"]), 3)
        data = current["result"]
        layer = data["local"]["layers"]["8"]
        self.assertEqual(layer["base_revision"], 3)
        self.assertTrue(data["cells"][7]["facts"][2]["locked"])
        children = layer["children"]
        w, h = layer["image_size"]
        self.assertEqual(data["local"]["stats"]["leaves"], 30)
        self.assertEqual(children[0]["nw"], self.source["cells"][7]["nw"])
        self.assertEqual(children[-1]["se"], self.source["cells"][7]["se"])
        mask_area = 0
        for i, c in enumerate(children):
            self.assertFalse(any(f.get("locked") or f.get("review") for f in c["facts"]))
            if i % 4:
                self.assertEqual(c["pixel_window"][0], children[i-1]["pixel_window"][2])
                self.assertEqual(c["nw"][1], children[i-1]["se"][1])
            if i >= 4:
                self.assertEqual(c["pixel_window"][1], children[i-4]["pixel_window"][3])
                self.assertEqual(c["nw"][0], children[i-4]["se"][0])
            mask_area += sum(hit["fraction"] * c["area_m2"] for hit in c["annotations"])
        self.assertEqual(children[-1]["pixel_window"][2:], [w, h])
        self.assertAlmostEqual(mask_area, data["local"]["regions"][0]["matches"][1]["area_m2"], delta=.02)
        self.assertFalse(children[0]["annotations"])
        self.assertTrue(children[5]["annotations"])
        self.assertEqual(len(self.calls), 31)

    def test_higher_resolution_only_for_parent_and_reject_simple_enlargement(self):
        from PIL import Image
        from terrainav.detail import sampling
        self.create_branch()
        params = request(parent_id=10, mode="higher")
        with patch.object(api, "_inspection_tile", wraps=api._inspection_tile) as tiles:
            plan = self.plan(params)
            self.assertEqual(plan["zoom"], 17)
            self.assertFalse(tiles.called)
            study = self.begin(params, plan)
            self.assertEqual(tiles.call_count, plan["tiles"])
            self.assertTrue(all(call.args[0] == 17 for call in tiles.call_args_list))
        self.assertIsNone(study["imagery_date"])
        self.assertEqual(len(self.calls), 15)
        self.assertEqual(self.step(study, 1)["calls"], 1)
        parent = self.source["cells"][7]
        with Image.open(self.root / self.source["upload_url"].split("/")[-1]) as image:
            crop = image.crop(parent["pixel_window"])
        plan = self.plan(request(mode="higher"))
        enlarged = crop.resize(plan["image_size"], Image.Resampling.NEAREST)
        bounds = [dict(missing=None, nw=parent["nw"], se=parent["se"])]
        with patch.object(sampling, "capture_region", return_value=(enlarged, bounds)):
            blocked = self.send("refinements/start", **request(mode="higher"), plan_id=plan["plan_id"],
                                request_id="same")
        self.assertEqual(blocked.status_code, 400)
        self.assertIn("简单放大", blocked.json["error"])
        self.assertEqual(self.calls[15:], [1])

    def test_two_parent_layers_and_undo_keep_independent_observations(self):
        self.create_branch()
        first = self.run_detail(request())
        original = self.accept(dict(kind="refine", study_id=first["id"]))["result"]
        second = self.run_detail(request(parent_id=7), 2)
        data = self.accept(dict(kind="refine", study_id=second["id"]), 2)["result"]
        self.assertEqual(len(self.calls), 23)
        stats = data["local"]["stats"]
        self.assertEqual(stats["leaves"], 21)
        self.assertAlmostEqual(stats["area_m2"], original["local"]["stats"]["area_m2"], delta=.02)
        self.assertEqual(data["local"]["layers"]["8"], original["local"]["layers"]["8"])
        self.assertEqual(data["cells"], self.source["cells"])
        undo = self.send("preview", 3, undo_revision=2).json["preview"]
        self.assertEqual(list(undo["result"]["local"]["layers"]), ["7"])
        self.assertEqual(undo["result"]["local"]["stats"]["leaves"], 18)
        self.assertEqual(len(self.calls), 23)

    def test_relief_checks_spacing_and_never_sends_images(self):
        self.create_branch(profile="relief", tile_source="demcontour")
        plan = self.plan(request())
        self.assertEqual(plan["calls"], 0)
        self.assertIn("90 m", plan["blocked"])
        self.create_branch(profile="relief", tile_source="demcontour", rows=1, cols=1)
        study = self.run_detail(request(parent_id=1, budget=0))
        self.assertEqual(study["status"], "complete")
        self.assertEqual([c["score"] for c in study["children"]], [0]*4)
        self.assertEqual(self.calls, [])

    def test_annotation_changes_reuse_adopted_plan(self):
        self.create_branch()
        key = self.accept(area())["result"]["local"]["regions"][0]["id"]
        study = self.run_detail(request(), 2)
        self.assertTrue(any(c["annotations"] for c in study["children"]))
        original = self.accept(dict(kind="refine", study_id=study["id"]), 2)["result"]
        self.assertEqual(study["children"], original["local"]["layers"]["8"]["children"])
        with patch("terrainav.detail.planning._plan", side_effect=AssertionError("unexpected replan")):
            edits = [edit(8, "note", "add")]
            preview = self.preview(edits, 3)
            self.assertFalse(preview["route_changed"])
            self.assertEqual(self.apply(preview, edits, 3).status_code, 200)
            result = self.accept(dict(kind="remove_region", region_id=key), 4)["result"]
        self.assertEqual(result["local"]["route"], original["local"]["route"])
        self.assertEqual(result["local"]["stats"], original["local"]["stats"])
        self.assertFalse(any(c["annotations"] for c in result["local"]["layers"]["8"]["children"]))
        self.assertEqual(self.view(3)["result"], original)
        self.assertEqual(len(self.calls), 19)

    def test_model_budget_and_actual_centers(self):
        from terrainav.review.projection import changes
        self.create_branch()
        opts = request(budget=2)
        study = self.run_detail(opts)
        self.assertEqual(study["status"], "paused")
        self.assertEqual(self.calls[15:], [1, 2])
        plan = self.plan(opts)
        self.assertEqual(plan["scheduled"], [3, 4])
        self.assertEqual(plan["calls"], 2)
        study = self.begin(opts, plan, key="resume")
        for i in plan["scheduled"]:
            study = self.step(study, i, key="resume")
        self.assertEqual(self.calls[15:], [1, 2, 3, 4])
        preview = self.propose(dict(kind="refine", study_id=study["id"]))
        self.assertTrue(preview["route_changed"])
        data = preview["result"]
        label_only = dict(data, path_description="另一种编号显示")
        self.assertFalse(changes(data, label_only)["route_changed"])
        parent_path = {k: v for k, v in data.items() if k != "local"}
        self.assertTrue(changes(data, parent_path)["route_changed"])
