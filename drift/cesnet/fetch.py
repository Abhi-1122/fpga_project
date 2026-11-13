"""Sample days of CESNET-QUIC22 (Zenodo 7963302, four Tuesdays) or CESNET-TLS-Year22 (Zenodo 10608607, the second Tuesday of each month of 2022)
without downloading the 21 GB / 30 GB zip: the zip is read with HTTP Range requests, one day's flow file is streamed, each row is kept with probability
TARGET/saved (random.Random(day), saved from the day's stats json) and only the model columns are written. Addresses, ports, ASN, SNI, user agent and
JA3 are dropped while reading and never reach disk.
usage (Slurm only, stdlib, python 3.6+):  python3 fetch.py OUTDIR [--dataset quic22|tlsy22] [YYYYMMDD ...]     default: quic22, its default days
                                          python3 fetch.py --selftest
Per day: <prefix>_<day>.csv.gz, <prefix>_<day>.stats.json, <prefix>_<day>.meta.json (rows seen/kept, stats total); prefix q22 or tls. A day whose three files
agree is skipped."""
import concurrent.futures, csv, gzip, io, json, lzma, os, random, sys, time, zipfile, http.client, urllib.error, urllib.request

TARGET = 400000
COMMON = ["TIME_FIRST", "DURATION", "BYTES", "BYTES_REV", "PACKETS", "PACKETS_REV", "PPI_LEN", "PPI_DURATION", "PPI_ROUNDTRIPS", "FLOW_ENDREASON_IDLE",
          "FLOW_ENDREASON_ACTIVE", "FLOW_ENDREASON_OTHER"]
DATASETS = {
    "quic22": dict(url="https://zenodo.org/api/records/7963302/files/cesnet-quic22.zip/content", ext="csv.gz", prefix="q22",
                   days=["20221101", "20221108", "20221115", "20221122"], head=COMMON + ["QUIC_VERSION"]),
    "tlsy22": dict(url="https://zenodo.org/api/records/10608607/files/CESNET-TLS-Year22.zip/content", ext="csv.xz", prefix="tls",
                   days=["20220111", "20220208", "20220308", "20220412", "20220510", "20220614", "20220712", "20220809", "20220913", "20221011",
                         "20221108", "20221206"], head=COMMON + ["FLOW_ENDREASON_END"]),       # 20221213 is empty in the archive
}
DS = DATASETS["quic22"]
PHIST = ["PHIST_SRC_SIZES", "PHIST_DST_SIZES", "PHIST_SRC_IPT", "PHIST_DST_IPT"]


def outcols():
    return DS["head"] + ["ipt%d" % i for i in range(30)] + ["dir%d" % i for i in range(30)] + ["size%d" % i for i in range(30)] \
        + ["%s_%d" % (p, i) for p in PHIST for i in range(8)] + ["APP", "CATEGORY"]


