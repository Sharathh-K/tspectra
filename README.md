# TerraSpectra

TerraSpectra is a hyperspectral crop-stress demo. The default SpectralTransformer scores each pixel using its own spectrum. Switch to HybridSN in the Field Map to compare predictions from a model that uses neighbouring pixels. FastAPI returns WGS 84 pixel geometry and stress probabilities, and the dashboard ships with both models' predictions for three synthetic acquisitions of the same field.

## Status and roadmap

- [x] Read GeoTIFF and HDF5 cubes, mask invalid spectra, reduce bands with PCA and extract patches.
- [x] Train a binary mock HybridSN, a spectral transformer and a PCA + random forest baseline.
- [x] Compare spatial, spectral and fusion models on spatially grouped Indian Pines land-cover labels.
- [x] Verify tiled CPU inference against whole-raster inference on the mock field and a larger synthetic GeoTIFF.
- [x] Display georeferenced probabilities, inspect pixels and group adjacent flagged pixels on a Deck.gl map.
- [x] Serve SpectralTransformer predictions from GeoTIFFs on demand and through the precomputed demo API.
- [x] Compare the two crop-stress checkpoints on the same synthetic holdout and verify date-specific acreage.
- [ ] GPU serving, pretraining, weather-aware forecasting and independent field validation.

## Repository structure

```text
api/                         FastAPI routes, schemas and contract / raster tests
dashboard/
  src/                       React views, Deck.gl layers, data fetching and styles
  public/mock/                Standalone dashboard acquisitions
  test/                      Geometry and risk-analysis unit tests
  e2e/                       Desktop and mobile-width Playwright tests
data/
  raw/indian_pines/           Benchmark cube and label map
  mock/                      Generated scene and API risk fixture
  processed/                 Generated PCA and probability rasters
models/                      Local trained weights and ablation bundles
notebooks/                   Experiments 01 through 11
terraspectra/                 Model loading, preprocessing, spectral and tiled inference, and JSON export
reports/
  figures/                   Experiment and seam-check figures
  memory_audit.md             Training memory audit
  results.md                  Model comparisons, acreage and raster benchmark
requirements.txt             Direct dependencies
requirements-lock-windows.txt Original Windows environment snapshot
```

## Results

The SpectralTransformer reached F1 1.000 with zero false alarms on the 1,943-pixel synthetic holdout. HybridSN scored F1 0.306 on the same holdout. In whole-field inference, HybridSN flagged 66 healthy pixels around the 21-pixel stress spot. Its 9 × 9 input patches expose nearby healthy centres to stressed neighbours, creating a halo of false alarms. The SpectralTransformer scores each centre spectrum independently. The HybridSN benchmark still verifies that tiling matches whole-raster inference on all 71,823 valid pixels of the larger synthetic scene. [Results and benchmark](reports/results.md) · [Training memory audit](reports/memory_audit.md) · [Tile seam check](reports/figures/tiling_seams.png)

## Limitations

The three demo dates derive from one synthetic stress spot. Both crop-stress checkpoints were evaluated within the original synthetic scene, with parts of the same spot on each side of the training boundary. Indian Pines provides land-cover labels. Independent crop-stress labels, chemical measurements, and surveyed farm reference coordinates are unavailable. The project has yet to demonstrate a three-week warning lead time.

## Reproduce from a clean clone

Use Python 3.14 and Node.js 22.12 or later. Start in the repository root. The default dashboard and demo API can use the included fixtures immediately. To regenerate the mock artifacts, run 02 (raster), 03 (HDF5), 04 (PCA), 06 (HybridSN), 09 (spectral transformer) and 11 (HybridSN tiling and SpectralTransformer export) in that order. Notebook 11 exports the latest SpectralTransformer scene, and `python -m terraspectra.demo` regenerates the two earlier dates and the three HybridSN comparison fixtures. The commands write executed notebook copies to a temporary directory while each kernel runs beside its source notebook.

