"""Per-class precision, recall and F1 of the hybrid model on the 120 held-out patches.

Run from the src folder:   python evaluate.py
Needs:                     data/processed_train.npz (from prepare_data.py) and model_hybrid.pt (from train_hybrid.py)
"""
import numpy as np
import torch
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

from hybrid_model import HybridCNNViT

d = np.load("data/processed_train.npz")
X, y = d["X"], d["y"]

# same split as train_model.py and train_hybrid.py, so these are the same 120 test patches
_, Xva, _, yva = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

ckpt = torch.load("model_hybrid.pt", weights_only=False)
classes = ckpt["classes"]
model = HybridCNNViT(len(classes))
model.load_state_dict(ckpt["state"])
model.eval()

x = torch.tensor((Xva - ckpt["mean"]) / ckpt["std"], dtype=torch.float32).unsqueeze(1)
with torch.no_grad():
    pred = torch.cat([model(x[i:i + 64]).argmax(1) for i in range(0, len(x), 64)]).numpy()

print(f"patches: {len(yva)} | accuracy: {(pred == yva).mean():.3f}")
print(classification_report(yva, pred, target_names=classes, digits=3))
print("confusion matrix (rows = true, cols = predicted):")
print(confusion_matrix(yva, pred))
print("\nNote: the saved model is the best epoch chosen on these same patches, so the scores are slightly optimistic.")
