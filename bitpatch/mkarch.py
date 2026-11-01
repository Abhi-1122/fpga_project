#!/usr/bin/env python3
"""mkarch.py : architecture L (R3 plan) -> L/arch.json.  TableNet("poly", F=4, beta=3, hidden=[256,128,64], obits=4, seed=11), 16 inputs, 5 outputs,
dead neurons removed by families/simplified/ir.py prune (connectivity only; tables are irrelevant here).

SRC_SHA256 (the value other tracks check): sha256 over the concatenation, for l = 0..L-1 of the pruned network, of
    ascii header  b"layer %d %d %d %d\n" % (l, n_l, k_l, nb_l)      (n_l kept neurons, k_l = F*bi address bits, nb_l output bits per neuron)
    the pruned src matrix [n_l, k_l] as little-endian int32, C order (row = neuron in kept order, entry j = index of the previous layer's
    output bit that drives address bit j; layer 0 indexes the 48 input bits, feature f bit b at f*3+b; layer l>0 indexes neuron*nb+bit).
The same value is recomputed in `python3 mkarch.py --check`.  `kept` gives, per layer, the original (unpruned) neuron index of each kept neuron."""
import sys, os, json, hashlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'families', 'simplified'))

def src_sha(layers):
    h = hashlib.sha256()
    for l, L in enumerate(layers):
        n, k = L['src'].shape
        h.update(b"layer %d %d %d %d\n" % (l, n, k, L['nb']))
        h.update(np.ascontiguousarray(L['src'], dtype='<i4').tobytes())
    return h.hexdigest()

def build():
    import torch, train_fams as tf, ir as IR
    tf.dev = 'cpu'; torch.manual_seed(0)
    net = tf.TableNet('poly', 4, 3, [256, 128, 64], 4, 2, 8, 11).eval()
    full = net.to_ir()
    for L in full['layers']: L['tab'] = np.zeros_like(L['tab']); L['tab'][:, 0] = np.arange(L['tab'].shape[0])   # tag neurons with their index
    pr = IR.prune(full)
    kept = [L['tab'][:, 0].tolist() for L in pr['layers']]
    return full, pr, kept

def main():
    full, pr, kept = build()
    layers = pr['layers']
    arch = dict(
        name='L', family='poly', F=4, beta=3, hidden=[256, 128, 64], obits=4, seed=11, deg=2, nin_bits=pr['nin'], nout_bits=20,
        generator='families/simplified/train_fams.py TableNet("poly", F=4, beta=3, hidden=[256,128,64], obits=4, deg=2, N=8, seed=11); wiring drawn by np.random.RandomState(11) in TableNet.__init__; pruned by families/simplified/ir.py prune',
        sha256_definition=__doc__.split('SRC_SHA256')[1].split('The same value')[0].strip(),
        unpruned_neurons=[L['src'].shape[0] for L in full['layers']],
        pruned_neurons=[L['src'].shape[0] for L in layers],
        layer_nb=[L['nb'] for L in layers], layer_k=[L['src'].shape[1] for L in layers],
        table_lut6=sum(L['src'].shape[0] * L['nb'] * (1 << (L['src'].shape[1] - 6)) for L in layers),
        src_sha256=src_sha(layers),
        kept_original_index=kept,
        src=[L['src'].astype(int).tolist() for L in layers])
    json.dump(arch, open(os.path.join(HERE, 'L', 'arch.json'), 'w'))
    print({k: v for k, v in arch.items() if k not in ('src', 'kept_original_index', 'sha256_definition')})

def check():
    a = json.load(open(os.path.join(HERE, 'L', 'arch.json')))
    layers = [dict(src=np.array(s, dtype=np.int64), nb=nb) for s, nb in zip(a['src'], a['layer_nb'])]
    assert src_sha(layers) == a['src_sha256']
    print('arch.json src_sha256 OK', a['src_sha256'])

if __name__ == '__main__':
    check() if '--check' in sys.argv else main()
