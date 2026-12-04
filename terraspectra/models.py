import torch
from torch import nn


class HybridSNMock(nn.Module):
    def __init__(self, n_bands=10, patch=9, dropout=0.4):
        super().__init__()
        self.spectral_spatial = nn.Sequential(                 # 3D part
            nn.Conv3d(1, 8, kernel_size=3), nn.ReLU(),
            nn.Conv3d(8, 16, kernel_size=3), nn.ReLU(),
            nn.Conv3d(16, 32, kernel_size=3), nn.ReLU(),
        )
        with torch.no_grad():                                  # measure the shape instead of computing it by hand
            d, h, w = self.spectral_spatial(torch.zeros(1, 1, n_bands, patch, patch)).shape[2:]

        self.spatial = nn.Sequential(                          # 2D part
            nn.Conv2d(32 * d, 64, kernel_size=3), nn.ReLU(),
        )
        with torch.no_grad():
            flat = self.spatial(torch.zeros(1, 32 * d, h, w)).numel()

        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(flat, 128), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(128, 64), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(64, 1),                                  # ONE logit: "stressed"
        )

    def forward(self, x, verbose=False):
        show = (lambda name, t: print(f"{name:<28}{tuple(t.shape)}")) if verbose else (lambda name, t: None)
        show("input", x)
        x = self.spectral_spatial(x)                           # (N, 32, D', H', W')
        show("after 3 x Conv3d", x)
        n, c, d, h, w = x.shape
        x = x.reshape(n, c * d, h, w)                          # merge channels and bands
        show("reshaped for 2D", x)
        x = self.spatial(x)
        show("after Conv2d", x)
        x = self.classifier(x).squeeze(1)
        show("output (one logit each)", x)
        return x


def restore_model(checkpoint):
    torch.set_num_threads(min(4, torch.get_num_threads()))
    model = HybridSNMock(checkpoint["n_bands"], checkpoint["patch"])
    model.load_state_dict(checkpoint["state_dict"])
    return model.eval()


def load_hybridsn_mock(path):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    return restore_model(checkpoint), checkpoint
