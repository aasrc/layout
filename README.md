# aasrc/layout

This repository describes the physical layout of 4LAL adiabatic circuits for fabrication in SkyWater's SKY130 process
<a id="cite-sky130-a" href="#ref-sky130">[SKY130]</a>. The layout process uses Python programs in this repository and
open-source tools. This repository also describes how the routed circuit is then simulated in ngspice: the circuit's own
bench, with the extracted layout cell in place of every t-gate and the routed wire's capacitances added.

In adiabatic logic, the energy a gate dissipates grows with the capacitance it charges, so the wire between gates is a
large part of the energy, and a schematic simulation can only estimate it. The benches of
[aasrc/4LAL](https://github.com/aasrc/4LAL) use a wire-load model, fixed capacitors standing in for the wire. This
repository replaces the estimate with a layout: every t-gate placed as a layout cell, every net routed in metal, and the
routed wire's capacitance put back into the same bench, which then runs the same checks. On the two rings below, the
routed wire raises the energy per clock cycle 5.3x and 6.5x over the cells alone, and 4.5x and 4.4x over the wire-load
model.

The layout process is generally agnostic to the circuit family, but the demonstration circuits are 4LAL, which is
quad-rail 2LAL (Frank <a id="cite-anantharam-04-a" href="#ref-anantharam-04">[Anantharam-04]</a>,
<a id="cite-zulehner-19-a" href="#ref-zulehner-19">[Zulehner-19]</a>, unnamed there) with or without bolt-on gate
circuits: every signal on four rails, built of t-gates (an nFET and a pFET in parallel) and driven by four-phase power
clocks. Its circuits, cell library and simulation benches are in [aasrc/4LAL](https://github.com/aasrc/4LAL). This
repository takes a ring from there (a benchmark circuit synthesized as a ring of clocked stages, with its ngspice bench),
gives it a layout, checks the layout, and simulates it. See [Circuits that are not rings, and other
families](#circuits-that-are-not-rings-and-other-families) for other circuits.

This repository holds version 1 of place and route (P&R) for adiabatic logic. It places and routes one type of circuit
element, the t-gate (with the well-tap and filler cells the rows need). CMOS P&R, in contrast, works from a library of
hundreds of cell types (AND, OR and NOT gates, registers and more). With one element, every node between two t-gates is
a routed net with its own pins, so the wire and the routing congestion are larger than a richer library would give.
Later versions may add cells tailored to adiabatic logic, such as optimized layouts of two or more t-gates in series,
and clock-generator modules. Version 1 also routes the four power clocks, which play the part of CMOS's power and
ground, as ordinary signal nets; future versions may route them as a grid, on reserved layers or shielded, and may
handle other numbers of clocks. Finally, version 1 models the routed wire's capacitance but not its resistance, and
does not consider coupling between nets while routing: a layout can pass DRC and LVS and still fail in simulation, as
one of our congested designs did (see [If a circuit does not route](#if-a-circuit-does-not-route)).

## How the flow works

The flow has five stages. Python programs prepare the circuit for the layout tools (stages 1-2) and prepare the layout
tools' output for simulation (stage 5); the layout tools do the rest (stages 3-4). The tools are OpenROAD
<a id="cite-openroad-a" href="#ref-openroad">[OpenROAD]</a> (placement, routing and extraction of the routed wire),
Magic <a id="cite-magic-a" href="#ref-magic">[Magic]</a> (cell layout, design-rule check (DRC) and extraction) and netgen
<a id="cite-netgen-a" href="#ref-netgen">[netgen]</a> (layout versus schematic (LVS)), all in the IIC-OSIC-TOOLS
container <a id="cite-iic-a" href="#ref-iic">[IIC-OSIC-TOOLS]</a>, and ngspice
<a id="cite-ngspice-a" href="#ref-ngspice">[ngspice]</a>.

```mermaid
flowchart TD
    A["aasrc/4LAL ring bench<br/>(.cir and its includes)"] --> P[prepare4l.py]
    P --> R["run folder"]
    R --> V[ring2v4l.py]
    V --> RV["ring.v (PASS instances)<br/>ring_map.csv (names)"]
    C["cell.sh, cell.tcl (Magic, once)"] --> CL["PASS, tap, filler:<br/>.mag, .lef, extracted PASS"]
    RV --> O["pnr.sh, pnr.tcl (OpenROAD)"]
    CL --> O
    O --> D["ring.def (layout), ring.spef (wire capacitance)"]
    D --> M["def_drc.sh (Magic DRC and extraction, netgen LVS)"]
    D --> B["ba4l.py (with cellsub.py, spef2cap.py)"]
    R --> B
    CL --> B
    B --> S["bench copies: cells without wire; routed"]
    S --> N["sim.sh (ngspice)"]
    D --> G["def2png.py (pictures)"]
```

1. **The layout cell** (once). `cell.sh` runs `cell.tcl` in Magic, which draws one t-gate, 2L.cir's PASS, from a rule
   table: sky130 devices W/L 0.5/0.15 um, 1.0 x 3.4 um. It checks the cell (DRC, and LVS against `ref.spice`, PASS in
   sky130 devices) and writes the cell's LEF (the abstract view the router uses), its extracted netlist, and the site.
   Run again with `tap` and `fill`, it draws the well-tap and filler cells the rows need.
2. **The circuit, for the router** (Python). `prepare4l.py` copies the bench and every file it includes into a run folder.
   `ring2v4l.py` reads the bench as plain SPICE, expands the ring down to its PASS instances and writes them as a
   structural Verilog netlist, `ring.v`, one instance of the layout cell per t-gate. Beside it, `ring_map.csv` maps each
   Verilog net to the bench's node name, so the routed wire can be put back on the right nodes in stage 5.
3. **Place and route** (OpenROAD). `pnr.sh` runs `pnr.tcl`: a square floorplan at a set core utilization, well taps in
   columns, the four clock pins, the body rails (met1 along the rows, met4 straps), placement, fillers in the gaps,
   global and detailed routing on met1-met5, and extraction of the routed wire's capacitance by OpenRCX. It writes the
   layout (`ring.def`, `ring.odb`) and the capacitances (`ring.spef`).
4. **Checking the layout** (Magic and netgen). `def_drc.sh` reads the routed DEF into Magic with the real cell layouts,
   runs sky130's full DRC and extracts the block; netgen then compares the extracted block with `ring.v` (LVS).
5. **The layout, for simulation** (Python). `ba4l.py` copies the run folder twice and changes each copy: it removes the
   wire-load model's capacitors, replaces PASS with the extracted cell (`cellsub.py`), and, in the second copy, adds the
   routed wire's capacitances, lumped per net to ground and per pair of nets coupled, from the SPEF by the map
   (`spef2cap.py`). The first copy is the layout's cells without wire, the second the routed ring. `sim.sh` runs each in
   ngspice, and the bench reports its checks and its energy. `def2png.py` draws the routed block from the DEF.

So a ring is checked three ways: the original bench (with the wire-load model), the layout's cells without wire, and the
routed ring.

## Results

sky130A, PASS cell W/L 0.5/0.15 um (both devices), 1.0 x 3.4 um. Each bench is one run of 10 periods of 200 ns, and a
period holds two cycles of the 10 MHz four-phase power clock. Energies are per power-clock cycle, as
[aasrc/4LAL](https://github.com/aasrc/4LAL) gives them: the bench's `UTENERGY` figure (Ecy, the energy of one period,
averaged over the periods after the first) halved. It is the net energy the bench's sources deliver: the power clocks,
and also the body supplies and the bench's auxiliary sources. The checks are the bench's own (17 on these rings): on
every clock cycle, the inputs where they enter, the outputs and the inputs the ring returns, each read on both of its
rail pairs; the outputs must be the function of the inputs. ngspice sees only the few input words in flight during the
run. All results are with ngspice's KLU solver.

| ring (K = 5) | PASS cells | cell area, utilization | routed wire | DRC / LVS | original bench | layout cells, no wire | routed |
|---|---|---|---|---|---|---|---|
| ti74181 | 3,940 | 13,896 um², 53% | 70.0 mm | 0 / match (1) | 17 checks, 0 failures; 0.177 pJ | 17, 0; 0.152 pJ | 17, 0; 0.803 pJ |
| o64 | 19,100 | 67,395 um², 52% | 335.8 mm | 0 / match (1) | 17, 0; 0.898 pJ | 17, 0; 0.613 pJ | 17, 0; 3.98 pJ |

(1) The devices and nets match one to one. netgen reports port errors on the two body nets only, which have no pin
labels in the extracted block (see [Notes](#notes)).

The PASS counts include the ring's pad, the stages that carry the inputs back
around the ring for the next word, which [aasrc/4LAL](https://github.com/aasrc/4LAL)'s t-gate counts leave out as the
bench's rather than the circuit's. The cell area is that of the placed cells (PASS and the well taps); the utilization
is the cell area over the core's rows. The blocks are 172 um square (ti74181) and 368 um square (o64).

The routed wire raises the energy per clock cycle over the layout's cells without wire 5.3x on the 74181 and 6.5x on
o64; the wire-load model is 4.5x and 4.4x under the routed figures. Only the wire's capacitance is modeled, not its
resistance.

Pictures of the routed blocks, drawn from the DEF and the cells' LEF by `flow/def2png.py` (cells gray with their li1
pins, wires and vias by layer; the long met1 rows and the evenly spaced met4 straps are the body nets):

| | ti74181 | o64 |
|---|---|---|
| whole block | [ti74181_ring.png](pictures/ti74181_ring.png) (172 x 172 um) | [o64_ring.png](pictures/o64_ring.png) (368 x 368 um) |
| 12 um close-up | [ti74181_closeup.png](pictures/ti74181_closeup.png) | [o64_closeup.png](pictures/o64_closeup.png) |

## Designs

* **ti74181** and **o64**: `benchmarks/W4_TI74181_K5` and `benchmarks/W4_O64_K5` in aasrc/4LAL.

## Requirements

* Linux, or Windows with WSL 2, with Docker. On Windows, run every step below in a WSL shell, and clone this repository
  there (its `.gitattributes` keeps the scripts' Linux line endings in a Windows checkout too).
* The IIC-OSIC-TOOLS image <a id="cite-iic-b" href="#ref-iic">[IIC-OSIC-TOOLS]</a>, running as a container named
  `iic-osic-tools` with `~/eda/designs` mounted as `/foss/designs`. It holds the sky130A PDK, Magic, netgen, OpenROAD and
  ngspice. To start it without its desktop, with the version our results used (the image runs as user 1000, normally
  the first user of a WSL or Linux machine, who then owns its output):

  ```sh
  mkdir -p ~/eda/designs
  docker run -d --name iic-osic-tools -v ~/eda/designs:/foss/designs --entrypoint /bin/sleep \
      hpretl/iic-osic-tools:2026.11 infinity
  ```

  The first pull takes several minutes (the image is about 4 GB to download and 17 GB unpacked). `docker start
  iic-osic-tools` restarts it later.
* Python 3.8 or later (standard library only; Pillow for the pictures).
* A clone of [aasrc/4LAL](https://github.com/aasrc/4LAL).

Versions used for the results: iic-osic-tools 2026.11; sky130A from open_pdks
<a id="cite-open-pdks-a" href="#ref-open-pdks">[open_pdks]</a> 1689ac3f; Magic 8.3.706; netgen 1.5.332;
OpenROAD 26Q4-2518-g7b26270095; ngspice 47.

## Steps

The scripts run in a Linux (or WSL) shell and run the tools in the container. Layouts go to `~/eda/designs/pnr`, run
folders to `~/eda/designs/runs`: the container sees both. `<flow>` is this repository's `flow/` folder and `<4LAL>` a
clone of aasrc/4LAL. The step numbers follow the stages above. Each shell script exits with status 1, with a message,
when its stage fails: no input, a routing with violations, DRC errors, an LVS mismatch, or a simulation that fails a
check or does not reach its end.

**Time.** Allow 2 hours of machine time for the 74181. From start to finish it took 35 minutes on our machine (WSL
given 8 cores and 15 GB): routing 15 minutes, DRC and LVS 3, and the three simulations 10-17 minutes side by side in
the container. An independent run took about 2 hours: routing 32 minutes, DRC and LVS 37, and the simulations 31-42
minutes (ngspice on Windows). o64, five times larger, took about 6 hours to route, 45 minutes to check, and hours per
simulation.

```sh
R=~/eda/designs/runs; P=~/eda/designs/pnr

# 1. the cells (once; a minute): PASS, the well tap and the filler; DRC, extraction, LVS and LEF. PASS must be clean
#    alone; the tap and filler each report one DRC error alone, their n-well, which merges with their neighbors' in a
#    row (step 4 checks them in place)
bash <flow>/cell.sh 0.5 pass_r1 pass
bash <flow>/cell.sh 0.5 aa_tap tap
bash <flow>/cell.sh 0.5 aa_fill fill

# 2. a run folder: the bench and every file it includes, set up for a batch run (--klu: ngspice's KLU solver); then the
#    ring as Verilog, with the map from Verilog names to the bench's node names (seconds)
python3 <flow>/prepare4l.py <4LAL> W4_TI74181_K5 $R/ti74181 --klu
python3 <flow>/ring2v4l.py $R/ti74181/W4_TI74181_K5.cir $P/ti74181

# 3. place and route (15-40 min)
bash <flow>/pnr.sh ti74181

# 4. DRC, extraction and LVS of the routed block
bash <flow>/def_drc.sh ti74181

# 5. back-annotate: the layout's cells without wire, then with the routed wire (seconds)
python3 <flow>/ba4l.py $R/ti74181 W4_TI74181_K5.cir $P/pass_r1_pex.spice $R/ti74181_nowire
python3 <flow>/ba4l.py $R/ti74181 W4_TI74181_K5.cir $P/pass_r1_pex.spice $R/ti74181_route \
    --spef $P/ti74181/ring.spef --map $P/ti74181/ring_map.csv

#    simulate the three side by side, in the container: the original bench (with the wire-load model), the cells
#    without wire, the routed ring. Each prints its checks (UNITTEST ... failures), its energy (UTENERGY: Ecy, per
#    period of the bench) and the energy per power-clock cycle (Ecy / 2); its log is in its run folder
bash <flow>/sim.sh $R/ti74181 W4_TI74181_K5.cir & p1=$!
bash <flow>/sim.sh $R/ti74181_nowire W4_TI74181_K5_ba.cir & p2=$!
bash <flow>/sim.sh $R/ti74181_route W4_TI74181_K5_ba.cir & p3=$!
fail=0; for p in $p1 $p2 $p3; do wait $p || fail=1; done
[ $fail = 0 ] && echo "all three simulations passed" || echo "a simulation failed (see above)"

#    a picture of the routed block (needs Pillow): the whole block, and a close-up of a 12 um window
python3 <flow>/def2png.py $P/ti74181 --scale 16 --out ti74181_ring.png
python3 <flow>/def2png.py $P/ti74181 --scale 120 --window 60,60,72,72 --out ti74181_closeup.png
```

Use KLU (`--klu`): ngspice's default solver gives the same results on these rings but took 8.4 hours on the routed
74181 (see [Notes](#notes)). `prepare4l.py` sets a run folder up as aasrc/4LAL's own runner does: the bench's `gnuplot`
commands are commented out (a plot window can hold a batch run open after its results) and the bench writes its plots
in the run folder's `gp/`; `ba4l.py`'s copies keep this. A local ngspice (42 or later, with KLU) can run the run folders
in place of `sim.sh`: `cd $R/ti74181_route && ngspice -b W4_TI74181_K5_ba.cir`.

`pnr.sh` passes `PNR_ENV` to the container, and `pnr.tcl` takes its settings from there, for example a lower
utilization: `PNR_ENV='-e PNR_UTIL=40' bash <flow>/pnr.sh ti74181`. The scripts' headers give their options.

## If a circuit does not route

`pnr.sh` ends by printing the detailed router's violation counts. A layout is routed when the last count is 0; DRC and
LVS in stage 4 then confirm it. If the count stays above 0 after the router's iterations (64 by default), the block is
too congested: the cells are close together and their pins, on li1 under met1, leave too little room to reach them.
Give the router more room by lowering the core utilization (`PNR_UTIL`, percent, default 50). A congested design of
ours (17,936 PASS) ended at 424 violations at 40%, mostly met1 spacing and shorts near the cells' pins, and routed with
none at 30% and at 25%. Each step down costs area and wire: at 25% its core was 20% larger and its wire 3% longer than at
30%. `PNR_ADJ1` and `PNR_ADJ2` tell the global router how much of met1 and met2 to leave for pin access; `PNR_ITERS` sets
the detailed router's iterations. Congestion depends on the circuit's nets, not only on its cell count: that design,
with fewer cells than o64, needed 30% where o64 routed at 52%.

A small block can fail for the opposite reason: the body nets' met4 straps are set at a fixed pitch, and at the default
utilization a block of a few dozen PASS is too small for them. A 64-PASS block failed at 50% and routed at 12%
(`PNR_UTIL=12`).

A clean route, DRC and LVS do not guarantee a working circuit, so simulate the routed bench. Both of that design's
routed layouts failed some of their bench's checks, where the original bench and the layout's cells without wire
passed, most likely through the denser coupling between its nets (not yet traced).

## Circuits that are not rings, and other families

The flow needs two things: the circuit flattened to t-gates (PASS instances), and an ngspice bench that drives it and
checks it. A ring is the form aasrc/4LAL's synthesis gives, and its bench is self-checking: the inputs travel around
the ring with each word. Nothing in stages 2-5 depends on the ring itself.

* `ring2v4l.py` accepts a bench in which one top-level subcircuit instance (`--inst`, by default the one with the most
  PASS under it) is made of PASS and capacitors only. It reads the deck as plain SPICE: it refuses a `.if` block around
  that instance or between it and PASS, which it would not evaluate, and a `.global` node used inside it. Give `ba4l.py`
  the same `--inst`. The instance's external nodes become the block's pins, so a circuit with inputs and outputs gets a
  pin for each (untried: our rings' only pins are the four clocks and the body nets).
* A circuit from elsewhere can be written as a SPICE subcircuit of PASS instances and put in a bench, or written
  directly as `ring.v`: a module `ring` with instances of `pass_r1` (pins `D GT GC S nsub psub`). Stages 3-4 need only
  that file. Back-annotation (stage 5) also needs the bench and the map from Verilog names to the bench's node names.
* Another family needs its own switch drawn as a cell (`cell.tcl` draws one t-gate; a family with other switches, or
  with more devices per gate, needs those drawn) and a reader that flattens its benches to that cell, in place of
  `ring2v4l.py`. The routing differs with the family: the number of switches per signal, the number of clock and rail
  nets every cell reaches, and whether the gates' nodes are local or shared. We have used this flow only for 4LAL.

## Notes

* LVS: the devices and nets match one to one, and netgen reports "match uniquely with port errors", ending "Top level
  cell failed pin matching". The port errors are the two body nets only: in the extracted block, nsub is the substrate
  (VSUBS) and psub the power-grid rail, and neither has a pin label. The four clock pins match.
* Only the wire's capacitance is modeled (to ground and between nets, lumped per net); its resistance is not, as the power
  clocks are driven as single nodes.
* ngspice's KLU solver (`.options klu`, which `prepare4l.py --klu` adds) runs the large benches much faster, but a result
  in doubt is worth a cross-check on the default solver: KLU has failed to find the operating point of some ring benches,
  and once went on from a wrong one. On the routed 74181, both solvers give 17 checks and 0 failures and the same energy
  (0.803 pJ per power-clock cycle), KLU in 34 minutes and the default solver in 8.4 hours.

## References

* <a id="ref-anantharam-04"></a>[Anantharam-04] V. Anantharam, M. He, K. Natarajan, H. Xie, M. P. Frank, "Driving
  fully-adiabatic logic circuits using custom high-Q MEMS resonators," Proc. ESA/VLSI 2004, pp. 5-11.
  [↩](#cite-anantharam-04-a)
* <a id="ref-iic"></a>[IIC-OSIC-TOOLS] Institute for Integrated Circuits, Johannes Kepler University Linz, IIC-OSIC-TOOLS,
  a container of open-source IC design tools, [github.com/iic-jku/IIC-OSIC-TOOLS](https://github.com/iic-jku/IIC-OSIC-TOOLS).
  ↩ [a](#cite-iic-a) [b](#cite-iic-b)
* <a id="ref-magic"></a>[Magic] Magic VLSI layout tool, [opencircuitdesign.com/magic](http://opencircuitdesign.com/magic/).
  [↩](#cite-magic-a)
* <a id="ref-netgen"></a>[netgen] Netgen, netlist comparison (LVS), [opencircuitdesign.com/netgen](http://opencircuitdesign.com/netgen/).
  [↩](#cite-netgen-a)
* <a id="ref-ngspice"></a>[ngspice] ngspice, open-source circuit simulator, [ngspice.sourceforge.io](https://ngspice.sourceforge.io/).
  [↩](#cite-ngspice-a)
* <a id="ref-open-pdks"></a>[open_pdks] R. T. Edwards, open_pdks, the installer of the SKY130 PDK for open-source tools,
  [github.com/RTimothyEdwards/open_pdks](https://github.com/RTimothyEdwards/open_pdks). [↩](#cite-open-pdks-a)
* <a id="ref-openroad"></a>[OpenROAD] The OpenROAD Project, an open-source place-and-route flow,
  [github.com/The-OpenROAD-Project/OpenROAD](https://github.com/The-OpenROAD-Project/OpenROAD). [↩](#cite-openroad-a)
* <a id="ref-sky130"></a>[SKY130] SkyWater Technology and Google, the SkyWater SKY130 open-source PDK,
  [github.com/google/skywater-pdk](https://github.com/google/skywater-pdk). [↩](#cite-sky130-a)
* <a id="ref-zulehner-19"></a>[Zulehner-19] A. Zulehner, M. P. Frank, R. Wille, "Design automation for adiabatic
  circuits," Proc. 24th Asia and South Pacific Design Automation Conference (ASP-DAC 2019), pp. 669-674,
  [doi:10.1145/3287624.3287673](https://doi.org/10.1145/3287624.3287673), [arXiv:1809.02421](https://arxiv.org/abs/1809.02421).
  [↩](#cite-zulehner-19-a)

## License

Apache License 2.0 ([LICENSE](LICENSE)); see [NOTICE](NOTICE).
