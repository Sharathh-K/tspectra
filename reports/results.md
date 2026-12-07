# Indian Pines land-cover ablation

## Budget A: 4 epochs, 1 seed, preliminary

| Model | Overall accuracy | Macro-F1 |
|---|---:|---:|
| PCA + RF | 69.45% | 0.653 |
| Patch CNN | 65.65% | 0.586 |
| Spectral transformer | 43.67% | 0.381 |
| Fusion | 74.18% | 0.704 |

The spectral transformer is undertrained in Budget A. PCA + RF and the transformer see one pixel. Patch CNN and Fusion both see a 9x9 patch, making their comparison the cleanest test of adding the transformer branch. All held-out blocks come from one scene, and adjacent blocks can share a field. Training patches reflect at 10x10 block edges and therefore differ slightly from full-scene inference.

## Week 3 crop-stress evaluation

Both saved models were scored on the same 1,943 valid centres in rows 38–66 of the original synthetic field. The remaining rows supplied the training data and preprocessing statistics. HybridSN patches reflect at the holdout boundary so they contain no training-region source pixels. Both checkpoints use a fixed zero-logit decision threshold. The confusion matrices use true classes as rows and predicted classes as columns, ordered healthy then stressed.

- **HybridSN** had precision 0.181, recall 1.000, and F1 0.306. Its confusion matrix was `[[1871, 59], [0, 13]]`.
- **Spectral transformer** had precision 1.000, recall 1.000, and F1 1.000. Its confusion matrix was `[[1930, 0], [0, 13]]`.

Both models found all 13 stressed centres. The two regions include parts of the same synthetic stress event, and the checkpoints used different training budgets. Evaluation on an independent field remains open. Run `python -m terraspectra.evaluate` after generating the checkpoints and original mock GeoTIFFs.

### Dashboard acreage and geometry

The UTM grid has 30 × 30 m pixels, so the affine determinant gives 900 m² per pixel. At-risk acreage is the number of valid pixels at or above the threshold multiplied by 900 m² and divided by 4,046.8564224 m² per acre. The 67 × 67 raster footprint is **998.33 acres**. Sum zone areas before rounding to reconcile them with the field total. Pixels without predictions contribute neither to flagged zones nor to the area with predictions.

The dashboard and API default to the SpectralTransformer at its saved probability threshold of 0.5. Its exported synthetic acquisitions scored as follows.

- **2026-11-06** had 5 true positives, 0 false positives, and 0 false negatives across **1.11 flagged acres**.
- **2026-11-10** had 13 true positives, 0 false positives, and 0 false negatives across **2.89 flagged acres**.
- **2026-11-13** had 21 true positives, 0 false positives, and 0 false negatives across **4.67 flagged acres**.

The HybridSN comparison flagged 87 pixels on November 13, including 66 healthy pixels. Its 9 × 9 patches let neighbouring stressed spectra influence the predicted class of a healthy centre. Use the Field Map's model dropdown to compare predictions on the same date.

All 4,489 dashboard cell centres matched the reference GeoTIFF within 0.000062 m after round-tripping the WGS 84 coordinates to UTM. The API also passed a coordinate and area test using a rotated, non-square grid in US survey feet. Surveyed coordinates for a real farm were unavailable. The stress data has no verified treatment or concentration measurements, so the dashboard reports generic stress zones.

### Larger HybridSN tiled GeoTIFF benchmark

`python -m terraspectra.benchmark` repeated the 200-band mock GeoTIFF into a 268 × 268, 63.28 MiB raster with one invalid centre on a tile junction. The benchmark used a 32 × 47 tile core, four-pixel halo, batch size 64, and PyTorch 2.15.0 on Windows 11 with four CPU threads.

- Tiled inference took **5.18 s** at about **13,874 pixels/s**. Observed process RSS peaked at **336.66 MiB** from a **240.07 MiB** entry value. RSS was sampled approximately every 5 ms during the tiled pass, including its raster reads and preprocessing. Timing excludes raster generation, checkpoint loading, JSON export, and the subsequent whole-raster reference.
- Whole-raster inference agreed on all **71,823** valid classifications, including all **25,311** valid pixels within four pixels of an interior tile boundary. The maximum absolute probability difference was **1.14 × 10⁻¹³** at the seams and overall. Both passes excluded the deliberately invalid centre.
