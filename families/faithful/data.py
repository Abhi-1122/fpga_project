"""JSC data for the faithful-model study.
cernbox: port of the official loader (PolyLUT datasets/jet_substructure/dataset.py:37-91, NeuraLUT v1.0.0 identical):
         h5 file -> drop_duplicates -> train_test_split(test_size=0.2, random_state=42) -> StandardScaler fit on the 80% part.
r2:      the KANELE copy of OpenML 42468 used in R2 (families/simplified/jsc.py).
Validation = last 10% of a fixed permutation of the 80% part (R2 convention); test is never used for a choice."""
import os, numpy as np
CERN = os.environ.get("JSC_CERN", os.path.expanduser("~/jsc_cernbox/jsc.z"))
INPUTS = ["j_zlogz", "j_c1_b0_mmdt", "j_c1_b1_mmdt", "j_c1_b2_mmdt", "j_c2_b1_mmdt", "j_c2_b2_mmdt", "j_d2_b1_mmdt", "j_d2_b2_mmdt",
          "j_d2_a1_b1_mmdt", "j_d2_a1_b2_mmdt", "j_m2_b1_mmdt", "j_m2_b2_mmdt", "j_n2_b1_mmdt", "j_n2_b2_mmdt", "j_mass_mmdt", "j_multiplicity"]
LABELS = ["j_g", "j_q", "j_w", "j_z", "j_t"]          # yaml_IP_OP_config.yml:16-39


def official():
    import h5py, pandas as pd
    from sklearn.model_selection import train_test_split
    from sklearn import preprocessing
    with h5py.File(CERN, "r") as f: tree = f["t_allpar_new"][()]
    df = pd.DataFrame(tree, columns=list(set(INPUTS + LABELS))).drop_duplicates()   # dataset.py:48-51
    X, y = df[INPUTS].values, df[LABELS].values
    Xa, Xte, ya, yte = train_test_split(X, y, test_size=0.2, random_state=42)       # dataset.py:62-64
    sc = preprocessing.StandardScaler().fit(Xa)                                      # dataset.py:65-69 (NormalizeInputs: 1)
    return sc.transform(Xa).astype(np.float32), ya.argmax(1), sc.transform(Xte).astype(np.float32), yte.argmax(1)


def r2():
    D = os.path.expanduser("~/jsc_data")
    return (np.load(f"{D}/X_train.npy").astype(np.float32), np.load(f"{D}/y_train.npy").argmax(1),
            np.load(f"{D}/X_test.npy").astype(np.float32), np.load(f"{D}/y_test.npy").argmax(1))


def load(src="cernbox"):
    Xa, ya, Xte, yte = official() if src == "cernbox" else r2()
    p = np.random.RandomState(0).permutation(len(Xa)); nv = len(p) // 10
    va, tr = p[:nv], p[nv:]
    return Xa[tr], ya[tr], Xa[va], ya[va], Xte, yte
