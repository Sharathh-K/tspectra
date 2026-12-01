import torch
import torch.nn as nn


def block(cin, cout, pool):
    return nn.Sequential(
        nn.Conv3d(cin, cout, kernel_size=3, padding=1),
        nn.BatchNorm3d(cout),
        nn.ReLU(),
        pool,
    )


class HybridCNNViT(nn.Module):
    # identical to the model in train_hybrid.py (same layers, so model_hybrid.pt loads)
    def __init__(self, n_classes=3, dim=64):
        super().__init__()
        self.cnn = nn.Sequential(
            block(1, 8, nn.MaxPool3d((1, 2, 2))),
            block(8, 16, nn.MaxPool3d((2, 2, 2))),
        )
        self.pool2d = nn.AvgPool2d(2)
        self.proj = nn.Linear(16 * 5, dim)
        self.cls = nn.Parameter(torch.zeros(1, 1, dim))
        self.pos = nn.Parameter(torch.zeros(1, 65, dim))
        layer = nn.TransformerEncoderLayer(
            d_model=dim, nhead=4, dim_feedforward=2 * dim,
            dropout=0.1, batch_first=True, norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=2, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(dim)
        self.head = nn.Linear(dim, n_classes)

    def forward(self, x):
        x = self.cnn(x)
        x = x.flatten(1, 2)
        x = self.pool2d(x)
        x = x.flatten(2).transpose(1, 2)
        x = self.proj(x)
        cls = self.cls.expand(x.shape[0], -1, -1)
        x = torch.cat([cls, x], dim=1) + self.pos
        x = self.encoder(x)
        return self.head(self.norm(x[:, 0]))
