# The layout cell for place and route, sky130A, drawn by script in Magic: 2L.cir's PASS (one t-gate: an nFET and a pFET
# in parallel, D to S, gates GT and GC), and the tap and filler cells the rows need. The switch's two contacts are vertical
# li1 strips from the nFET to the pFET, its gates are joined by poly bars to li1 pads below and above the devices, and met1
# is free for routing except the two body rails:
#   y (up): nsub rail | GT pad | nFET | n-well | pFET | GC pad | psub rail
# Rails 0.48 centered on the cell edges, as sky130_fd_sc_hd; rows flip (SYMMETRY X Y): nsub rails meet nsub, wells merge.
# Pin pads sit on met1 tracks (an off-track landing blocks two tracks, and the router shorts around it). The cell is
# tapless: CELL_KIND=tap draws the tap cell (one site; OpenROAD's tapcell puts it in columns) and CELL_KIND=fill the
# filler (one site; filler_placement fills the gaps, which would otherwise break the n-well).
# All dimensions from the rule table (internal units, 0.005 um at magscale 1 2); W is a parameter.
# Run by cell.sh (Magic in the container with the sky130A magicrc). Writes <cell>.mag, .lef, _lvs/_pex.spice, aa_site.lef.

set w_um [expr {[info exists ::env(CELL_W)] ? $::env(CELL_W) : 0.5}]
set cell [expr {[info exists ::env(CELL_NAME)] ? $::env(CELL_NAME) : "pass_r1"}]
set site [expr {[info exists ::env(CELL_SITE)] ? $::env(CELL_SITE) : "aa"}]
set kind [expr {[info exists ::env(CELL_KIND)] ? $::env(CELL_KIND) : "pass"}]   ;# pass | tap | fill
set sw 1   ;# one switch: 2L.cir's PASS

# ---- rule table (internal units = 0.005 um) ----
set U   0.005
set W   [expr {int(round($w_um / $U))}] ;# device width (vertical extent of each diffusion)
set L   30   ;# gate length 0.15
set cE  12   ;# diffusion enclosure of a contact, contact to gate: 0.06
set cW  34   ;# contact (licon, mcon) size 0.17
set dS  54   ;# diffusion spacing 0.27 (difftap.3)
set nwS 68   ;# ndiff to n-well 0.34 (difftap.9)
set nwE 36   ;# n-well enclosure of pdiff and of the ntap 0.18 (difftap.8)
set pcD 38   ;# poly contact to n-diffusion 0.19 (licon.14)
set pcDp 48  ;# poly contact to p-diffusion 0.235 -> 0.24 (licon.9 + psdm.5a)
set liX 16   ;# li extension beyond a contact in one direction 0.08 (li.5)
set pcE 16   ;# poly and li enclosure of a poly contact 0.08 (licon.8a, li.5)
set pEnd 26  ;# poly extension past diffusion 0.13 (poly.8)
set m1E 12   ;# met1 enclosure of mcon, one direction 0.06 (met1.5)
set m1S 28   ;# met1 spacing 0.14 (met1.2)
set liS 34   ;# li spacing 0.17 (li.3)
set tapE 24  ;# tap enclosure of a tap contact, one direction 0.12 (licon.7)
set rail 48  ;# half the rail: 0.48 rails centered on the cell edge (as sky130_fd_sc_hd)
set trk 68   ;# met1 track pitch 0.34: the cell height is a multiple
set sitew 100 ;# site width 0.50

# ---- x: half spacing | T: contact gate contact | spacing | C: contact gate contact | half spacing ----
set xd [expr {$cE + $cW + $cE + $L + $cE + $cW + $cE}]           ;# diffusion length 0.73
set x0T [expr {$dS / 2}];             set x1T [expr {$x0T + $xd}]
set x0C [expr {$x1T + $dS}];          set x1C [expr {$x0C + $xd}]
if {$sw == 1} { set x0C $x0T; set x1C $x1T }                      ;# PASS: the T switch only
set Wc  [expr {$x1C + $dS / 2}]
set Wc  [expr {(($Wc + $sitew - 1) / $sitew) * $sitew}]          ;# whole sites
# columns (contact x0) and gates, per switch
proc cols {x0} { upvar cE cE cW cW L L
    set a [expr {$x0 + $cE}]; set g [expr {$a + $cW + $cE}]; set b [expr {$g + $L + $cE}]
    return [list $a $g $b] }
