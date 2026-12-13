#!/bin/bash
# Run an ngspice bench in the iic-osic-tools container (ngspice 47, with KLU), from WSL or Linux:
#   bash sim.sh DIR BENCH.cir
# DIR is a run folder (prepare4l.py, ba4l.py) inside ~/eda/designs, which the container sees as /foss/designs. The log
# goes to DIR/<bench>.log. Prints the bench's checks (UNITTEST), its energy (UTENERGY: Ecy is the energy of one period of
# the bench, which holds two power-clock cycles) and that energy per power-clock cycle. Exits 1 unless the bench reports
# SIM COMPLETE and 0 failures.
DIR=$(cd "${1:?run folder}" && pwd) || exit 1
B=${2:?bench}
BASE=$(cd ~/eda/designs && pwd) || exit 1
case "$DIR/" in
  "$BASE"/*) ;;
  *) echo "sim.sh: $DIR is not inside ~/eda/designs, which the container sees"; exit 1 ;;
esac
[ -s "$DIR/$B" ] || { echo "sim.sh: no $DIR/$B"; exit 1; }
LOG=${B%.cir}.log
rm -f "$DIR/$LOG"
docker exec -w "/foss/designs${DIR#$BASE}" iic-osic-tools bash -lc "ngspice -b '$B' > '$LOG' 2>&1" > /dev/null
N=$(basename "$DIR")
{ grep -E 'UNITTEST|UTENERGY|SIM (COMPLETE|ABORTED)' "$DIR/$LOG"
  awk '/^UTENERGY/ {printf "energy per power-clock cycle: %.4g pJ (Ecy / 2)\n", $NF * 1e12 / 2}' "$DIR/$LOG"; } | sed "s|^|$N: |"
if ! grep -q '^SIM COMPLETE' "$DIR/$LOG" || ! grep -qE '^UNITTEST .* 0 failures' "$DIR/$LOG"; then
  echo "$N: sim.sh: FAILED (see $DIR/$LOG)"
  exit 1
fi
