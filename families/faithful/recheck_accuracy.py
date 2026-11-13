#!/usr/bin/env python3
"""recheck_accuracy.py <arch> <name> [data=r2|cernbox]: rebuild the net from ~/fam_work/ir/<name>.best.pt, recompute val/test accuracy through the integer golden
(IR tables from the net) and float-vs-golden agreement on validation. Reads the test split (use only to verify a recorded number)."""
import sys, os, json, numpy as np, torch
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, H + "/../simplified")
import train as T, qnn, data, ir as IR
arch, name = sys.argv[1], sys.argv[2]; src = dict(a.split("=") for a in sys.argv[3:]).get("data", "r2")
c = T.CFG[arch]; torch.manual_seed(c["seed"])
wiring = T.tablenet_wiring(c["hidden"], c["fan"], c["wiring_seed"]) if "wiring_seed" in c else None
net = qnn.LUTNet(c["kind"], c["hidden"], c["bits_in"], c["bits_hid"], c["bits_out"], c["fan"], deg=c.get("deg"), N=c.get("N"), wiring=wiring).to("cuda")
net.load_state_dict(torch.load(os.path.expanduser(f"~/fam_work/ir/{name}.best.pt"))); net.eval().double()
_, _, Xva, yva, Xte, yte = data.load(src)
m = net.to_ir(); g = lambda a: torch.as_tensor(a).to("cuda", torch.float64)
gva = IR.predict(m, IR.bits_of(net.input_codes(g(Xva)), c["bits_in"])); gte = IR.predict(m, IR.bits_of(net.input_codes(g(Xte)), c["bits_in"]))
pf = torch.cat([net(g(Xva)[s:s + 256], fast=False).argmax(1) for s in range(0, len(yva), 256)]).cpu().numpy()
print(json.dumps(dict(name=name, val_acc_int=float((gva == yva).mean()), test_acc_int=float((gte == yte).mean()), float_int_agreement_val=float((pf == gva).mean()))))
