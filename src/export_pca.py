import numpy as np

d = np.load("data/processed_train.npz")
np.savez("pca_params.npz", pca_mean=d["pca_mean"], pca_components=d["pca_components"])
print("saved pca_params.npz", d["pca_components"].shape)
