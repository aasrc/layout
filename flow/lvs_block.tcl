# netgen: the routed block's extraction (def_drc.tcl) against the Verilog netlist (ring2v4l.py) of 2L.cir's PASS.
# Run in the design folder by def_drc.sh. Tap and filler cells have no devices, so netgen flattens them away.
set cell [expr {[info exists ::env(PNR_CELL)] ? $::env(PNR_CELL) : "pass_r1"}]
set c1 [readnet spice ring_lvs.spice]
# the reference: 2L.cir's PASS in sky130 devices (ref.spice), under the cell's name
set f [open ref.spice]; set t [read $f]; close $f
set ref PASS
set pat {\m}; append pat $ref {\M}
set f [open ref_cell.spice w]; puts $f [regsub -all -nocase $pat $t $cell]; close $f
set c2 [readnet spice ref_cell.spice]
readnet verilog ring.v $c2
lvs "$c1 ring" "$c2 ring" /foss/pdks/sky130A/libs.tech/netgen/sky130A_setup.tcl ring_lvs.out
