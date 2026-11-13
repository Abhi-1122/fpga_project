"""Feature matrices for the CESNET check (CESNET-QUIC22 and CESNET-TLS-Year22).
usage: python3.12 prep.py [--dataset quic22|tlsy22] [--raw ~/cesnet_work/raw] [--work ~/cesnet_work] [--results DIR] [--rows N]     prep.py --selftest
Reads <prefix>_<day>.csv.gz (fetch.py output) for the dataset's days (DATASETS) and writes <work>/<variant>_<day>.npz (X float32, y int, split 0/1/2 = train/val/test,
classes, n_padded), <work>/classes.json and <results>/class_shares.csv (default results: results_quic22/ or results_tls/ next to this script). --rows N keeps a random N rows per day (smoke test).
Classes: top-K services (APP) of the first day, fixed for all later days; flows of other services and the background label are dropped (closed world).
  early10  first 10 packets, signed payload size (size x direction) and log1p(inter-packet time) per packet = 20 features, K = 10
  Lcompat  first 8 packets, the same two values = 16 features, K = 5 (the input/output interface of the L template: 16 x 3 bits in, 5 out)
Features are standardised with mean/std of the first day's training split and the same numbers are used for every later day. Flows with fewer packets
than the window are zero padded (count in class_shares.csv). The few negative inter-packet times (-1) are clipped to 0."""
import argparse, json, os, sys, numpy as np, pandas as pd

DATASETS = {"quic22": ("q22", ["20221101", "20221108", "20221115", "20221122"]),                                  # four Tuesdays, fetch.py
            "tlsy22": ("tls", ["20220111", "20220208", "20220308", "20220412", "20220510", "20220614", "20220712", "20220809", "20220913",
                               "20221011", "20221108", "20221206"])}                                               # second Tuesday per month
PREFIX, DAYS = DATASETS["quic22"]
VARIANTS = {"early10": dict(n=10, K=10), "Lcompat": dict(n=8, K=5)}
BACKGROUND = "default-background"
PPI = [f"{p}{i}" for p in ("ipt", "dir", "size") for i in range(30)]


def features(ipt, dr, size, n):
    """[N,30] arrays -> [N,2n] with per packet (signed size, log1p ipt)"""
    f = np.empty((len(ipt), 2 * n), np.float32)
    f[:, 0::2] = size[:, :n] * dr[:, :n]; f[:, 1::2] = np.log1p(np.maximum(ipt[:, :n], 0))
    return f


def load_day(raw, day, rows):
    df = pd.read_csv(f"{raw}/{PREFIX}_{day}.csv.gz", usecols=["APP", "PPI_LEN"] + PPI)
    return df.sample(rows, random_state=0) if rows and rows < len(df) else df


def selftest():
    f = features(np.array([[0, 3.0, 7.0]]), np.array([[1, -1, 1]]), np.array([[1200, 100, 50]]), 2)
    assert np.allclose(f, [[1200, 0, -100, np.log1p(3.0)]]), f
    print("prep selftest OK:", f.tolist())


def main():
    global PREFIX, DAYS
    ap = argparse.ArgumentParser(); ap.add_argument("--dataset", default="quic22", choices=list(DATASETS)); ap.add_argument("--raw", default="~/cesnet_work/raw"); ap.add_argument("--work", default="~/cesnet_work")
    ap.add_argument("--results", default=None); ap.add_argument("--rows", type=int, default=0)
    a = ap.parse_args(); PREFIX, DAYS = DATASETS[a.dataset]; R0 = a.results or os.path.dirname(os.path.abspath(__file__)) + ("/results_quic22" if a.dataset == "quic22" else "/results_tls")
    raw, W, R = (os.path.expanduser(p) for p in (a.raw, a.work, R0)); os.makedirs(W, exist_ok=True); os.makedirs(R, exist_ok=True)
    first = load_day(raw, DAYS[0], a.rows)
    ranked = first.APP[first.APP != BACKGROUND].value_counts().index.tolist()
    meta, shares = {}, []
    for v, s in VARIANTS.items():
        meta[v] = dict(classes=ranked[:s["K"]], n_packets=s["n"])
    scaler = {}
    for day in DAYS:
        df = first if day == DAYS[0] else load_day(raw, day, a.rows)
        ipt, dr, size = (df[[f"{p}{i}" for i in range(30)]].to_numpy(np.float32) for p in ("ipt", "dir", "size"))
        rng = np.random.RandomState(int(day)); perm = rng.permutation(len(df))
        for v, s in VARIANTS.items():
            cls = meta[v]["classes"]; y = df.APP.map({c: i for i, c in enumerate(cls)}).fillna(-1).to_numpy().astype(np.int64)
            keep = y >= 0; X = features(ipt, dr, size, s["n"])
            sp = np.zeros(len(df), np.int8); sp[perm[int(.8 * len(df)):]] = 1; sp[perm[int(.9 * len(df)):]] = 2      # split drawn before the closed-world drop
            if day == DAYS[0]:
                tr = keep & (sp == 0); scaler[v] = (X[tr].mean(0), X[tr].std(0) + 1e-6)
                meta[v]["mean"], meta[v]["std"] = scaler[v][0].tolist(), scaler[v][1].tolist()
            X = ((X - scaler[v][0]) / scaler[v][1]).astype(np.float32)
            padded = int((df.PPI_LEN.to_numpy()[keep] < s["n"]).sum())
            np.savez_compressed(f"{W}/{v}_{day}.npz", X=X[keep], y=y[keep], split=sp[keep], classes=np.array(cls), n_padded=padded)
            cnt = np.bincount(y[keep], minlength=len(cls))
            for i, c in enumerate(cls):
                shares.append(dict(variant=v, day=day, cls=c, n=int(cnt[i]), share_in_closed_world=cnt[i] / cnt.sum(), share_of_all_flows=cnt[i] / len(df),
                                   rows_kept=int(keep.sum()), frac_padded=padded / max(1, keep.sum())))
            print(v, day, "rows", len(df), "kept", int(keep.sum()), "padded", padded, "split", np.bincount(sp[keep]).tolist(), flush=True)
    json.dump(meta, open(f"{W}/classes.json", "w"), indent=1)
    pd.DataFrame(shares).to_csv(f"{R}/class_shares.csv", index=False)
    print("classes", {v: m["classes"] for v, m in meta.items()})


if __name__ == "__main__":
    selftest() if sys.argv[1:] == ["--selftest"] else main()