### PowerShell

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m ipykernel install --sys-prefix --name terraspectra
$copies = New-Item -Type Directory -Path (Join-Path $env:TEMP ("terra-" + [guid]::NewGuid()))
foreach ($id in '02_geotiff_mock_cube','03_hdf5_load_cube','04_preprocess_pca','06_hybridsn_mock_train','09_spectral_transformer','11_tiling_stitching') {
    jupyter nbconvert --to notebook --execute "notebooks/$id.ipynb" --ExecutePreprocessor.kernel_name=terraspectra --output-dir $copies.FullName
    if ($LASTEXITCODE) { throw "Notebook failed: $id" }
}
python -m terraspectra.demo
python -m terraspectra.evaluate
python -m terraspectra.benchmark
python -m unittest discover -s api/tests -v
python -m uvicorn api.main:app --port 8000
```

### Bash

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m ipykernel install --sys-prefix --name terraspectra
copies=$(mktemp -d)
for id in 02_geotiff_mock_cube 03_hdf5_load_cube 04_preprocess_pca 06_hybridsn_mock_train 09_spectral_transformer 11_tiling_stitching; do
  jupyter nbconvert --to notebook --execute "notebooks/$id.ipynb" --ExecutePreprocessor.kernel_name=terraspectra --output-dir "$copies" || break
done
python -m terraspectra.demo
python -m terraspectra.evaluate
python -m terraspectra.benchmark
python -m unittest discover -s api/tests -v
python -m uvicorn api.main:app --port 8000
```

For the other experiments, notebook 01 locates or downloads Indian Pines. Notebook 05 trains the pixel MLP, 07 audits memory, 08 fits the forest baseline and 09 trains the mock spectral transformer. Notebook 10 Parts 1–3 reproduce the preliminary Indian Pines bundle and comparison. For the long run, execute Part 1 and jump to Part 4. Its timing cell estimates CPU training time. The fixed-budget run writes a separate model bundle and updates the results report.

## Run the dashboard

With the API running, open a second terminal at the repository root. The same commands work in PowerShell and Bash.

```sh
cd dashboard
npm ci
npm run dev:inference
```

Open the Vite URL. In `dev:inference` mode, FastAPI runs the selected model on the selected acquisition. This mode requires the model checkpoints and acquisition GeoTIFFs. Use `npm run dev` for the bundled demo or `npm run dev:api` for precomputed scenes served by FastAPI. Vite proxies `/api` to port 8000. Set `TERRASPECTRA_API_ORIGIN` for a different local API origin. Use `npm run build` for the standalone production bundle, or `npm run build -- --mode inference` and serve FastAPI under the same origin at `/api` for live inference. For verification, run `npm test` and `npm run test:e2e` with Chrome installed. Satellite context is optional and uses a URL-restricted public `VITE_MAPBOX_TOKEN` in `dashboard/.env`.

The **Model** dropdown keeps the acquisition date and inspected pixel when you switch models. The heatmap, acreage, flagged zones, and inspector update together. The synthetic labels let you compare each model's true positives, false alarms, and misses. On November 13, SpectralTransformer flagged 21 pixels and HybridSN flagged 87, including 66 false alarms. Selecting a zone inspects its highest-probability pixel.

## Raster API

- `GET /acquisitions` lists the demo dates. `GET /acquisitions?source=inference` lists the dates available for inference.
- `GET /risk` returns a precomputed demo prediction. For example, `GET /risk?date=2026-11-06&model=hybridsn` selects the earlier date and HybridSN.
- `GET /risk/inference` runs the selected model on a registered GeoTIFF. Both risk endpoints accept `model=spectral-transformer` or `model=hybridsn`, and default to SpectralTransformer and the latest acquisition. Each model uses its checkpoint's preprocessing and threshold. The response uses row-major probabilities and labels, WGS 84 pixel corners, projected pixel area in square metres, and a spectral composite. Missing predictions and unavailable labels are represented by JSON nulls.

The inference API uses the generated demo rasters by default. To register a field, set `TERRASPECTRA_ACQUISITIONS` before starting FastAPI to a JSON manifest such as `{"field":"North field","rasters":{"2026-11-06":"rasters/north-2026-11-06.tif"}}`. Paths are relative to the manifest or absolute. Use reflectance scaled to 0–1, a projected CRS, and a comma-separated `wavelengths_nm` GeoTIFF tag with one value per band. The saved model requires its training wavelengths to match unambiguously. The registered catalog supplies no ground-truth labels. The checkpoint was trained on synthetic spectra, so registered farm predictions are experimental pending independent validation.
