"""Shared JSC (OpenML) data access. Train/val/test: the community split (664k/166k); val = last 10% of a fixed permutation of train.
Test is never used for any choice (model selection uses val only)."""
import os, numpy as np
D = os.environ.get("JSC_DIR", os.path.expanduser("~/jsc_data"))

def load():
    Xtr = np.load(f"{D}/X_train.npy").astype(np.float32); ytr = np.load(f"{D}/y_train.npy").argmax(1)
    Xte = np.load(f"{D}/X_test.npy").astype(np.float32); yte = np.load(f"{D}/y_test.npy").argmax(1)
    p = np.random.RandomState(0).permutation(len(Xtr)); nv = len(p) // 10
    va, tr = p[:nv], p[nv:]
    return Xtr[tr], ytr[tr], Xtr[va], ytr[va], Xte, yte

def quantile_codes(Xfit, X, bits):
    """per-feature equi-probable bins fitted on Xfit -> integer codes 0..2^bits-1 (the host-side input quantiser)."""
    q = np.linspace(0, 1, (1 << bits) + 1)[1:-1]
    th = np.quantile(Xfit, q, axis=0).T            # [F, 2^b - 1]
    codes = np.stack([np.searchsorted(th[f], X[:, f], side="right") for f in range(X.shape[1])], 1)
    return codes.astype(np.int64), th
