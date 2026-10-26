"""sensitivity: gentler fine-tune (7 d window, lr 1e-4, 1 epoch, seed 0) vs never (seed 0 of main run); day-bootstrap, paired."""
import numpy as np
def met(c):
    t = np.trace(c, axis1=-2, axis2=-1); s = c.sum((-2, -1)); r = c.sum(-1); p = c.sum(-2)
    return t / s, (t * s - (r * p).sum(-1)) / np.sqrt((s**2 - (p**2).sum(-1)) * (s**2 - (r**2).sum(-1)))
rng = np.random.default_rng(1); out = ["asset,policy,MCC,MCC_delta_vs_never,delta_lo,delta_hi,acc,acc_delta_vs_never"]
for a in ["BTCUSDT", "ETHUSDT", "SOLUSDT"]:
    z, n0 = np.load(f"results/conf_{a}_sens.npz"), np.load(f"results/conf_{a}.npz")["never"][0].astype(float); nd = len(n0)
    W = rng.multinomial(nd, np.ones(nd) / nd, 2000)
    for p in ["ft_1d", "ft_6h", "ft_1h", "ft_15m", "ft_5m"]:
        c = z[p][0].astype(float); bc, b0 = np.einsum("bd,dij->bij", W, c), np.einsum("bd,dij->bij", W, n0)
        d = met(bc)[1] - met(b0)[1]; lo, hi = np.percentile(d, [2.5, 97.5])
        out.append(f"{a},{p},{met(c.sum(0))[1]:.4f},{met(c.sum(0))[1]-met(n0.sum(0))[1]:+.4f},{lo:+.4f},{hi:+.4f},{met(c.sum(0))[0]:.4f},{met(c.sum(0))[0]-met(n0.sum(0))[0]:+.4f}")
open("results/sensitivity.csv", "w").write("\n".join(out) + "\n"); print("\n".join(out))
