import numpy as np
import torch
import torch.nn as nn
from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix

DATA_FILE = "data/processed_train.npz"
MODEL_FILE = "model_hybrid.pt"
EPOCHS = 30
BATCH = 16
LR = 5e-4
SEED = 42

torch.manual_seed(SEED)
np.random.seed(SEED)

d = np.load(DATA_FILE)
X, y, classes = d["X"], d["y"], [str(c) for c in d["classes"]]

# same split as train_model.py, so the 120 test patches are identical
Xtr, Xva, ytr, yva = train_test_split(X, y, test_size=0.2, stratify=y, random_state=SEED)
mean = Xtr.mean(axis=(0, 2, 3), keepdims=True)
std = Xtr.std(axis=(0, 2, 3), keepdims=True) + 1e-6
Xtr = torch.tensor((Xtr - mean) / std).unsqueeze(1)  # (N, 1, 10, 64, 64)
Xva = torch.tensor((Xva - mean) / std).unsqueeze(1)
ytr = torch.tensor(ytr, dtype=torch.long)
yva = torch.tensor(yva, dtype=torch.long)
print("train:", tuple(Xtr.shape), "val:", tuple(Xva.shape))


def block(cin, cout, pool):
    return nn.Sequential(
        nn.Conv3d(cin, cout, kernel_size=3, padding=1),
        nn.BatchNorm3d(cout),
        nn.ReLU(),
        pool,
    )


class HybridCNNViT(nn.Module):
    def __init__(self, n_classes=3, dim=64):
        super().__init__()
        # Part 1: 3D-CNN learns local spatial + spectral features
        self.cnn = nn.Sequential(
            block(1, 8, nn.MaxPool3d((1, 2, 2))),   # -> (8, 10, 32, 32)
            block(8, 16, nn.MaxPool3d((2, 2, 2))),  # -> (16, 5, 16, 16)
        )
        self.pool2d = nn.AvgPool2d(2)               # 16x16 grid -> 8x8 grid = 64 tokens
        self.proj = nn.Linear(16 * 5, dim)          # each token = 80 features -> dim
        # Part 2: Vision Transformer (self-attention) compares the 64 tokens
        self.cls = nn.Parameter(torch.zeros(1, 1, dim))
        self.pos = nn.Parameter(torch.zeros(1, 65, dim))
        nn.init.trunc_normal_(self.pos, std=0.02)
        layer = nn.TransformerEncoderLayer(
            d_model=dim, nhead=4, dim_feedforward=2 * dim,
            dropout=0.1, batch_first=True, norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=2, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(dim)
        self.head = nn.Linear(dim, n_classes)

    def forward(self, x):
        x = self.cnn(x)                     # (B, 16, 5, 16, 16)
        x = x.flatten(1, 2)                 # (B, 80, 16, 16)
        x = self.pool2d(x)                  # (B, 80, 8, 8)
        x = x.flatten(2).transpose(1, 2)    # (B, 64, 80)
        x = self.proj(x)                    # (B, 64, dim)
        cls = self.cls.expand(x.shape[0], -1, -1)
        x = torch.cat([cls, x], dim=1) + self.pos
        x = self.encoder(x)
        return self.head(self.norm(x[:, 0]))


model = HybridCNNViT(len(classes))
print("parameters:", sum(p.numel() for p in model.parameters()))
opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.05)
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS)
loss_fn = nn.CrossEntropyLoss(label_smoothing=0.1)


def predict(xs):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(xs), 64):
            out.append(model(xs[i:i + 64]).argmax(1))
    return torch.cat(out)


best, last = 0.0, 0.0
for ep in range(1, EPOCHS + 1):
    model.train()
    perm = torch.randperm(len(Xtr))
    total = 0.0
    for i in range(0, len(Xtr), BATCH):
        idx = perm[i:i + BATCH]
        xb, yb = Xtr[idx], ytr[idx]
        if torch.rand(1) < 0.5:
            xb = torch.flip(xb, dims=[3])  # random left-right flip
        if torch.rand(1) < 0.5:
            xb = torch.flip(xb, dims=[4])  # random up-down flip
        opt.zero_grad()
        loss = loss_fn(model(xb), yb)
        loss.backward()
        opt.step()
        total += loss.item() * len(idx)
    sched.step()
    last = (predict(Xva) == yva).float().mean().item()
    print(f"epoch {ep:2d}/{EPOCHS}  train loss {total / len(Xtr):.4f}  val acc {last:.3f}")
    if last > best:
        best = last
        torch.save({"state": model.state_dict(), "mean": mean, "std": std, "classes": classes}, MODEL_FILE)

print("best val acc:", round(best, 3), "| last epoch val acc:", round(last, 3), "| saved", MODEL_FILE)

ckpt = torch.load(MODEL_FILE, weights_only=False)
model.load_state_dict(ckpt["state"])
pred = predict(Xva).numpy()
print("classes:", classes)
print("confusion matrix (rows = true, cols = predicted):")
print(confusion_matrix(yva.numpy(), pred))
