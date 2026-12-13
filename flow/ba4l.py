"""Back-annotate a 4LAL ring bench with its layout: the extracted PASS cell and the routed wire.

    python ba4l.py RUNDIR BENCH.cir PEX.spice OUTDIR [--spef RING.spef --map RING_map.csv] [--inst X9] [--tag T]

RUNDIR holds the bench and the files it includes (as a run folder does). Everything in it is copied to OUTDIR, and the
copies are changed three ways:
  1. the wire-load model is taken out: every capacitor in a subcircuit the ring uses (PHAS2's 4 fF, the gates' own) is
     commented out, since the routed wire replaces it (the wire-load model). A subcircuit the ring uses that is also used
     outside the ring is refused, as its capacitors could not be removed from the ring alone;
  2. 2L.cir's PASS is replaced by the extracted cell (PEX.spice: Magic's ext2spice with cthresh 0, as cell.sh writes
     <cell>_pex.spice): its devices, converted to SI units, and its capacitors (cellsub.py --mode x);
  3. with --spef and --map (ring2v4l.py's map), the routed wire's capacitances, lumped per net to ground and per pair of
     nets coupled (spef2cap.py's reading), go in OUTDIR/<bench><tag>_route.cir, which the bench copy includes.
Without --spef the copy is the layout's cells without wire, the comparison case. Writes OUTDIR/<bench><tag>.cir.
The ring is chosen as ring2v4l.py chooses it (--inst, the same option, or the instance with the most PASS); with --map,
the map's instances must lie in it. Refused: a PEX file with no devices, and a SPEF that lacks any of the map's nets
(but the body nets nsub and psub, which have no routed wire of their own), as from an incomplete run.
Standalone: Python's standard library and the scripts beside this one.
"""
import argparse
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cellsub     # noqa: E402
import ring2v4l    # noqa: E402
import spef2cap    # noqa: E402


