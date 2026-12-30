"""Only in-memory responses are used here."""
import io
import json
import ssl
import unittest
from unittest.mock import patch

from PIL import Image

from terrainav.adapters import maps


def response(document, **headers):
    stream = io.BytesIO(json.dumps(document).encode())
    stream.headers = headers
    return stream


class MapAdapters(unittest.TestCase):
    @patch.object(maps, "urlopen")
    def test_failed_certificate_and_blank_tile_never_become_observations(self, send):
        send.side_effect = ssl.SSLCertVerificationError("untrusted")
        self.assertIsNone(maps.fetch_elevations([(30, 120)]))
        self.assertEqual(send.call_count, 1)
        tls = send.call_args.kwargs["context"]
        self.assertTrue(tls.check_hostname)
        self.assertEqual(tls.verify_mode, ssl.CERT_REQUIRED)
        send.side_effect = None
        send.return_value = response({}, **{"blank-tile": "true"})
        with self.assertRaises(OSError):
            maps.inspection_tile(16, 54636, 26982)

    @patch.object(maps, "urlopen")
    def test_elevations_keep_batch_positions_and_reject_incomplete_arrays(self, send):
        send.side_effect = [response({"elevation": [0] * 100}), response({"elevation": [32]})]
        self.assertEqual(maps.fetch_elevations([(30, 120)] * 101), [0] * 100 + [32])
        send.side_effect = [response({"elevation": [1]})]
        self.assertIsNone(maps.fetch_elevations([(30, 120)] * 2))

    @patch.object(maps, "urlopen")
    def test_geocode_provider_fallback_handles_longitude_first(self, send):
        send.side_effect = [response({}), response({"features": [{
            "geometry": {"coordinates": [120.15, 30.26]}, "properties": {"name": "杭州"}}]})]
        item, = maps.geocode("杭州")
        self.assertEqual((item["lat"], item["lon"]), (30.26, 120.15))
        self.assertEqual(send.call_count, 2)


class ContourRegistration(unittest.TestCase):
    def test_hangzhou_overlay_and_tile_dimensions(self):
        from inspection import grid_centers, projected_bounds
        from terrainav.rendering.contours import contour_image, contour_overlay, contour_tile

        bounds = dict(north=30.278211153110348, south=30.26777788528339,
                      west=120.12086391448976, east=120.14313697814943)
        samples = []

        def fetch(points):
            samples.append(points)
            return list(range(len(points)))

        left, top, right, bottom = projected_bounds(bounds, 16)
        with Image.open(io.BytesIO(contour_overlay(bounds, 16, fetch))) as overlay:
            self.assertEqual(overlay.size, (round(right - left), round(bottom - top)))
            self.assertEqual(overlay.mode, "RGBA")
        self.assertEqual(samples[0], grid_centers(bounds, 20, 20))
        x, y = int(left // 256), int(top // 256)
        with Image.open(io.BytesIO(contour_tile(x, y, 16, fetch))) as tile:
            self.assertEqual(tile.size, (256, 256))
        self.assertEqual(contour_image(x, y, 16, 2, 1, lambda p: [0] * len(p)).size, (512, 256))
        with self.assertRaises(OSError):
            contour_tile(x, y, 16, lambda p: None)

    def test_bad_tiles_do_not_poison_later_requests(self):
        from test_registration import api

        client = api.app.test_client()
        api._tile.cache_clear()
        self.addCleanup(api._tile.cache_clear)
        with patch.object(api, "_inspection_tile", side_effect=[OSError("offline"), b"image"]) as fetch:
            url = "/api/tile/esri/16/54636/26982.png"
            self.assertEqual(client.get(url).status_code, 502)
            self.assertEqual(client.get(url).data, b"image")
            self.assertEqual(client.get(url).data, b"image")
            self.assertEqual(fetch.call_count, 2)
