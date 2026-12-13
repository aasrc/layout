"""A 4LAL ring bench's PASS gates as a structural Verilog netlist of one layout cell, for place and route.

    python ring2v4l.py BENCH.cir OUTDIR [--cell pass_r1] [--top ring] [--inst X9]

Standalone (Python's standard library only), for 4LAL's ring benches: the bench and the files it includes (.inc, found
beside the bench) are read as plain SPICE, every .SUBCKT collected, and one top-level instance, the ring, expanded down
to 2L.cir's PASS (one t-gate: D GT GC S nsub psub). Nodes are named as ngspice names them when it flattens a deck
(x9.xl2g6.z_1st: the instance path, lower case, then the subcircuit's node), so the map below joins the bench's nodes.
.if blocks are not evaluated: a subcircuit defined twice is refused, and so is a .if in the ring's own hierarchy (around
the ring's instance line, or in a subcircuit between it and PASS), since the PASS exported could differ from those
simulated. A .global node used inside the ring is refused (it would become an internal wire of the ring), and so is a
ring that holds a device other than PASS and capacitors (the wire-load capacitors in PHAS2 and the gates,
the wire-load model, which back-annotation cancels). --inst picks the ring (default: the top-level instance with the most PASS under it); ba4l.py
picks it the same way, through read_bench() and pick_ring() here.

Writes OUTDIR/<top>.v and OUTDIR/<top>_map.csv (kind, Verilog name, bench node name).
"""
import argparse
import csv
import os
import re
import sys
from collections import Counter

PINS = ('d', 'gt', 'gc', 's', 'nsub', 'psub')
LEF = {'d': 'D', 'gt': 'GT', 'gc': 'GC', 's': 'S', 'nsub': 'nsub', 'psub': 'psub'}


def lines_of(path, seen=None):
    """logical lines of a deck and its includes: continuations joined, comments and inline $ comments removed"""
    seen = set() if seen is None else seen
    path = os.path.normpath(path)
    if path.lower() in seen:
        return []
    seen.add(path.lower())
    out, cur = [], None
    for raw in open(path, errors='replace').read().splitlines():
        s = raw.split('$', 1)[0].rstrip() if not raw.lstrip().startswith('*') else ''
        if not s.strip():
            continue
        if s.lstrip().startswith('+') and cur is not None:
            cur += ' ' + s.lstrip()[1:]
            continue
        if cur is not None:
            out.append(cur)
        cur = s.strip()
    if cur is not None:
        out.append(cur)
    res = []
    for s in out:
        m = re.match(r'\.inc(?:lude)?\s+"?([^"\s]+)', s, re.I)
        if m:
            inc = os.path.join(os.path.dirname(path), m.group(1))
            if os.path.exists(inc):
                res.extend(lines_of(inc, seen))
            continue
        res.append(s)
    return res


def nodes_and_subckt(line):
    """an X line: (name, nodes, subckt), parameters (k=v) dropped"""
    toks = [t for t in re.sub(r'\s*=\s*', '=', line).split() if '=' not in t]
    return toks[0], toks[1:-1], toks[-1]


def read_bench(bench):
    """(subckts, top, globals): subckts {name: (ports, body lines, holds a .if)}, top [(line, inside a top-level .if)],
    and the .global node names"""
    subckts, top, glob, cur, depth = {}, [], set(), None, 0
    for s in lines_of(bench):
        w = s.split()
        k = w[0].lower()
        if k == '.subckt':
            name = w[1].lower()
            if name in subckts:
                sys.exit('ring2v4l: .SUBCKT %s defined twice (.if blocks are not evaluated)' % name)
            ports = [t.lower() for t in w[2:] if '=' not in t]
            cur = subckts[name] = [ports, [], False]
        elif k == '.ends':
            cur = None
        elif k in ('.if', '.elseif', '.else', '.endif'):
            if cur is not None:
                cur[2] = True
            else:
                depth += {'.if': 1, '.endif': -1}.get(k, 0)
        elif k == '.global':
            glob.update(n.lower() for n in w[1:])
        elif k.startswith('.'):
            continue
        elif cur is not None:
            cur[1].append(s)
        else:
            top.append((s, depth > 0))
    return {n: tuple(v) for n, v in subckts.items()}, top, glob


def npass_of(subckts):
    """a function giving the number of PASS under a subcircuit"""
    count = {}

    def npass(name):
        if name == 'pass':
            return 1
        if name not in count:
            count[name] = 0
            count[name] = sum(npass(nodes_and_subckt(s)[2].lower()) for s in subckts.get(name, ([], []))[1]
                              if s[0] in 'xX')
        return count[name]
    return npass