class RFile(io.RawIOBase):
    """read-only seekable view of a remote file. Zenodo serves one connection at about 70 kB/s, so blocks of BLOCK bytes are fetched by AHEAD parallel
    Range requests ahead of the read position; each request is retried with backoff"""
    BLOCK, AHEAD = 2 << 20, 8
    def __init__(s, url, ahead=AHEAD):
        s.url, s.pos, s.ahead, s.fut = url, 0, ahead, {}
        s.ex = concurrent.futures.ThreadPoolExecutor(ahead)
        s.size = int(s.get(0, 0, True).headers["Content-Range"].split("/")[1])
    def get(s, a, b, head=False):
        for k in range(10):
            try:
                r = urllib.request.urlopen(urllib.request.Request(s.url, headers={"Range": "bytes=%d-%d" % (a, b)}), timeout=60)
                if head: return r
                d = r.read()
                if len(d) == b - a + 1: return d
            except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
                print("retry %d at byte %d: %s" % (k + 1, a, type(e).__name__), file=sys.stderr, flush=True)
            time.sleep(min(2 ** k, 60))
        raise IOError("range read failed at byte %d" % a)
    def block(s, i):
        if i not in s.fut: s.fut[i] = s.ex.submit(s.get, i * s.BLOCK, min((i + 1) * s.BLOCK, s.size) - 1)
        return s.fut[i]
    def seekable(s): return True
    def readable(s): return True
    def tell(s): return s.pos
    def seek(s, o, w=0):
        s.pos = o if w == 0 else (s.pos + o if w == 1 else s.size + o); return s.pos
    def readinto(s, buf):
        if s.pos >= s.size: return 0
        i = s.pos // s.BLOCK
        for k in [k for k in s.fut if k < i or k >= i + s.ahead]: s.fut.pop(k).cancel()
        for k in range(i, min(i + s.ahead, -(-s.size // s.BLOCK))): s.block(k)
        d = s.block(i).result(); o = s.pos - i * s.BLOCK; n = min(len(buf), len(d) - o)
        buf[:n] = d[o:o + n]; s.pos += n; return n


def open_zip(url=None):
    return zipfile.ZipFile(io.BufferedReader(RFile(url or DS["url"]), RFile.BLOCK))


def pad(v, n):
    v = list(v)[:n]
    return v + [0] * (n - len(v))


def convert(row, ix):
    """one csv row -> output row (PPI is [[ipt],[dir],[size]] (TLS adds a 4th list, push flags, not kept); shorter flows are zero padded)"""
    ppi = json.loads(row[ix["PPI"]])
    out = [row[ix[c]] for c in DS["head"]] + pad(ppi[0], 30) + pad(ppi[1], 30) + pad(ppi[2], 30)
    for p in PHIST: out += pad(json.loads(row[ix[p]]), 8)
    return out + [row[ix["APP"]], row[ix["CATEGORY"]]]


def count_rows(path):
    with gzip.open(path, "rt") as f: return sum(1 for _ in f) - 1


def done(out, day):
    try:
        m = json.load(open("%s/%s_%s.meta.json" % (out, DS["prefix"], day)))
        return os.path.exists("%s/%s_%s.stats.json" % (out, DS["prefix"], day)) and count_rows("%s/%s_%s.csv.gz" % (out, DS["prefix"], day)) == m["rows_kept"]
    except (IOError, ValueError, KeyError, EOFError, OSError):
        return False


def fetch_day(z, names, out, day):
    stats = json.loads(z.read(names["stats-%s.json" % day]).decode())
    total = stats["global"]["total-saved"]; p = TARGET / float(total); rng = random.Random(int(day))
    base = "%s/%s_%s" % (out, DS["prefix"], day); json.dump(stats, open(base + ".stats.json", "w"))
    seen = kept = 0; t0 = time.time(); tmp = base + ".csv.gz.part"
    with z.open(names["flows-%s.%s" % (day, DS["ext"])]) as raw, gzip.open(tmp, "wt", newline="") as fo:
        dec = gzip.GzipFile(fileobj=raw) if DS["ext"].endswith("gz") else lzma.LZMAFile(raw)
        rd = csv.reader(io.TextIOWrapper(dec, "utf-8", newline=""))
        ix = {c: i for i, c in enumerate(next(rd))}
        w = csv.writer(fo); w.writerow(outcols())
        for row in rd:
            seen += 1
            if rng.random() < p: w.writerow(convert(row, ix)); kept += 1
            if seen % 500000 == 0: print(day, "seen", seen, "kept", kept, "%.0fs" % (time.time() - t0), flush=True)
    os.rename(tmp, base + ".csv.gz")
    meta = dict(day=day, rows_seen=seen, rows_kept=kept, stats_total_saved=total, seen_matches_stats=(seen == total), p=p, seconds=time.time() - t0)
    json.dump(meta, open(base + ".meta.json", "w"))
    print(day, json.dumps(meta), flush=True)
    return meta["seen_matches_stats"]


def selftest():
    ix = {c: i for i, c in enumerate(DS["head"] + ["PPI"] + PHIST + ["APP", "CATEGORY"])}
    row = ["1", "2.5", "3", "4", "5", "6", "2", "7", "1", "1", "0", "0", "9"] + ["[[1, 2], [1, -1], [100, 200]]"] + ["[1, 2, 3, 4, 5, 6, 7, 8]"] * 4 + ["a", "b"]
    o = convert(row, ix)
    assert len(o) == len(outcols()) and o[13:15] == [1, 2] and o[43:45] == [1, -1] and o[45] == 0 and o[73:75] == [100, 200] and o[-2:] == ["a", "b"]
    print("fetch selftest OK, %d output columns" % len(outcols()))


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]: selftest(); sys.exit()
    out, args = os.path.expanduser(sys.argv[1]), sys.argv[2:]
    if args[:1] == ["--dataset"]: DS = DATASETS[args[1]]; args = args[2:]
    days = args or DS["days"]
    os.makedirs(out, exist_ok=True)
    todo = [d for d in days if not done(out, d)]
    ok = True
    if todo:
        z = open_zip(); names = {i.filename.split("/")[-1]: i.filename for i in z.infolist()}
        for d in todo: ok &= fetch_day(z, names, out, d)
    print("skipped (already valid):", [d for d in days if d not in todo])
    sys.exit(0 if ok else 2)
