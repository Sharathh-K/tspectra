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


class SpectralTransformer(nn.Module):
    def __init__(self, wavelengths_nm, width=32, heads=4):
        super().__init__()
        wave = torch.as_tensor(wavelengths_nm, dtype=torch.float32)
        assert wave.ndim == 1 and torch.all(torch.diff(wave) > 0)
        positions = 2 * (wave - wave.min()) / (wave.max() - wave.min()) - 1
        self.register_buffer("positions", positions)
        self.embedding = nn.Linear(2, width)
        block = nn.TransformerEncoderLayer(
            d_model=width, nhead=heads, dim_feedforward=2 * width,
            dropout=0.1, activation="gelu", batch_first=True,
        )
        self.encoder = nn.TransformerEncoder(block, num_layers=1, enable_nested_tensor=False)
        self.classifier = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, 1))

    def tokens(self, spectrum):
        if spectrum.ndim != 2 or spectrum.shape[1] != len(self.positions):
            raise ValueError("Expected one reflectance value per retained wavelength.")
        pairs = torch.stack((spectrum, self.positions.expand_as(spectrum)), dim=-1)
        return self.embedding(pairs)

    def forward(self, spectrum):
        features = self.encoder(self.tokens(spectrum))
        return self.classifier(features.mean(dim=1)).squeeze(-1)


def restore_model(checkpoint):
    torch.set_num_threads(min(4, torch.get_num_threads()))
    model = HybridSNMock(checkpoint["n_bands"], checkpoint["patch"])
    model.load_state_dict(checkpoint["state_dict"])
    return model.eval()


def load_hybridsn_mock(path):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    return restore_model(checkpoint), checkpoint


def restore_spectral_transformer(checkpoint):
    torch.set_num_threads(min(4, torch.get_num_threads()))
    model = SpectralTransformer(checkpoint["wavelengths_nm"], checkpoint["width"], checkpoint["heads"])
    model.load_state_dict(checkpoint["state_dict"])
    return model.eval()


def load_spectral_transformer(path):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    return restore_spectral_transformer(checkpoint), checkpoint