def ring_subckts(bench, inst=''):
    """the ring (name, nodes, subckt), the subcircuits it uses above PASS, and those of them also used outside it"""
    subckts, top, _ = ring2v4l.read_bench(bench)
    kids = {n: [ring2v4l.nodes_and_subckt(s)[2].lower() for s in v[1] if s[0] in 'xX'] for n, v in subckts.items()}

    def reach(n, seen):
        if n in seen or n not in subckts:
            return seen
        seen.add(n)
        for c in kids[n]:
            reach(c, seen)
        return seen
    ring = ring2v4l.pick_ring(subckts, top, inst)
    inside = reach(ring[2].lower(), set()) - reach('pass', set())   # above PASS: PASS and its devices are not edited
    outside = set()
    for s, _ in top:
        if s[0] in 'xX':
            t = ring2v4l.nodes_and_subckt(s)
            if t[0].lower() != ring[0].lower():
                reach(t[2].lower(), outside)
    return ring, inside, inside & outside


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rundir')
    ap.add_argument('bench')
    ap.add_argument('pex')
    ap.add_argument('outdir')
    ap.add_argument('--spef')
    ap.add_argument('--map')
    ap.add_argument('--inst', default='', help='the ring instance, as given to ring2v4l.py (default: the one with the '
                    'most PASS under it)')
    ap.add_argument('--tag', default='_ba')
    ap.add_argument('--cell', default='PASS', help="the subcircuit replaced by the extracted cell (2L.cir's PASS)")
    a = ap.parse_args()
    if bool(a.spef) != bool(a.map):
        sys.exit('ba4l: --spef and --map go together')
    bench = os.path.join(a.rundir, a.bench)
    ring, inside, shared = ring_subckts(bench, a.inst)
    if shared:
        sys.exit('ba4l: used inside and outside the ring: %s' % ', '.join(sorted(shared)))
    vmap = None
    if a.map:
        import csv
        rows = list(csv.DictReader(open(a.map)))
        vmap = {r['verilog']: r['bench'] for r in rows if r['kind'] in ('port', 'net')}
        prefix = ring[0].lower() + '.'
        insts = [r['bench'] for r in rows if r['kind'] == 'inst']
        if not insts or any(not p.startswith(prefix) for p in insts):
            sys.exit('ba4l: the map %s is not of the ring %s chosen here (give ring2v4l.py\'s --inst)' % (a.map, ring[0]))
    ports, devs, caps = cellsub.read_pex(a.pex)
    if not ports or not devs:
        sys.exit('ba4l: %s holds no extracted cell (no .subckt or no devices)' % a.pex)
    os.makedirs(os.path.join(a.outdir, 'gp', '4LAL'), exist_ok=True)    # the bench's output folder (prepare4l.py)
    for f in os.listdir(a.rundir):
        p = os.path.join(a.rundir, f)
        if os.path.isfile(p) and os.path.splitext(f)[1].lower() in ('.cir', '.spice', '.lib', '.inc'):
            shutil.copy(p, os.path.join(a.outdir, f))
    # 1. the wire-load model out
    removed = 0
    for f in os.listdir(a.outdir):
        p = os.path.join(a.outdir, f)
        if not f.lower().endswith('.cir'):
            continue
        t = open(p, newline='').read()
        eol = '\r\n' if '\r\n' in t else '\n'
        L = t.split(eol)
        cur, n = None, 0
        for i, l in enumerate(L):
            w = l.split()
            if not w:
                continue
            if w[0].lower() == '.subckt':
                cur = w[1].lower()
            elif w[0].lower() == '.ends':
                cur = None
            elif cur in inside and w[0][0] in 'cC':
                L[i] = '* ba4l.py, wire load removed: ' + l
                n += 1
        if n:
            open(p, 'w', newline='').write(eol.join(L))
            removed += n
    # 2. the extracted cell in place of PASS
    p2l = os.path.join(a.outdir, '2L.cir')
    for n1, n2, _ in caps:
        for n in (n1, n2):
            if n not in ports and n != '0':
                sys.exit('ba4l: the cell has a capacitor on an internal net, %s' % n)
    src = open(p2l, newline='').read()
    eol = '\r\n' if '\r\n' in src else '\n'
    text = src.split(eol)
    i0 = next(i for i, l in enumerate(text) if re.match(r'\.SUBCKT\s+%s\s' % a.cell, l, re.I))
    i1 = next(i for i in range(i0, len(text)) if re.match(r'\.ENDS', text[i], re.I))
    head = [p for p in text[i0].split('$')[0].split()[2:] if '=' not in p]
    if [p.lower() for p in head] != [p.lower() for p in ports]:
        sys.exit('ba4l: port order differs: 2L.cir %s, layout %s' % (head, ports))
    text = text[:i0 + 1] + cellsub.body(a.cell, ports, devs, caps, 'x', text[i0 + 1:i1]) + text[i1:]
    open(p2l, 'w', newline='').write(eol.join(text))
    # 3. the routed wire
    root, ext = os.path.splitext(a.bench)
    bt = open(os.path.join(a.outdir, a.bench), newline='').read()
    beol = '\r\n' if '\r\n' in bt else '\n'
    lines = bt.split(beol)
    note = 'no routed wire'
    if a.spef:
        ground, pairs = spef2cap.read_spef(a.spef)
        miss = sorted({n for n in ground if n not in vmap} | {n for k in pairs for n in k if n not in vmap})
        if miss:
            sys.exit('ba4l: SPEF nets not in the map: %s' % ', '.join(miss[:10]))
        lack = sorted(n for n in vmap if n not in ground and n not in ('nsub', 'psub'))
        if lack:
            sys.exit('ba4l: %d of the map\'s %d nets are not in the SPEF (an incomplete routing or extraction?): %s'
                     % (len(lack), len(vmap), ', '.join(lack[:5])))
        rname = '%s%s_route.cir' % (root, a.tag)
        k = 0
        with open(os.path.join(a.outdir, rname), 'w', newline='\r\n') as f:
            f.write('* routed-wire capacitances from %s (ba4l.py): per net to ground, per pair coupled\n' % os.path.basename(a.spef))
            for net, v in sorted(ground.items()):
                f.write('CRG%d %s 0 %.4g\n' % (k, vmap[net], v)); k += 1
            for (x, y), v in sorted(pairs.items()):
                f.write('CRC%d %s %s %.4g\n' % (k, vmap[x], vmap[y], v)); k += 1
        j = max(i for i, l in enumerate(lines) if re.match(r'\.inc\s+\S*4L\.cir\s*$', l, re.I))
        lines.insert(j + 1, '.inc %s   $ ba4l.py: the routed wire' % rname)
        note = '%d capacitors of routed wire: to ground %.1f fF over %d nets, coupled %.1f fF over %d pairs' % (
            k, sum(ground.values()) * 1e15, len(ground), sum(pairs.values()) * 1e15, len(pairs))
    ob = os.path.join(a.outdir, root + a.tag + ext)
    open(ob, 'w', newline='').write(beol.join(lines))
    print('ring %s (%s): %d subcircuits; %d wire-load capacitors removed; %s replaced by the extracted cell (%d devices, '
          '%d capacitors); %s' % (ring[0], ring[2], len(inside), removed, a.cell, len(devs), len(caps), note))
    print(ob)


if __name__ == '__main__':
    main()