lassign [cols $x0T] xCT xgT xdT
lassign [cols $x0C] xCC xgC xdC

# ---- y: pin pads on met1 tracks (an off-track landing blocks two tracks, and the router shorts around it) ----
set lh 23    ;# half height of the router's li1-met1 via landing (L1M1_PR: met1 0.29 x 0.23)
set ytap [expr {$cW / 2 + $cE}]                    ;# ptap top: taps are centered on the cell edge, under the rail
proc ontrack {y} { upvar trk trk; return [expr {$trk/2 + (($y - $trk/2 + $trk - 1) / $trk) * $trk}] }
set cGT  [ontrack [expr {$rail + $m1S + $lh}]]
set ylt0 [expr {$cGT - $cW/2}];   set ylt1 [expr {$ylt0 + $cW}]
set yn0  [expr {max($ylt1 + $pcD, $ylt1 + $liS - $cE + $liX)}];   set yn1 [expr {$yn0 + $W}]
set ynw  [expr {$yn1 + $nwS}]
set yp0  [expr {$ynw + $nwE}];    set yp1 [expr {$yp0 + $W}]
set cGC  [ontrack [expr {max($yp1 + $pcDp + $cW/2, $yp1 - $cE + $liX + $liS + $cW/2)}]]
set ylc0 [expr {$cGC - $cW/2}];   set ylc1 [expr {$ylc0 + $cW}]
set H    [expr {$cGC + $lh + $m1S + $rail}]
set H    [expr {(($H + $trk - 1) / $trk) * $trk}]

load $cell -silent
edit
units internal
snap internal
proc bx {x0 y0 x1 y1} { box values $x0 $y0 $x1 $y1 }
proc pt {layer x0 y0 x1 y1} { bx $x0 $y0 $x1 $y1; paint $layer }

if {$kind eq "pass"} {
# diffusions and their contacts
foreach {x0 x1} [lrange [list $x0T $x1T $x0C $x1C] 0 [expr {2 * $sw - 1}]] {
    pt ndiff $x0 $yn0 $x1 $yn1
    pt pdiff $x0 $yp0 $x1 $yp1
}
foreach xa [lrange [list $xCT $xdT $xCC $xdC] 0 [expr {2 * $sw - 1}]] {
    set xb [expr {$xa + $cW}]
    pt ndiffc $xa [expr {$yn0 + $cE}] $xb [expr {$yn1 - $cE}]
    pt pdiffc $xa [expr {$yp0 + $cE}] $xb [expr {$yp1 - $cE}]
    pt locali $xa [expr {$yn0 + $cE - $liX}] $xb [expr {$yp1 - $cE + $liX}]   ;# the strip: nFET to pFET
}
# gates: stripes, bars, pads (pad centered on the switch)
set xm [expr {$Wc / 2}]
set xp0 [expr {$xm - $cW/2 - $pcE}]; set xp1 [expr {$xm + $cW/2 + $pcE}]
foreach {yc0 yc1 ys0 ys1} [list $ylt0 $ylt1 [expr {$ylt0 - $pcE}] [expr {$yn1 + $pEnd}] \
                                 $ylc0 $ylc1 [expr {$yp0 - $pEnd}] [expr {$ylc1 + $pcE}]] {
    pt poly $xp0 [expr {$yc0 - $pcE}] $xp1 [expr {$yc1 + $pcE}]
    pt poly $xgT [expr {$yc0 - $pcE}] [expr {$xgC + $L}] [expr {$yc1 + $pcE}]   ;# bar
    pt poly $xgT $ys0 [expr {$xgT + $L}] $ys1
    pt polycont [expr {$xm - $cW/2}] $yc0 [expr {$xm + $cW/2}] $yc1
    pt locali $xp0 $yc0 $xp1 $yc1
}
}
if {$kind ne "pass"} { set Wc $sitew }
# rails: met1, 0.48, centered on the cell edges
foreach yr [list 0 $H] { pt metal1 0 [expr {$yr - $rail}] $Wc [expr {$yr + $rail}] }
if {$kind eq "tap"} {
    # ptap low in the p-well, ntap high in the n-well, each joined by li1 and an mcon to its rail; the mcon is centered on the
    # cell edge, so tap columns in flipped rows share it (mcons inside the cell came 0.08 apart, mcon.2 asks 0.19)
    set xa [expr {($Wc - $cW) / 2}]; set xb [expr {$xa + $cW}]
    foreach {tap tapc yc0 ym0} [list psd psc [expr {$rail + $cE}] [expr {-$cW / 2}]                                      nsd nsc [expr {$H - $rail - $cE - $cW}] [expr {$H - $cW / 2}]] {
        set yc1 [expr {$yc0 + $cW}]; set ym1 [expr {$ym0 + $cW}]
        pt $tap [expr {$xa - $cE}] [expr {$yc0 - $tapE}] [expr {$xb + $cE}] [expr {$yc1 + $tapE}]
        pt $tapc $xa $yc0 $xb $yc1
        pt locali $xa [expr {min($yc0 - $liX, $ym0)}] $xb [expr {max($yc1 + $liX, $ym1)}]
        pt viali $xa $ym0 $xb $ym1
    }
}
# wells: past the left and right edges and past the rails (they merge with the neighbors')
set nwo [expr {$kind eq "tap" ? $nwE - (($Wc - $cW) / 2 - $cE) : $nwE - $dS/2}]   ;# overhang: the tap cell's n-well encloses its ntap by 0.18
pt nwell [expr {-$nwo}] $ynw [expr {$Wc + $nwo}] [expr {$H + $nwE + 2}]
pt pwell [expr {-$nwE + $dS/2}] [expr {-$nwE - 2}] [expr {$Wc + $nwE - $dS/2}] $ynw

