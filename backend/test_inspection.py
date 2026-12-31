import base64
import io
import unittest

from PIL import Image
from inspection import location, snapshot


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        north, west = location(64, 192, 3)
        south, east = location(448, 576, 3)
        self.bounds = dict(north=north, south=south, east=east, west=west)

    @staticmethod
    def tile(zoom, x, y):
        if y == 1:
            raise OSError("test tile unavailable")
        image = Image.new("RGB", (256, 256))
        image.putdata([(col, row, y) for row in range(256) for col in range(256)])
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return buf.getvalue()

    def test_crop_and_missing_rows_at_exact_tile_edge(self):
        data = snapshot(self.bounds, 3, 6, 3, self.tile,
                        lambda points: [None] + [10] * (len(points) - 1))
        cells = data["cells"]
        self.assertEqual(len(cells), 18)
        self.assertEqual([c["id"] for c in cells if c["missing"]], list(range(4, 16)))
        self.assertIsNone(cells[0]["elevation_m"])
        self.assertEqual(cells[15]["elevation_m"], 10)
        self.assertAlmostEqual(cells[0]["center"][0], location(128, 224, 3)[0])
        self.assertAlmostEqual(cells[0]["center"][1], location(128, 224, 3)[1])
        with Image.open(io.BytesIO(base64.b64decode(data["image"].split(",")[1]))) as image:
            self.assertEqual(image.size, (384, 384))
            self.assertEqual(image.getpixel((0, 0)), (64, 192, 0, 255))
            self.assertEqual(image.getpixel((383, 383)), (191, 63, 2, 255))

    def test_hangzhou_optional_classifier_outage_keeps_all_15_cells_usable(self):
        bounds = dict(north=30.278211153110348, south=30.26777788528339,
                      west=120.12086391448976, east=120.14313697814943)
        tile = io.BytesIO()
        Image.new("RGB", (256, 256), "white").save(tile, "PNG")

        def timeout(_):
            raise TimeoutError("offline")

        def capture(classifier):
            return snapshot(bounds, 16, 3, 5, lambda *_: tile.getvalue(),
                            lambda points: [20.] * len(points), classifier)["cells"]

        original, failed = capture(None), capture(timeout)
        self.assertEqual([c["id"] for c in failed if not c["missing"]], list(range(1, 16)))
        self.assertEqual([c["center"] for c in failed], [c["center"] for c in original])
        self.assertTrue(all(c["classification_status"] == "not_requested" for c in original))
        self.assertTrue(all(c["classification_status"] == "failed" and c["cover"] is None for c in failed))
        self.assertTrue(all(c["classification_status"] == "success" and c["cover"] == "植被"
                            for c in capture(lambda _: "植被")))

    def test_failed_classification_keeps_all_positions(self):
        def classify(_):
            raise ValueError("test classification failed")

        data = snapshot(self.bounds, 3, 6, 3, self.tile, lambda _: None, classify)
        cells = data["cells"]
        self.assertEqual([c["id"] for c in cells], list(range(1, 19)))
        self.assertIsNone(cells[0]["missing"])
        self.assertEqual(cells[0]["classification_status"], "failed")
        self.assertEqual(cells[3]["classification_status"], "not_requested")
        self.assertEqual(cells[3]["missing"], "影像缺失")
        self.assertTrue(all(c["cover"] is None and c["elevation_m"] is None for c in cells))


if __name__ == "__main__":
    unittest.main()
