import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
import numpy as np
import rasterio
from rasterio.transform import Affine
from rasterio.warp import transform
from rasterio.windows import Window

from api.main import app, SCENE

ROOT = Path(__file__).resolve().parents[2]
MOCK = ROOT / "data/mock"
WEIGHTS = ROOT / "models/spectral_transformer_mock.pt"


class RiskAPI(unittest.IsolatedAsyncioTestCase):
    async def test_dashboard_contract(self):
        fixture = json.loads((ROOT / "dashboard/public/mock/risk.json").read_bytes())
        self.assertEqual(len(fixture["probabilities"]), fixture["width"] * fixture["height"])
        self.assertEqual(fixture["model"], {"name": "SpectralTransformer", "trained_on": "Synthetic mock farm spectra"})
        self.assertTrue(all(p is None or 0 <= p <= 1 for p in fixture["probabilities"]))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for path in ("/risk", "/risk?date=" + fixture["date"]):
                response = await client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), fixture)
            self.assertEqual((await client.get("/risk?date=2000-01-01")).status_code, 404)
            self.assertEqual((await client.get("/risk?date=invalid")).status_code, 422)
            self.assertEqual((await client.get("/risk?model=unknown")).status_code, 422)

    async def test_demo_timeline_preserves_grid_and_changes_acreage(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            catalog = (await client.get("/acquisitions")).json()
            self.assertEqual([item["date"] for item in catalog], ["2026-11-06", "2026-11-10", "2026-11-13"])
            self.assertTrue(all(item["demo"] for item in catalog))
            latest = (await client.get("/risk")).json()
            acres, detections = [], []
            for acquisition in catalog:
                response = await client.get("/risk", params={"date": acquisition["date"]})
                self.assertEqual(response.status_code, 200)
                scene = response.json()
                self.assertEqual(scene["field"], latest["field"])
                self.assertEqual(scene["corners"], latest["corners"])
                self.assertEqual(scene["model"], latest["model"])
                pixels = [(truth, p >= scene["threshold"]) for truth, p in
                          zip(scene["labels"], scene["probabilities"], strict=True) if p is not None]
                tp = sum(truth == 1 and flagged for truth, flagged in pixels)
                fp = sum(truth == 0 and flagged for truth, flagged in pixels)
                fn = sum(truth == 1 and not flagged for truth, flagged in pixels)
                detections.append((tp, fp, fn))
                acres.append(round((tp + fp) * scene["pixel_area_m2"] / 4046.8564224, 2))
            self.assertEqual(detections, [(5, 0, 0), (13, 0, 0), (21, 0, 0)])
            self.assertEqual(acres, [1.11, 2.89, 4.67])

    async def test_hybridsn_demos_use_same_acquisition_grids(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for date, flagged_count in (("2026-11-06", 51), ("2026-11-10", 73), ("2026-11-13", 87)):
                response = await client.get("/risk", params={"date": date, "model": "hybridsn"})
                scene = response.raise_for_status().json()
                baseline = (await client.get("/risk", params={"date": date})).raise_for_status().json()
                self.assertEqual(scene["date"], date)
                self.assertEqual(scene["model"]["name"], "HybridSN")
                for key in ("field", "labels", "corners", "pixel_area_m2"):
                    self.assertEqual(scene[key], baseline[key])
                flags = np.asarray(scene["probabilities"]) >= scene["threshold"]
                self.assertEqual(np.count_nonzero(flags), flagged_count)
                if date == "2026-11-13":
                    healthy = np.asarray(scene["labels"]) == 0
                    self.assertEqual(np.count_nonzero(flags & healthy), 66)
            latest = (await client.get("/risk?model=hybridsn")).raise_for_status().json()
            self.assertEqual(latest, scene)

    @unittest.skipUnless(WEIGHTS.exists() and (MOCK / "mock_cube.tif").exists(),
                         "Regenerate the GeoTIFF and SpectralTransformer checkpoint with notebooks 02–04 and 09.")
    async def test_live_spectral_risk_matches_dashboard_fixture(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/risk/inference")
            self.assertEqual(response.status_code, 200, response.text[:200])
            self.assertEqual((await client.get("/risk/inference?date=2000-01-01")).status_code, 404)
        scene = response.json()
        fixture = json.loads(SCENE.read_bytes())
        self.assertEqual(scene["model"], fixture["model"])
        self.assertEqual(scene["threshold"], fixture["threshold"])
        predicted = np.asarray(scene["probabilities"])
        exported = np.asarray(fixture["probabilities"])
        np.testing.assert_allclose(predicted, exported, atol=5e-5, rtol=0)
        np.testing.assert_array_equal(predicted >= scene["threshold"], exported >= fixture["threshold"])
        self.assertEqual(scene["corners"], fixture["corners"])
        self.assertEqual(scene["labels"], fixture["labels"])
        self.assertEqual(scene["pixel_area_m2"], 900)

    @unittest.skipUnless((ROOT / "models/hybridsn_mock.pt").exists()
                         and (MOCK / "mock_cube.tif").exists() and (MOCK / "mock_labels.tif").exists(),
                         "Regenerate the GeoTIFF and HybridSN checkpoint with notebooks 02–06.")
    async def test_live_hybridsn_matches_dashboard_fixture(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            scene = (await client.get("/risk/inference?model=hybridsn")).raise_for_status().json()
            fixture = (await client.get("/risk?model=hybridsn")).raise_for_status().json()
            self.assertEqual((await client.get("/risk/inference?model=unknown")).status_code, 422)
        self.assertEqual(scene["model"]["name"], "HybridSN")
        for key in ("date", "corners", "labels", "threshold"):
            self.assertEqual(scene[key], fixture[key])
        np.testing.assert_allclose(scene["probabilities"], fixture["probabilities"], atol=1e-5, rtol=0)

    @unittest.skipUnless(WEIGHTS.exists() and (MOCK / "mock_cube.tif").exists(),
                         "Regenerate the GeoTIFF and SpectralTransformer checkpoint with notebooks 02–04 and 09.")
    async def test_registered_raster_with_nodata_and_no_truth_labels(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            catalog = path / "manifest.json"
            catalog.write_text(json.dumps({"field": "Registration test", "rasters": {"2026-08-01": "field.tif"}}))
            affine = Affine(30, 2, 990000, 1, -20, 190000)
            with rasterio.open(MOCK / "mock_cube.tif") as src:
                profile = src.profile.copy()
                profile.update(width=6, height=5, crs="EPSG:2263", transform=affine)
                raw = src.read(window=Window(0, 0, 6, 5))
                raw[:, 0, 0] = np.nan
                tags = src.tags()
            with rasterio.open(path / "field.tif", "w", **profile) as dst:
                dst.update_tags(**tags)
                dst.write(raw)
            with patch.dict(os.environ, {"TERRASPECTRA_ACQUISITIONS": str(catalog)}):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    acquisitions = await client.get("/acquisitions?source=inference")
                    self.assertEqual(acquisitions.json(), [{"date": "2026-08-01", "demo": False}])
                    response = await client.get("/risk/inference")
                    self.assertEqual(response.status_code, 200, response.text[:200])
                    self.assertEqual((await client.get("/risk")).json()["date"], "2026-11-13")
        scene = response.json()
        self.assertEqual(scene["field"], "Registration test")
        self.assertEqual(scene["labels"], [None] * 30)
        self.assertIsNone(scene["probabilities"][0])
        self.assertTrue(all(p is not None for p in scene["probabilities"][1:]))
        self.assertAlmostEqual(scene["pixel_area_m2"], 602 * (1200 / 3937) ** 2, places=6)
        east, north = transform("EPSG:4326", "EPSG:2263", *np.asarray(scene["corners"]).T)
        rows, cols = np.indices((6, 7))
        np.testing.assert_allclose((east, north), affine @ (cols.ravel(), rows.ravel()), atol=0.001, rtol=0)


class RasterAlignment(unittest.TestCase):
    def test_vertices_centres_and_labels(self):
        scene = json.loads(SCENE.read_bytes())
        raster = ROOT / "data/mock/mock_labels.tif"
        if not raster.exists():
            self.skipTest("Run notebook 02 to regenerate the reference GeoTIFF.")
        with rasterio.open(raster) as src:
            h, w = src.shape
            self.assertEqual((scene["height"], scene["width"]), (h, w))
            np.testing.assert_array_equal(scene["labels"], src.read(1).ravel())
            corners = np.asarray(scene["corners"]).reshape(h+1, w+1, 2)
            rows, cols = np.indices((h+1, w+1))
            expected = src.transform @ (cols.ravel(), rows.ravel())
            actual = transform("EPSG:4326", src.crs, *corners.reshape(-1, 2).T)
            np.testing.assert_allclose(actual, expected, atol=0.001, rtol=0)
            centres = (corners[:-1,:-1] + corners[:-1,1:] + corners[1:,1:] + corners[1:,:-1]) / 4
            rows, cols = np.indices((h, w))
            expected = src.transform @ (cols.ravel()+0.5, rows.ravel()+0.5)
            actual = transform("EPSG:4326", src.crs, *centres.reshape(-1, 2).T)
            errors = np.hypot(np.subtract(actual[0],expected[0]),np.subtract(actual[1],expected[1]))
            self.assertLess(errors.max(), 0.001)
            print(f"All {h*w} centres align; maximum centre error {errors.max():.6f} m.")
