#!/bin/bash
# Place and route a ring with OpenROAD, from WSL:
#   bash <flow>/pnr.sh DESIGN [CELL]
# DESIGN is a folder under ~/eda/designs/pnr holding ring.v (ring2v4l.py); the cell's LEF and the site come from
# ~/eda/designs/pnr (cell.sh: the cell, aa_tap and aa_fill). Log in DESIGN/pnr.log.
# Exits 1 unless the block routed: PNR DONE in the log, the detailed router's last count 0 violations, ring.def and
# ring.spef written. The outputs of an earlier run in DESIGN are removed first.
D=${1:?design folder}; CELL=${2:-pass_r1}
HERE=$(cd "$(dirname "$0")" && pwd)
cd ~/eda/designs/pnr/$D || exit 1
[ -s ring.v ] || { echo "pnr.sh: no ring.v in ~/eda/designs/pnr/$D (ring2v4l.py writes it)"; exit 1; }
for f in ../$CELL.lef ../aa_tap.lef ../aa_fill.lef ../aa_site.lef; do
  [ -s "$f" ] || { echo "pnr.sh: no $f (cell.sh writes the cells)"; exit 1; }
done
rm -f pnr.log ring.def ring.odb ring.spef pnr_route_drc.rpt
cp "$HERE/pnr.tcl" ../$CELL.lef ../aa_tap.lef ../aa_fill.lef ../aa_site.lef . || exit 1
docker exec -w /foss/designs/pnr/$D -e PNR_CELL=$CELL ${PNR_ENV:-} iic-osic-tools bash -lc 'openroad -exit pnr.tcl > pnr.log 2>&1'
rc=$?
grep -E 'PNR DONE|ERROR|Total wire length|Design area|Number of violations|violations' pnr.log 2>/dev/null | tail -15
viol=$(grep -E 'Number of violations = ' pnr.log 2>/dev/null | tail -1 | grep -oE '[0-9]+' | tail -1)
if [ $rc -ne 0 ] || ! grep -q 'PNR DONE' pnr.log 2>/dev/null || [ "$viol" != 0 ] || [ ! -s ring.def ] || [ ! -s ring.spef ]; then
  echo "pnr.sh: FAILED ($D: OpenROAD exit $rc, last violation count ${viol:-none}; see pnr.log)"
  exit 1
fi
echo "pnr.sh: routed ($D: 0 violations; ring.def, ring.spef)"
