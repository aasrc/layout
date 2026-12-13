"""A run folder for a 4LAL ring bench: the bench and every file it may include, side by side.

    python prepare4l.py FOURLAL BENCH OUTDIR [--klu]

FOURLAL is a clone of aasrc/4LAL. BENCH is a ring's name there (W4_TI74181_K5: benchmarks/W4_TI74181_K5/W4_TI74181_K5.cir)
or a path to a bench file. OUTDIR receives the bench, the deck framework (common/: aa.cir, aaend.cir, 2L.cir, the model
cards), the 4LAL libraries (lib/*.cir) and th.cir (common/th.cir if there is one, else th_template.cir), as the 4LAL
repository's own run folders hold them; ngspice and the scripts here find the included files beside the bench.
The copies are set up for a batch run, as 4LAL's runner (tools/tree4l.py) sets up its own: the bench's gnuplot commands
are commented out (a batch run has no screen, and a plot window can hold ngspice open), and th.cir writes the bench's
output in OUTDIR/gp. --klu puts `.options klu` on the bench's second line: ngspice's KLU solver, much faster on a ring.
ba4l.py's copies keep all three.
"""
import argparse
import glob
import os
import re
import shutil
import sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('fourlal')
    ap.add_argument('bench')
    ap.add_argument('outdir')
    ap.add_argument('--klu', action='store_true', help='.options klu on the bench\'s second line')
    a = ap.parse_args()
    root, bench, out = a.fourlal, a.bench, a.outdir
    if not os.path.isfile(bench):
        bench = os.path.join(root, 'benchmarks', bench, bench + '.cir')
    if not os.path.isfile(bench):
        sys.exit('prepare4l: no bench %s' % bench)
    os.makedirs(os.path.join(out, 'gp', '4LAL'), exist_ok=True)     # aa.cir's dir4lal, where a bench's plots go
    files = glob.glob(os.path.join(root, 'common', '*.cir')) + glob.glob(os.path.join(root, 'common', '*.spice')) \
        + glob.glob(os.path.join(root, 'lib', '*.cir'))
    if not files:
        sys.exit('prepare4l: %s holds no common/*.cir or lib/*.cir: give a clone of aasrc/4LAL' % root)
    for f in files:
        if os.path.basename(f) not in ('th_template.cir', 'th.cir'):
            shutil.copy(f, out)
    th = os.path.join(root, 'common', 'th.cir')
    s = open(th if os.path.isfile(th) else os.path.join(root, 'common', 'th_template.cir'), newline='').read()
    s = re.sub(r'setcs dir = "[^"]*"', 'setcs dir = "gp"', s)
    open(os.path.join(out, 'th.cir'), 'w', newline='').write(s)
    s = open(bench, newline='').read()
    eol = '\r\n' if '\r\n' in s else '\n'
    lines, off, ngp = [], False, 0
    for ln in s.split(eol):
        if re.match(r'\s*gnuplot\s', ln, re.I):
            off = True
            ngp += 1
            lines.append('* ' + ln)
        elif off and ln.startswith('+'):
            lines.append('* ' + ln)
        else:
            off = False
            lines.append(ln)
    if a.klu and not any(re.match(r'\s*\.options\s.*\bklu\b', ln, re.I) for ln in lines):
        lines.insert(1, '.options klu   $ prepare4l.py --klu')
    open(os.path.join(out, os.path.basename(bench)), 'w', newline='').write(eol.join(lines))
    print('%s: %s (%d gnuplot commented out%s) and %d files' % (out, os.path.basename(bench), ngp,
                                                                 ', KLU' if a.klu else '', len(files)))


if __name__ == '__main__':
    main()
