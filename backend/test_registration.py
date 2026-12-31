"""杭州 3×5 非整瓦片选区。使用坐标编码瓦片和离线模型替身，不请求外部服务。"""
import io
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

with patch.dict(os.environ, DATABASE_URL="sqlite:///:memory:", DATABASE_URL_BACKUP=""):
    import api
from inspection import capture_region, pixel_box, world_pixel
from path import display_scores

BOUNDS = dict(north=30.278211153110348, south=30.26777788528339,
              west=120.12086391448976, east=120.14313697814943)
ZOOM = 16


def tile(z, x, y):
    # Every pixel records its position in the source tile, plus a tile identifier.
    rgb = np.empty((256, 256, 3), dtype=np.uint8)
    rgb[:, :, 0] = np.arange(256)
    rgb[:, :, 1] = np.arange(256)[:, None]
    rgb[:, :, 2] = (x + 7*y) % 256
    out = io.BytesIO()
    Image.fromarray(rgb).save(out, "PNG")
    return out.getvalue()


class HangzhouRegistration(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.analyzer = api.TerrainAnalyzer.__new__(api.TerrainAnalyzer)
        self.analyzer.max_workers = 2
        for mock in (patch.object(api, "UPLOAD_FOLDER", folder.name),
                     patch.object(api, "OUTPUT_FOLDER", folder.name),
                     patch.dict(api._analyzers, {"hz": self.analyzer}),
                     patch.object(api, "_inspection_tile", tile),
                     patch.object(api, "_fetch_elevations", lambda points: list(range(len(points))))):
            mock.start()
            self.addCleanup(mock.stop)
        self.client = api.app.test_client()

    def test_extent_and_pixel_centers(self):
        image, cells = capture_region(BOUNDS, ZOOM, 3, 5, tile)
        x0, y0 = world_pixel(BOUNDS['north'], BOUNDS['west'], ZOOM)
        x1, y1 = world_pixel(BOUNDS['south'], BOUNDS['east'], ZOOM)
        self.assertEqual(image.size, (5*round((x1-x0)/5), 3*round((y1-y0)/3)))
        self.assertEqual(len(cells), 15)
        for i, cell in enumerate(cells):
            r, c = divmod(i, 5)
            self.assertEqual((cell["id"], cell["row"], cell["col"]), (i+1, r, c))
            for key, delta in [("nw", 0), ("center", .5), ("se", 1)]:
                x, y = world_pixel(*cell[key], ZOOM)
                self.assertAlmostEqual(x, x0+(x1-x0)*(c+delta)/5, places=6)
                self.assertAlmostEqual(y, y0+(y1-y0)*(r+delta)/3, places=6)
        for u, v in [(0, 0), (image.width-1, image.height-1), (image.width//2, image.height//2)]:
            x = math.floor(x0+(x1-x0)*(u+.5)/image.width)
            y = math.floor(y0+(y1-y0)*(v+.5)/image.height)
            self.assertEqual(image.getpixel((u, v)), (x%256, y%256, (x//256+7*(y//256))%256, 255))

    def test_shape_and_upload_remainders(self):
        self.assertEqual(api.parse_divide("3*5"), (3, 5))
        self.assertEqual(api.request_grid(dict(rows=3, cols=5)), (3, 5))
        for invalid in [dict(rows=3, cols=5, divide="5*3"), dict(rows=1.5, cols=2), dict(divide="0*5")]:
            with self.assertRaises(ValueError):
                api.request_grid(invalid)
        mask = np.zeros((307, 503))
        for r in range(3):
            for c in range(5):
                l, t, x, y = pixel_box(503, 307, 3, 5, r, c)
                mask[t:y, l:x] += 1
        self.assertTrue(np.all(mask == 1))

    def analyze(self, fail, start="0,4"):
        def classify(block, prompt):
            if block["id"] in fail:
                raise ValueError("模拟判读失败")
            return [{"cover": {"value": "水域", "evidence": "右半格有水面"},
                     "boundary": {"value": "多处", "evidence": "两侧均有水陆边线"},
                     "features": {"value": "未见", "evidence": "水面无人工构筑物"}}]

        self.analyzer._call_api = classify
        with patch.object(api, "threading"):
            response = self.client.post("/api/analyze_map_region",
                json=dict(**BOUNDS, zoom=ZOOM, rows=3, cols=5, start_point=start),
                headers={"X-Session-Token": "hz"})
        self.assertEqual(response.status_code, 200, response.data)
        task = response.json["task_id"]
        self.addCleanup(api.TASKS.pop, task, None)
        api.process_threat_task(task)
        payload = self.client.get("/api/task_status/"+task, headers={"X-Session-Token": "hz"}).json
        self.assertEqual(payload["status"], "completed", payload["error"])
        return payload["result"]

    def test_missing_row_roundtrip(self):
        result = self.analyze(range(6, 11))
        self.assertEqual(result["matrix_shape"], [3, 5])
        self.assertEqual(result["bounds"], BOUNDS)
        self.assertEqual(len(result["cells"]), 15)
        self.assertEqual(result["threat_matrix"][1], [None]*5)
        self.assertEqual([c["id"] for c in result["cells"] if c["missing"]], list(range(6, 11)))
        self.assertEqual(result["cells"][14]["elevation_m"], 14)
        self.assertEqual(result["path_coords"][0], [0, 4])
        self.assertEqual(result["path_coords"][-1], [0, 4])
        for p in result["patrol_points"]:
            self.assertNotEqual(p["row"], 1)
            self.assertEqual(p["cell_id"], p["row"]*5+p["col"]+1)
        with Image.open(self.root / Path(result["heatmap_url"]).name) as image:
            self.assertEqual(list(image.size), result["image_size"])
            self.assertEqual(image.getpixel((image.width//2, image.height//2))[3], 0)

    def test_export_does_not_bridge_two_missing_neighbors(self):
        isolated = np.array([[0, np.nan], [np.nan, 100]])
        surface = display_scores(isolated, 128, 96)
        self.assertTrue(np.all(surface[:48, :64] == 0))
        self.assertTrue(np.allclose(surface[48:, 64:], 100))
        self.assertTrue(np.all(np.isnan(surface[:48, 64:])))
        self.assertTrue(np.all(np.isnan(surface[48:, :64])))
        # An ordinary shared edge remains continuous, including valid zero.
        self.assertAlmostEqual(display_scores(np.array([[0., 100.]]), 101, 1)[0, 50], 50.)

    def test_upload_with_missing_start_keeps_original_size(self):
        def classify(block, prompt):
            if block["id"] == 1:
                return []
            return [{"类型": "水域", "坡度": "4°", "高程": "10m", "威胁等级": "1级"}]

        self.analyzer._call_api = classify
        source = io.BytesIO()
        Image.new("RGB", (503, 307)).save(source, "PNG")
        source.seek(0)
        response = self.client.post("/api/get_heatmap", headers={"X-Session-Token": "hz"},
                                    data={"divide": "3*5", "map_picture": (source, "hz.png")})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.json["matrix_shape"], [3, 5])
        self.assertIsNone(response.json["path_coords"])
        self.assertEqual(response.json["pathmap_url"], "")
        with Image.open(self.root / Path(response.json["heatmap_url"]).name) as image:
            self.assertEqual(image.size, (503, 307))
            self.assertEqual(image.getpixel((50, 50))[3], 0)
            self.assertGreater(image.getpixel((450, 250))[3], 0)

    def test_missing_start_and_empty_analysis(self):
        for failed in [[5], list(range(1, 16))]:
            result = self.analyze(failed)
            self.assertIsNone(result["path_coords"])
            self.assertEqual(len(result["cells"]), 15)
            if len(failed) == 15:
                self.assertEqual(result["patrol_points"], [])
                self.assertEqual(result["threat_matrix"], [[None]*5]*3)
        self.assertEqual(api.planner.detect_keypoints(np.array([[np.nan, 45.]])), [(0, 1)])

    def test_northwest_southeast_and_independent_route(self):
        matrix = np.zeros((3, 5))
        matrix[0, 0], matrix[2, 4], matrix[1, 1] = 100, 50, np.nan
        size = (500, 300)
        for prefix, figure in [
            ("heat", api.planner.get_pure_heatmap(matrix, size)),
            ("line", api.planner.get_pure_pathmap(matrix, [(0, 4), (2, 0)], size)),
        ]:
            url = api.save_output_image(figure, prefix)
            with Image.open(self.root / Path(url).name) as image:
                self.assertEqual(image.size, size)
                if prefix == "heat":
                    self.assertGreater(image.getpixel((50, 50))[0], 245)
                    self.assertLess(image.getpixel((50, 50))[1], 15)
                    self.assertGreater(min(image.getpixel((450, 250))[:2]), 235)
                    self.assertEqual(image.getpixel((50, 250)), (0, 255, 0, 255))
                    self.assertEqual(image.getpixel((150, 150))[3], 0)
                else:
                    self.assertEqual(image.getpixel((50, 50))[3], 0)
                    self.assertGreater(image.getpixel((450, 50))[3], 0)
                    self.assertGreater(image.getpixel((50, 250))[3], 0)


if __name__ == "__main__":
    unittest.main()
