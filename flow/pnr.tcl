# Place and route a ring of PASS cells with OpenROAD, sky130 hd tech LEF, our site and cell.
# Run by pnr.sh in a design folder holding ring.v, aa_site.lef and <cell>.lef. Environment: PNR_CELL (pass_r1),
# PNR_UTIL (core utilization, percent, default 50), PNR_TOP (met5: highest routing layer), PNR_ITERS, PNR_PAD (empty sites
# left of each cell, for pin access; default 0), PNR_DENS (placement density; default PNR_UTIL/100 + 0.1),
# PNR_ADJ1 and PNR_ADJ2 (global-routing capacity reduction on met1 and met2, the pin-access layers; defaults 0.7, 0.4).
# Writes ring.odb, ring.def, ring.spef (OpenRCX, sky130A nominal), and reports in pnr_*.rpt.
set cell [expr {[info exists ::env(PNR_CELL)] ? $::env(PNR_CELL) : "pass_r1"}]
set util [expr {[info exists ::env(PNR_UTIL)] ? $::env(PNR_UTIL) : 50}]
set top  [expr {[info exists ::env(PNR_TOP)]  ? $::env(PNR_TOP)  : "met5"}]
set iters [expr {[info exists ::env(PNR_ITERS)] ? $::env(PNR_ITERS) : 64}]   ;# detailed-route iterations (64: the default)
set pdk /foss/pdks/sky130A
set rcx [lindex [glob $pdk/libs.tech/*/rules.openrcx.sky130A.nom.calibre] 0]

read_lef $pdk/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef
read_lef aa_site.lef
read_lef $cell.lef
read_lef aa_tap.lef
read_lef aa_fill.lef
read_verilog ring.v
link_design ring

initialize_floorplan -utilization $util -aspect_ratio 1 -core_space 4 -site aa
make_tracks
# well taps in columns (the cells are tapless; sky130 latch-up: a tap within about 15 um)
tapcell -distance 13 -tapcell_master aa_tap
place_pins -hor_layers met3 -ver_layers met2

# body rails: nsub (ground side, the p-substrate) and psub (power side, the n-well), met1 rails along the rows
add_global_connection -net nsub -pin_pattern {^nsub$} -ground
add_global_connection -net psub -pin_pattern {^psub$} -power
global_connect
set_voltage_domain -power psub -ground nsub
define_pdn_grid -name core
add_pdn_stripe -grid core -layer met1 -width 0.48 -followpins
add_pdn_stripe -grid core -layer met4 -width 1.6 -pitch 30 -offset 10
add_pdn_connect -grid core -layers {met1 met4}
pdngen

set pad  [expr {[info exists ::env(PNR_PAD)]  ? $::env(PNR_PAD)  : 0}]
set dens [expr {[info exists ::env(PNR_DENS)] ? $::env(PNR_DENS) : $util / 100.0 + 0.1}]
if {$pad > 0} { set_placement_padding -masters $cell -left $pad }
global_placement -density $dens
detailed_placement
# fillers in the gaps, so the wells and rails stay continuous along each row
filler_placement aa_fill
check_placement -verbose
report_design_area

set_routing_layers -signal met1-$top
# met1 and met2 are mostly pin access over these cells: tell the global router so, or detailed routing shorts on met1
set_global_routing_layer_adjustment met1 [expr {[info exists ::env(PNR_ADJ1)] ? $::env(PNR_ADJ1) : 0.7}]
set_global_routing_layer_adjustment met2 [expr {[info exists ::env(PNR_ADJ2)] ? $::env(PNR_ADJ2) : 0.4}]
global_route -verbose
detailed_route -output_drc pnr_route_drc.rpt -verbose 1 -droute_end_iter $iters
report_wire_length -net * -summary
write_db ring.odb
write_def ring.def

define_process_corner -ext_model_index 0 nom
extract_parasitics -ext_model_file $rcx -lef_res -cc_model 12 -context_depth 5
write_spef ring.spef
puts "PNR DONE"
exit
