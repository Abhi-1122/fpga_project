"""Size of an update FROM the January model already on the chip, for every patch file of finetune.py.
usage: python3.12 update_size.py TEMPLATE_L.bit [--patches ~/cesnet_work/tls/partial/patches] [--map ../../bitpatch/maps/L.npz] [--out sizes.csv] [--anchors maps/t3.npz maps/cbt1.npz] [--only a,b] [--check N]
TEMPLATE_L.bit is the routed L template bitstream (cluster: ~/lutnn_r3/bitmap/work/tmpl_L.bit, sha256 a0a857fc...; it is not in the repository).
bitdiff.py takes the template as its base. The January patch cannot be written as a full bitstream by bitpatch.py (its re-layout step stops with
'FAR of rank 34967 unknown' for this model), so the update from January is built from the template with the same functions bitdiff.py uses:
  1. frames of the January model = bitdiff.changed_frames(template, map, January INIT)      {(section, rank): (word offset, template frame, January frame)}
  2. frames of the new model     = bitdiff.changed_frames(template, map, new INIT)
  3. frames to write             = frames whose content differs between 1 and 2 (a frame untouched by one model has the template content there)
  4. bitdiff.plan_runs / build_payload / bitpatch.build_output write them as a difference bitstream (header, command skeleton, padding blocks of
     maps/L.pads.json, frame runs, CRC check words recomputed): a real file, written to --workdir and measured.
Columns: cells_changed (LUT cells whose INIT differs from January), bits_changed (INIT bits), frames_changed, frame_bytes = frames x 93 words x 4 bytes,
diff_bytes = size of the written difference bitstream (diff_bytes - frame_bytes is the fixed part; row 'empty' is the diff with no frame).
--check N: for the N patches with most frames the written diff is decoded back (bitdiff.apply_diff, independent frame decoder), the number of frames it writes must
equal frames_changed, every written frame whose content differs from the template must equal the new model's frame, and the CRC check words and header must be consistent
(bitpatch.crc_ok, swcrc). A full January-patched stream (golden) does not exist, so this is the check that the frames in the file are the intended ones."""
import argparse, csv, glob, os, struct, sys, time, hashlib
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + "/../../bitpatch")
import bitpatch, bitdiff, swcrc


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("template"); ap.add_argument("--patches", default="~/cesnet_work/tls/partial/patches")
    ap.add_argument("--map", default=H + "/../../bitpatch/maps/L.npz"); ap.add_argument("--out", default=H + "/sizes.csv")
    ap.add_argument("--anchors", nargs="*", default=[H + "/../../bitpatch/maps/t3.npz", H + "/../../bitpatch/maps/cbt1.npz"], help="maps of the other templates of the device (address model, as bitdiff.py --anchors)")
    ap.add_argument("--workdir", default="/tmp/partial_bits"); ap.add_argument("--check", type=int, default=3); ap.add_argument("--only", default=None); a = ap.parse_args()
    bitdiff.EXTRA_MAPS[:] = a.anchors; P = os.path.expanduser(a.patches); os.makedirs(a.workdir, exist_ok=True)
    tm = bitpatch.Tmpl(a.template); mp = bitpatch.Map(a.map); assert tm.sha == mp.sha, "template does not match the map"
    pads = bitdiff.load_pads(a.map[:-4] + ".pads.json")
    jan = bitpatch.read_patch(P + "/january.patch.txt"); JF, _ = bitdiff.changed_frames(tm, mp, jan)
    names = sorted(os.path.basename(f)[:-len(".patch.txt")] for f in glob.glob(P + "/*.patch.txt") if "january" not in f) if a.only is None else a.only.split(",")

    def diff_from_january(new):
        XF, _ = bitdiff.changed_frames(tm, mp, new); need = {}
        for k in set(JF) | set(XF):
            woff, old, _ = (XF.get(k) or JF[k]); jc = JF[k][2] if k in JF else old; xc = XF[k][2] if k in XF else old
            if jc != xc: need[k] = (woff, jc, xc)
        W, info = bitdiff.build_payload(tm, bitdiff.plan_runs(tm, mp, need), pads)
        out, _ = bitpatch.build_output(tm, struct.pack(">%dI" % len(W), *W))
        return out, need, XF

    out, _, _ = diff_from_january(jan); empty = len(out)
    rows = [dict(name="empty", cells_changed=0, bits_changed=0, frames_changed=0, frame_bytes=0, diff_bytes=empty)]
    for nm in names:
        t0 = time.time(); new = bitpatch.read_patch(f"{P}/{nm}.patch.txt")
        out, need, XF = diff_from_january(new)
        ch = [c for c in new if new[c] != jan[c]]
        rows.append(dict(name=nm, cells_changed=len(ch), bits_changed=sum(bin(new[c] ^ jan[c]).count("1") for c in ch), frames_changed=len(need),
                         frame_bytes=len(need) * 93 * 4, diff_bytes=len(out), diff_sha256=hashlib.sha256(out).hexdigest()[:16]))
        r = rows[-1]; open(f"{a.workdir}/{nm}.diff.bit", "wb").write(out)
        print(nm, r["cells_changed"], "cells", r["frames_changed"], "frames", r["diff_bytes"], "bytes", "%.1fs" % (time.time() - t0), flush=True)
    base = None
    for r in sorted(rows[1:], key=lambda r: -r["frames_changed"])[:a.check]:
        if not r["frames_changed"]: continue
        if base is None: base = bitdiff.image_of(a.template)
        raw = open(f"{a.workdir}/{r['name']}.diff.bit", "rb").read(); new = bitpatch.read_patch(f"{P}/{r['name']}.patch.txt")
        img, n = bitdiff.apply_diff(tm, mp, raw, a.template); out, need, XF = diff_from_january(new)
        bad = [k for k, (woff, jc, xc) in need.items() if xc != tuple(tm.w[woff:woff + 93]) and img[k] != struct.pack(">93I", *xc)]
        hf, ps, w = bitdiff.words_of(raw); crc_n, crc_bad = bitpatch.crc_ok(raw[ps:])
        hdr = hf["e_len"] == len(raw) - ps and swcrc.stored(hf) == swcrc.sw_crc(raw[ps:])
        r["checked"] = (n == r["frames_changed"] and not bad and crc_bad == 0 and hdr)
        print("check", r["name"], "frames written", n, "expected", r["frames_changed"], "wrong frames", len(bad), "crc checks", crc_n, "bad", crc_bad, "header ok", hdr, "->", r["checked"], flush=True)
    f = ["name", "cells_changed", "bits_changed", "frames_changed", "frame_bytes", "diff_bytes", "diff_sha256", "checked"]
    w = csv.DictWriter(open(a.out, "w", newline=""), f); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
