"""The extracted layout cell as a subcircuit body, for simulation: used by ba4l.py.

read_pex(PEX.spice) reads Magic's ext2spice output with `cthresh 0` (devices and capacitors; cell.sh writes
<cell>_pex.spice); body() writes the subcircuit's new body: the extracted devices, converted from um to SI units (mode x),
or the model's own device lines (mode p), plus the extracted capacitors and the subcircuit's own capacitors.
The extracted capacitors must join ports only: a cell with internal nets would need its nodes kept, and is refused.
"""
import argparse
import os
import re
import sys


UM = {'w': 1e-6, 'l': 1e-6, 'ad': 1e-12, 'as': 1e-12, 'pd': 1e-6, 'ps': 1e-6}


def si(v):
    return '%.6g' % v


def read_pex(path):
    """Magic names a second label of a port <port>_uq<k> (cell.tcl labels the wells with the body ports, which the tap
    cells join to the rails in an array): those are merged into the port, and a capacitor between the two dropped."""
    ports, devs, caps = None, [], []
    for line in open(path):
        line = re.sub(r'\b(\w+)_uq\d+\b', r'\1', line)
        f = line.split()
        if not f:
            continue
        if f[0].lower() == '.subckt':
            ports = list(dict.fromkeys(f[2:]))
        elif f[0][0] in 'Xx':
            nodes, model, params = f[1:5], f[5], dict(p.split('=') for p in f[6:])
            devs.append((f[0], nodes, model, params))
        elif f[0][0] in 'Cc':
            v = f[3]
            val = float(v[:-1]) * 1e-15 if v.endswith('f') else float(v)
            if f[1] != f[2]:
                caps.append((f[1], f[2], val))
    return ports, devs, caps


BODY = {'nsub', 'psub', '0'}
ACROSS = {frozenset(('CT', 'dT')), frozenset(('CC', 'dC'))}
CAPS = 'all'


def keep_cap(a, b):
    if CAPS == 'body':
        return a in BODY or b in BODY
    if CAPS == 'couple':
        return a not in BODY and b not in BODY
    if CAPS == 'noacross':
        return frozenset((a, b)) not in ACROSS
    return True


def body(name, ports, devs, caps, mode, orig):
    lines = ['* %s from layout extraction (cellsub.py --mode %s)' % (name, mode)]
    keep = [l for l in orig if re.match(r'\s*C', l)]           # the subcircuit's own capacitors
    if mode == 'p':
        lines += [l for l in orig if re.match(r'\s*X', l, re.I)]
    else:
        for i, (_, nodes, model, p) in enumerate(devs):
            ps = ' '.join('%s=%s' % (k, si(float(v) * UM[k])) for k, v in p.items() if k in UM)
            lines.append('XLX%d %s %s %s' % (i, ' '.join(nodes), model, ps))
    lines += keep
    for i, (a, b, v) in enumerate(caps):
        if not keep_cap(a, b):
            continue
        lines.append('CLX%d %s %s %s' % (i, a, b, si(v)))
    return lines
