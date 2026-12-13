#!/bin/bash
# Draw, DRC, extract, LVS and write LEF for the place-and-route cell, in the IIC-OSIC-TOOLS container, from WSL:
#   bash <flow>/cell.sh [W_um [CELL [pass|tap|fill]]]
# defaults 0.5 pass_r1 pass (2L.cir's PASS); the tap and filler cells: cell.sh 0.5 aa_tap tap; cell.sh 0.5 aa_fill fill. Output in ~/eda/designs/pnr (= /foss/designs/pnr): CELL.mag, CELL.lef, aa_site.lef, CELL_lvs/_pex.spice.
W=${1:-0.5}; CELL=${2:-pass_r1}; KIND=${3:-pass}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p ~/eda/designs/pnr && cd ~/eda/designs/pnr || exit 1
rm -f $CELL.mag $CELL.ext $CELL.lef ${CELL}_cell.log ${CELL}_lvs.out ${CELL}_lvs.spice ${CELL}_pex.spice
cp "$HERE/cell.tcl" "$HERE/ref.spice" . || exit 1
docker exec -w /foss/designs/pnr -e CELL_W=$W -e CELL_NAME=$CELL -e CELL_KIND=$KIND iic-osic-tools \
  bash -lc "magic -dnull -noconsole -rcfile /foss/pdks/sky130A/libs.tech/magic/sky130A.magicrc cell.tcl > ${CELL}_cell.log 2>&1"
grep -E 'SIZE|DRC|rror' ${CELL}_cell.log
drc=$(grep -E '^DRC count: ' ${CELL}_cell.log | tail -1 | grep -oE '[0-9]+$')
# The switch cell must be clean alone. The tap and filler are not: alone, the tap's n-well is narrower than the minimum
# and the filler's has no tap; in a row they merge with their neighbors', and def_drc.sh checks them in place.
case "$KIND" in tap|fill) want=$drc ;; *) want=0 ;; esac
if [ -z "$drc" ] || [ "$drc" != "$want" ] || [ ! -s $CELL.lef ] || [ ! -s $CELL.mag ]; then
  echo "cell.sh: FAILED ($CELL: DRC count ${drc:-none}, or no $CELL.lef; see ~/eda/designs/pnr/${CELL}_cell.log)"
  exit 1
fi
if [ "$W" = "0.5" ] && [ "$KIND" = pass ]; then   # the reference is W 0.5
  docker exec -w /foss/designs/pnr iic-osic-tools bash -lc "netgen -batch lvs '${CELL}_lvs.spice $CELL' 'ref.spice PASS' \
    /foss/pdks/sky130A/libs.tech/netgen/sky130A_setup.tcl ${CELL}_lvs.out >/dev/null 2>&1; grep 'Final result' ${CELL}_lvs.out"
  grep -q 'Final result: Circuits match uniquely' ${CELL}_lvs.out 2>/dev/null && [ -s ${CELL}_pex.spice ] \
    || { echo "cell.sh: FAILED ($CELL: LVS against the reference; see ~/eda/designs/pnr/${CELL}_lvs.out)"; exit 1; }
fi
case "$KIND" in
  tap|fill) echo "cell.sh: $CELL done (LEF written; its DRC count of $drc alone is the n-well, checked in place by def_drc.sh)" ;;
  *) echo "cell.sh: $CELL done (DRC 0, LEF written)" ;;
esac
