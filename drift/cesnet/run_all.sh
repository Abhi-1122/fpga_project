#!/bin/bash
# usage: drift/cesnet/run_all.sh            full check on CESNET-QUIC22 (GPU): prep if needed, 2 variants x 2 models x one training per day, evaluate (results_quic22/, logs_quic22/)
#        DATASET=tlsy22 drift/cesnet/run_all.sh   the same on CESNET-TLS-Year22 (12 days; work dir ~/cesnet_work/tls, results_tls/, logs_tls/)
#        SMOKE=1 drift/cesnet/run_all.sh    tiny run (5000 rows per day, 2 epochs, SMOKE_EPOCHS to change) in $W/smoke; results go to $W/smoke/results; DEVICE=cpu for CPU
# Needs $RAW/<prefix>_<day>.csv.gz for the dataset's days (default ~/cesnet_work/raw, from fetch.py). Resumable: a finished model (its .json) is skipped.
# Env: W work dir (~/cesnet_work), RAW, EPOCHS (100), DEVICE (cuda). Logs: drift/cesnet/logs_quic22 or logs_tls (smoke: $W/smoke/logs).
set -e
H=$(cd "$(dirname "$0")" && pwd); DATASET=${DATASET:-quic22}; SUF=_quic22; [ "$DATASET" = quic22 ] || SUF=_tls
DAYS=$(cd "$H" && python3.12 -c "import prep; print(' '.join(prep.DATASETS['$DATASET'][1]))")
W=${W:-$HOME/cesnet_work}; [ "$DATASET" = quic22 ] || W=${W}/tls; RAW=${RAW:-$HOME/cesnet_work/raw}; EPOCHS=${EPOCHS:-100}; DEVICE=${DEVICE:-cuda}; NICE=; ROWS=
if [ -n "$SMOKE" ]; then
  W=$W/smoke; EPOCHS=${SMOKE_EPOCHS:-2}; ROWS="--rows 5000"
  RES=$W/results; LOGS=$W/logs
else
  RES=$H/results$SUF; LOGS=$H/logs$SUF
fi
mkdir -p "$W/models" "$RES" "$LOGS"; cd "$H"
t0=$(date +%s)
{ [ -f "$W/classes.json" ] && [ -f "$RES/class_shares.csv" ]; } || $NICE python3.12 prep.py --dataset "$DATASET" --raw "$RAW" --work "$W" --results "$RES" $ROWS 2>&1 | tee "$LOGS/prep.log"
# GPU time estimate: seconds per optimiser step measured on the RTX 3070 Ti with train.py (5 epochs on 20221101, batch 1024): poly_s 5.5 ms, poly_L 8.0 ms,
# float MLP 1.5 ms; steps = epochs x ceil(0.8 x 400000 x closed-world fraction / 1024). Excludes the golden-model scoring after each run (seconds).
python3.12 - "$H" "$RES" "${EST_EPOCHS:-100}" "${DAYS%% *}" $(echo $DAYS | wc -w) <<'EOF'
import sys, math, pandas as pd
R, E, D0, ND = sys.argv[2], int(sys.argv[3]), sys.argv[4], int(sys.argv[5]); sps = dict(poly_s=0.0055, poly_L=0.0080, mlp=0.0015)
cs = pd.read_csv(R + "/class_shares.csv"); tot = 0
for v, m in (("early10", "poly_s"), ("Lcompat", "poly_L")):
    d = cs[(cs.variant == v) & (cs.day.astype(str) == D0)]; keep = d.rows_kept.iloc[0] / (d.n.iloc[0] / d.share_of_all_flows.iloc[0])
    steps = E * math.ceil(0.8 * 400000 * keep / 1024)
    for mm in (m, "mlp"): tot += ND * steps * sps[mm]; print(f"estimate {v} {mm}: {steps} steps/run, {sps[mm]*1000:.1f} ms/step -> {ND*steps*sps[mm]/60:.1f} min for {ND} days")
print(f"estimated GPU time for the whole run at {E} epochs: {tot/60:.0f} min")
EOF
for v in early10 Lcompat; do
  case $v in early10) models="poly_s mlp";; Lcompat) models="poly_L mlp";; esac
  for m in $models; do for d in $DAYS; do
    n=${v}_${m}_$d
    if [ -f "$W/models/$n.json" ]; then echo "skip $n"; continue; fi
    s=$(date +%s); $NICE python3.12 train.py $v $d $m --epochs "$EPOCHS" --device "$DEVICE" --work "$W" > "$LOGS/$n.log" 2>&1
    echo "$n done in $(( $(date +%s) - s )) s: $(tail -1 "$LOGS/$n.log" | python3.12 -c 'import sys,json; r=json.loads(sys.stdin.read()); print("val %.4f test %.4f" % (r["val_acc"], r["test_acc"]), "agree", r.get("float_int_agreement_val"))')"
  done; done
done
$NICE python3.12 evaluate.py --dataset "$DATASET" --work "$W" --results "$RES" 2>&1 | tee "$LOGS/evaluate.log"
echo "total $(( $(date +%s) - t0 )) s"