# pins (port order as in 2L.cir's .SUBCKT)
set ymid [expr {($yn1 + $yp0) / 2}]
if {$kind eq "pass"} {
set pins [list \
    D    locali [expr {$xCT + $cW/2}] $ymid signal \
    GT   locali $xm [expr {($ylt0 + $ylt1)/2}] signal \
    GC   locali $xm [expr {($ylc0 + $ylc1)/2}] signal \
    S    locali [expr {$xdT + $cW/2}] $ymid signal \
    nsub metal1 $xm [expr {$rail / 2}] ground \
    psub metal1 $xm [expr {$H - $rail / 2}] power ]
} else {
set xm [expr {$Wc / 2}]
set pins [list nsub metal1 $xm [expr {$rail / 2}] ground psub metal1 $xm [expr {$H - $rail / 2}] power]
}
set i 0
foreach {name layer x y use} $pins {
    incr i
    bx $x $y $x $y
    label $name c $layer
    port make $i
    port use $use
    port class inout
}
# the wells carry the body nets too (tapless cell: the taps that join them to the rails are in the tap cell), so the
# cell's extraction and LVS see each body as its port, as the hd library's VNB/VPB
foreach {name layer y} [list nsub pwell [expr {-$nwE}] psub nwell [expr {$H + $nwE}]] {
    bx [expr {$Wc / 2}] $y [expr {$Wc / 2}] $y
    label $name c $layer
    port make [expr {$name eq "nsub" ? $i - 1 : $i}]
}
property FIXED_BBOX "0 0 $Wc $H"
property LEFclass [dict get {pass CORE tap {CORE WELLTAP} fill {CORE SPACER}} $kind]
property LEFsite $site
property LEFsymmetry "X Y"

select top cell
puts "SIZE(um) [expr {$Wc * $U}] x [expr {$H * $U}]  W(um) $w_um  GT at [expr {$cGT*$U}] GC at [expr {$cGC*$U}]"
drc check
drc catchup
puts "DRC count: [drc list count total]"
foreach {why boxes} [drc listall why] { puts "DRC [llength $boxes] : $why : [lrange $boxes 0 2]" }
writeall force $cell
lef write $cell
extract all
ext2spice lvs
ext2spice -o ${cell}_lvs.spice
ext2spice cthresh 0
ext2spice -o ${cell}_pex.spice
# the site, for OpenROAD
set f [open ${site}_site.lef w]
puts $f "VERSION 5.7 ;\nSITE $site\n  SYMMETRY Y ;\n  CLASS CORE ;\n  SIZE [format %.2f [expr {$sitew * $U}]] BY [format %.2f [expr {$H * $U}]] ;\nEND $site\nEND LIBRARY"
close $f
quit -noprompt
