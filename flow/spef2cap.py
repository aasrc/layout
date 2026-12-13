"""Routed-wire capacitances from a SPEF, lumped per net: used by ba4l.py.

read_spef(RING.spef) reads OpenRCX's output for a block written by ring2v4l.py (pnr.tcl) and returns each net's capacitance
to ground and each pair of nets' coupling capacitance, in farads, by the block's (Verilog) net names. Resistance is not
modeled: the clock generator drives each clock as one node. The cells' own parasitics are not in the SPEF: ba4l.py puts
the cell's extraction into the bench's PASS.
"""
import argparse
import csv
import os
import re
import sys
from collections import defaultdict


def read_spef(path):
    text = open(path).read()
    unit = re.search(r'\*C_UNIT\s+([\d.eE+-]+)\s+(\w+)', text)
    scale = float(unit.group(1)) * {'PF': 1e-12, 'FF': 1e-15, 'F': 1.0}[unit.group(2).upper()]
    names = {}
    nm = re.search(r'\*NAME_MAP(.*?)\n\*(?:PORTS|D_NET|POWER_NETS|GROUND_NETS)', text, re.S)
    if nm:
        for line in nm.group(1).splitlines():
            f = line.split(None, 1)
            if len(f) == 2:
                names[f[0]] = f[1].strip()

    def nm_(s):
        return names.get(s, s.lstrip('*') if not s.startswith('*') or s not in names else s)

    nets = re.split(r'\n\*D_NET\s+', text)[1:]
    pin_net = {}
    parsed = []
    for blk in nets:
        head, _, body = blk.partition('\n')
        net = names.get(head.split()[0], head.split()[0])
        conn = re.search(r'\*CONN(.*?)(\*CAP|\*RES|\*END)', body, re.S)
        if conn:
            for line in conn.group(1).splitlines():
                f = line.split()
                if len(f) >= 2 and f[0] in ('*I', '*P'):
                    inst, _, pin = f[1].rpartition(':')
                    key = (names.get(inst, inst) + ':' + pin) if inst else names.get(f[1], f[1])
                    pin_net[key] = net
        cap = re.search(r'\*CAP(.*?)(\*RES|\*END)', body, re.S)
        parsed.append((net, cap.group(1) if cap else ''))

    def node_net(node, here):
        base, sep, rest = node.rpartition(':')
        if not sep:
            return names.get(node, node)
        b = names.get(base, base)
        if b + ':' + rest in pin_net:
            return pin_net[b + ':' + rest]
        return b
    ground = defaultdict(float)
    couple = defaultdict(float)          # (section net, other net) -> F
    for net, caps in parsed:
        for line in caps.splitlines():
            f = line.split()
            if len(f) == 3:
                ground[net] += float(f[2]) * scale
            elif len(f) == 4:
                a, b = node_net(f[1], net), node_net(f[2], net)
                other = b if a == net else a
                if other == net:
                    ground[net] += float(f[3]) * scale
                else:
                    couple[(net, other)] += float(f[3]) * scale
    pairs = {}
    for (a, b), v in couple.items():
        k = tuple(sorted((a, b)))
        pairs[k] = max(pairs.get(k, 0.0), v)    # listed in both nets' sections, or once
    return ground, pairs
