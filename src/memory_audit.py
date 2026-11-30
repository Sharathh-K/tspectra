"""Extraction audit: how much memory and time do the 3D tensor batches need?

Run from the src folder:   python memory_audit.py
Needs:                     pip install psutil
"""
import time

import numpy as np
import psutil
import torch
import torch.nn as nn

from hybrid_model import HybridCNNViT, block

N_PATCHES, BANDS, PCA_BANDS, SIZE = 600, 125, 10, 64


class Spectral3DCNN(nn.Module):  # same layers as train_model.py
    def __init__(self, n_classes=3):
        super().__init__()
        self.features = nn.Sequential(
            block(1, 8, nn.MaxPool3d((1, 2, 2))),
            block(8, 16, nn.MaxPool3d((2, 2, 2))),
            block(16, 32, nn.AdaptiveAvgPool3d(1)),
        )
        self.drop = nn.Dropout(0.3)
        self.fc = nn.Linear(32, n_classes)

    def forward(self, x):
        return self.fc(self.drop(self.features(x).flatten(1)))


def mb(*shape):
    return float(np.prod(shape)) * 4 / 1e6  # float32 = 4 bytes


def rss_mb():
    return psutil.Process().memory_info().rss / 1e6


print("1) Whole training set in memory (float32)")
print(f"   raw {BANDS} bands : {mb(N_PATCHES, BANDS, SIZE, SIZE):8.1f} MB")
print(f"   after PCA ({PCA_BANDS}) : {mb(N_PATCHES, PCA_BANDS, SIZE, SIZE):8.1f} MB  "
      f"({BANDS / PCA_BANDS:.1f}x smaller)")

print("\n2) One input batch (batch, 1, bands, 64, 64)")
for b in (16, 32, 64, 128):
    print(f"   batch {b:3d}: PCA {mb(b, 1, PCA_BANDS, SIZE, SIZE):6.1f} MB | raw {mb(b, 1, BANDS, SIZE, SIZE):7.1f} MB")

print("\n3) One training step (forward + backward + update), CPU")
print(f"   process memory before any model: {rss_mb():.0f} MB")
loss_fn = nn.CrossEntropyLoss()
for name, cls in (("3D-CNN", Spectral3DCNN), ("Hybrid 3D-CNN + ViT", HybridCNNViT)):
    model = cls(3)
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    params = sum(p.numel() for p in model.parameters())
    for b in (16, 64):
        x = torch.randn(b, 1, PCA_BANDS, SIZE, SIZE)
        y = torch.randint(0, 3, (b,))
        peak, t0 = rss_mb(), time.time()
        for _ in range(3):
            opt.zero_grad()
            loss_fn(model(x), y).backward()
            opt.step()
            peak = max(peak, rss_mb())
        step_s = (time.time() - t0) / 3
        print(f"   {name:20s} batch {b:3d}: {params:>7,d} params | ~{peak:6.0f} MB process memory | {step_s:5.2f} s per step")

print("\nNote: memory is the whole Python process measured after each step, so it is an approximation.")
