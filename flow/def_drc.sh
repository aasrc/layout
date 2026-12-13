#!/bin/bash
# Full Magic DRC, extraction and netgen LVS of a routed block, from WSL: bash .../def_drc.sh DESIGN [CELL]
# Exits 1 unless DRC finds 0 errors and LVS matches uniquely, with port errors on the body nets only (nsub and psub have
# no pin labels in the extracted block). The outputs of an earlier run in DESIGN are removed first.
D=${1:?design folder}; CELL=${2:-pass_r1}
HERE=$(cd "$(dirname "$0")" && pwd)
cd ~/eda/designs/pnr/$D || exit 1
for f in ring.def ring.v ../$CELL.mag ../aa_tap.mag ../aa_fill.mag; do
  [ -s "$f" ] || { echo "def_drc.sh: no $f in ~/eda/designs/pnr/$D (pnr.sh and cell.sh write them)"; exit 1; }
done
rm -f def_drc.log lvs_block.log ring_lvs.out ring_lvs.spice ring_pex.spice ring.mag ring.ext
cp "$HERE/def_drc.tcl" "$HERE/lvs_block.tcl" "$HERE/ref.spice" . || exit 1
docker exec -w /foss/designs/pnr/$D -e PNR_CELL=$CELL iic-osic-tools \
  bash -lc 'magic -dnull -noconsole -rcfile /foss/pdks/sky130A/libs.tech/magic/sky130A.magicrc def_drc.tcl > def_drc.log 2>&1'
grep -E '^DRC' def_drc.log 2>/dev/null | head -30
docker exec -w /foss/designs/pnr/$D -e PNR_CELL=$CELL iic-osic-tools bash -lc 'netgen -batch source lvs_block.tcl > lvs_block.log 2>&1'
grep -E 'Final result|Netlists do not match|Netlists match|Cell pin lists' ring_lvs.out 2>/dev/null | head -5
drc=$(grep -E '^DRC count: ' def_drc.log 2>/dev/null | tail -1 | grep -oE '[0-9]+$')
# a pin error names the body net in its other column: 'nsub_uq0 |(no matching pin)' or '(no pin, node is VSUBS) |nsub'
pins=$(grep -E '\(no matching pin\)|\(no pin' ring_lvs.out 2>/dev/null \
  | grep -vE '(^|\|) *(nsub|psub)(_uq[0-9]+)? *(\||$)' | wc -l)
lvs=$(grep -E 'Netlists (do not )?match' ring_lvs.out 2>/dev/null | tail -1)   # the last verdict is the top level's
if [ "$drc" != 0 ] || [ ! -s ring_lvs.spice ] || grep -q 'Netlists do not match' ring_lvs.out \
   || [ "${lvs#Netlists match uniquely}" = "$lvs" ] || [ "$pins" != 0 ]; then
  echo "def_drc.sh: FAILED ($D: DRC count ${drc:-none}; LVS '${lvs:-none}', $pins other pin errors; see def_drc.log, ring_lvs.out)"
  exit 1
fi
echo "def_drc.sh: DRC 0; LVS match (devices and nets one to one; port errors on the body nets nsub and psub only)"
