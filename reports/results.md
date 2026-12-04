# Indian Pines land-cover ablation

## Budget A: 4 epochs, 1 seed, preliminary

| Model | Overall accuracy | Macro-F1 |
|---|---:|---:|
| PCA + RF | 69.45% | 0.653 |
| Patch CNN | 65.65% | 0.586 |
| Spectral transformer | 43.67% | 0.381 |
| Fusion | 74.18% | 0.704 |

The spectral transformer is undertrained in Budget A. PCA + RF and the transformer see one pixel. Patch CNN and Fusion both see a 9x9 patch, making their comparison the cleanest test of adding the transformer branch. All held-out blocks come from one scene, and adjacent blocks can share a field. Training patches reflect at 10x10 block edges and therefore differ slightly from full-scene inference.