def pick_ring(subckts, top, inst=''):
    """the ring's instance (name, nodes, subckt): inst, or the top-level instance with the most PASS under it"""
    npass = npass_of(subckts)
    cands = [(nodes_and_subckt(s), inif) for s, inif in top if s[0] in 'xX']
    cands = [(c, inif) for c, inif in cands if c[2].lower() in subckts]
    if inst:
        ring = [c for c in cands if c[0][0].lower() == inst.lower()]
        if not ring:
            sys.exit('ring2v4l: no top-level subcircuit instance %s' % inst)
    else:
        ring = sorted(cands, key=lambda c: -npass(c[0][2].lower()))[:1]
    if not ring:
        sys.exit('ring2v4l: no ring instance found')
    (rname, rnodes, rsub), inif = ring[0]
    if inif:
        sys.exit('ring2v4l: the ring instance %s is inside a .if block, which is not evaluated' % rname)
    return rname, rnodes, rsub


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('bench')
    ap.add_argument('outdir')
    ap.add_argument('--cell', default='pass_r1')
    ap.add_argument('--top', default='ring')
    ap.add_argument('--inst', default='', help='the ring instance (default: the one with the most PASS under it)')
    a = ap.parse_args()

    subckts, top, glob = read_bench(a.bench)
    rname, rnodes, rsub = pick_ring(subckts, top, a.inst)

    passes, others = [], Counter()

    def expand(sub, path, binding):
        ports, body, has_if = subckts[sub]
        if has_if:
            sys.exit('ring2v4l: %s (subcircuit %s) holds a .if block, which is not evaluated: the PASS exported could '
                     'differ from those simulated' % (path, sub))

        def net(n):
            n = n.lower()
            if n in binding:
                return binding[n]
            if n in glob:
                sys.exit('ring2v4l: %s uses the .global node %s: not supported (bring it in through a port)' % (path, n))
            return n if n == '0' else path + '.' + n
        for s in body:
            kind = s[0].lower()
            if kind == 'x':
                iname, nodes, child = nodes_and_subckt(s)
                child = child.lower()
                ipath = path + '.' + iname.lower()
                if child == 'pass':
                    passes.append((ipath, dict(zip(PINS, (net(n) for n in nodes)))))
                elif child in subckts:
                    cports = subckts[child][0]
                    if len(cports) != len(nodes):
                        sys.exit('ring2v4l: %s: %d nodes for %s, which has %d ports' % (ipath, len(nodes), child, len(cports)))
                    expand(child, ipath, dict(zip(cports, (net(n) for n in nodes))))
                else:
                    sys.exit('ring2v4l: %s: subcircuit %s not found' % (ipath, child))
            elif kind == 'c':
                others['c (wire load, not a port)'] += 1
            else:
                sys.exit('ring2v4l: %s holds a device that is not PASS or a capacitor: %s' % (path, s[:80]))

    rports = subckts[rsub.lower()][0]
    expand(rsub.lower(), rname.lower(), dict(zip(rports, (n.lower() for n in rnodes))))
    external = {n.lower() for n in rnodes}

    bodies = {p: Counter(pins[p] for _, pins in passes) for p in ('nsub', 'psub')}
    if any(len(c) != 1 for c in bodies.values()):
        sys.exit('ring2v4l: PASS bodies on more than one net: %s' % bodies)
    body = {p: c.most_common(1)[0][0] for p, c in bodies.items()}
    used = {'nsub', 'psub'}
    nets = {body['nsub']: 'nsub', body['psub']: 'psub'}
    order = []

    def vname(s):
        v = re.sub(r'[^A-Za-z0-9_]', '_', s)
        if not re.match(r'[A-Za-z_]', v):
            v = 'n_' + v
        base, k = v, 1
        while v in used:
            k += 1
            v = '%s_%d' % (base, k)
        used.add(v)
        return v
    for _, pins in passes:
        for p in PINS:
            if pins[p] not in nets:
                nets[pins[p]] = vname(pins[p])
                order.append(pins[p])
    ports = [n for n in order if n in external]
    os.makedirs(a.outdir, exist_ok=True)
    vpath = os.path.join(a.outdir, a.top + '.v')
    iused = set()
    inst = []
    with open(vpath, 'w', newline='\n') as f:
        f.write('// %d PASS of %s (instance %s, %s) as %s (ring2v4l.py)\n'
                % (len(passes), os.path.basename(a.bench), rname, rsub, a.cell))
        f.write('module %s (nsub, psub%s);\n' % (a.top, ''.join(', ' + nets[n] for n in ports)))
        f.write('  inout nsub, psub;\n')
        for n in ports:
            f.write('  inout %s;\n' % nets[n])
        for n in order:
            if n not in external:
                f.write('  wire %s;\n' % nets[n])
        for path, pins in passes:
            iv = 'u_' + re.sub(r'[^A-Za-z0-9_]', '_', path)
            base, k = iv, 1
            while iv in iused:
                k += 1
                iv = '%s_%d' % (base, k)
            iused.add(iv)
            inst.append((iv, path))
            f.write('  %s %s (%s);\n' % (a.cell, iv, ', '.join('.%s(%s)' % (LEF[p], nets[pins[p]]) for p in PINS)))
        f.write('endmodule\n')
    with open(os.path.join(a.outdir, a.top + '_map.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['kind', 'verilog', 'bench'])
        for n, v in nets.items():
            w.writerow(['port' if (n in external or v in ('nsub', 'psub')) else 'net', v, n])
        for iv, p in inst:
            w.writerow(['inst', iv, p])
    print('inside the ring, left out:', ', '.join('%s x%d' % kv for kv in sorted(others.items())))
    print('%s: %d PASS, %d nets, %d ports (+ nsub=%s psub=%s)' % (vpath, len(passes), len(nets), len(ports), body['nsub'], body['psub']))


if __name__ == '__main__':
    main()
