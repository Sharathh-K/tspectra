# TerraSpectra

TerraSpectra is a hyperspectral crop-stress demo. A CPU-trained HybridSN classifies a synthetic farm pixel from its spectrum and its neighbors. Notebook 11 stitches the predictions into a georeferenced probability raster. FastAPI and the React dashboard serve the same exported scene.

## Status and roadmap

- [x] Read GeoTIFF and HDF5 cubes, mask invalid spectra, reduce bands with PCA and extract patches.
- [x] Train a binary mock HybridSN, a spectral transformer and a PCA + random forest baseline.
- [x] Compare spatial, spectral and fusion models on spatially grouped Indian Pines land-cover labels.
- [x] Verify tiled CPU inference against the whole mock field, including tile seams, field edges and missing pixels.
- [x] Display georeferenced probabilities, inspect pixels and group adjacent flagged pixels on a Deck.gl map.
- [ ] Partial API integration. FastAPI serves a precomputed risk JSON. On-demand raster inference and GPU serving remain open.
- [ ] Pretraining, weather-aware forecasting and validation against field scouting records.

## Repository structure

```text
api/                         FastAPI route, schema and contract / raster tests
dashboard/
  src/                       React views, Deck.gl layers, data fetching and styles
  public/mock/risk.json       Standalone dashboard fixture
  test/                      Geometry and risk-analysis unit tests
  e2e/                       Desktop and mobile-width Playwright tests
data/
  raw/indian_pines/           Benchmark cube and label map
  mock/                      Generated scene and API risk fixture
  processed/                 Generated PCA and probability rasters
models/                      Local trained weights and ablation bundles
notebooks/                   Experiments 01 through 11
terraspectra/                 Model loading, preprocessing, tiled inference and JSON export
reports/
  figures/                   Experiment and seam-check figures
  memory_audit.md             Training memory audit
  results.md                  Indian Pines comparison
requirements.txt             Direct dependencies
requirements-lock-windows.txt Original Windows environment snapshot
```

## Results

On the 67 by 67 mock field, all 4,489 tiled classifications agreed with whole-field inference. The highest preliminary Indian Pines macro-F1 was 0.704 for Fusion. Notebook 10 includes a separate fixed-budget three-seed experiment. [Indian Pines results](reports/results.md) · [Training memory audit](reports/memory_audit.md) · [Tile seam check](reports/figures/tiling_seams.png)

## Limitations

The farm contains one synthetic stress spot. All model evaluations are within-scene, and adjacent Indian Pines blocks can belong to one field. Indian Pines provides land-cover labels. The project has used no real disease data, and a three-week warning lead time has yet to be demonstrated. The risk JSON is precomputed by notebook 11. It contains four-decimal probabilities, the model threshold, synthetic truth labels and geographic pixel corners.

## Reproduce from a clean clone

Use Python 3.14 and a Node.js version supported by Vite 7. Start in the repository root. The default dashboard and API can use the included fixtures immediately. To regenerate the ignored mock artifacts, run 02 (raster), 03 (HDF5), 04 (PCA), 06 (HybridSN) and 11 (tiled inference and export) in that order. The commands write executed notebook copies to a temporary directory while each kernel runs beside its source notebook.

### PowerShell

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m ipykernel install --sys-prefix --name terraspectra
$copies = New-Item -Type Directory -Path (Join-Path $env:TEMP ("terra-" + [guid]::NewGuid()))
foreach ($id in '02_geotiff_mock_cube','03_hdf5_load_cube','04_preprocess_pca','06_hybridsn_mock_train','11_tiling_stitching') {
    jupyter nbconvert --to notebook --execute "notebooks/$id.ipynb" --ExecutePreprocessor.kernel_name=terraspectra --output-dir $copies.FullName
    if ($LASTEXITCODE) { throw "Notebook failed: $id" }
}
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
for id in 02_geotiff_mock_cube 03_hdf5_load_cube 04_preprocess_pca 06_hybridsn_mock_train 11_tiling_stitching; do
  jupyter nbconvert --to notebook --execute "notebooks/$id.ipynb" --ExecutePreprocessor.kernel_name=terraspectra --output-dir "$copies" || break
done
python -m unittest discover -s api/tests -v
python -m uvicorn api.main:app --port 8000
```

For the other experiments, notebook 01 locates or downloads Indian Pines. Notebook 05 trains the pixel MLP, 07 audits memory, 08 fits the forest baseline and 09 trains the mock spectral transformer. Notebook 10 Parts 1–3 reproduce the preliminary Indian Pines bundle and comparison. For the long run, execute Part 1 and jump to Part 4. Its timing cell estimates CPU training time. The fixed-budget run writes a separate model bundle and updates the results report.

## Run the dashboard

With the API running, open a second terminal at the repository root. The same commands work in PowerShell and Bash.

```sh
cd dashboard
npm ci
npm run dev:api
```

Open the Vite URL. The proxy forwards requests to FastAPI at port 8000. Use `npm run dev` for the bundled fixture. The API accepts `GET /risk` and `GET /risk?date=2026-11-13`. Satellite context is optional and uses a URL-restricted public `VITE_MAPBOX_TOKEN` in `dashboard/.env`. For dashboard verification, run `npm test`, `npm run build`, and, with Chrome installed, `npm run test:e2e`.

The map colors each pixel by stress probability. The inspector shows its classification and synthetic truth. Field summary shows the ten-bin histogram and flagged zones. Selecting a zone inspects its highest-probability pixel.
