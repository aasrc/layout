# Magic: read a routed block (DEF from pnr.tcl) with the real cell layouts, run full sky130 DRC, extract.
# Run in the design folder by def_drc.sh; the cells' .mag files are one folder up. Writes ring.mag, ring_lvs.spice, ring_pex.spice.
set cell [expr {[info exists ::env(PNR_CELL)] ? $::env(PNR_CELL) : "pass_r1"}]
addpath ..
lef read /foss/pdks/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef
load $cell
def read ring.def
load ring
select top cell
expand
drc euclidean on
drc style drc(full)
drc check
drc catchup
puts "DRC count: [drc list count total]"
set n 0
foreach {why boxes} [drc listall why] { puts "DRC [llength $boxes] : $why : [lrange $boxes 0 1]"; incr n }
writeall force
extract all
ext2spice lvs
ext2spice -o ring_lvs.spice
ext2spice cthresh 0
ext2spice -o ring_pex.spice
quit -noprompt
