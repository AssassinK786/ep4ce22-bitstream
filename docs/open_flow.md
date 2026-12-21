# EP4CE22 open flow: where it stands (2026-12-21)

This note summarises how far the open flow for the Cyclone IV E EP4CE22F17C6 (Terasic DE0-Nano) has got,
how the routing codes were learned, what the board tests show, and what is still missing.
Details, dates and logs are in [NOTES.md](../NOTES.md) (sections 6z7 to 6z11 for D29, D34-1 to D34-2p for the
latest work). Related: [clock_io.md](clock_io.md) (clock, pin cells, I/O routing), [long_wires.md](long_wires.md) (R24/C16).

## Goal and scope

- Target: EP4CE22F17C6 on the DE0-Nano. Images are loaded into **SRAM only** (no flash writes).
- Goal: write a working `.rbf` from our own models and tables instead of copying bits from Quartus output.
- The method stays clean-room: Quartus is used as a black box that produces small designs, `.rbf` files and its
  ordinary text reports (fitter report, route file from `quartus_cdb --back_annotate=routing`).
- The tables are applied by a separate C++ tool (the writer); the Python learners and checks live in this repo's `work/` and `tools/`.

## How the routing codes were learned

1. **Bulk learning from finished Quartus designs.** A finished design gives its `.rbf` and, from `quartus_cdb
   --back_annotate=routing`, the route of every net. Each routed hop (source wire, destination wire) is paired with
   the configuration bits of the destination's multiplexer. A bit belongs to a mux code when it is set in every
   design that uses the hop and clear wherever the node is undriven. One run gives thousands of examples (NOTES, bulk learning).
2. **Wire types.** Local lines (LOCAL_INTERCONNECT), C4, R4, the long wires R24 and C16, the I/O tile hops
   (C4 -> IO local line -> block input mux), and the clock and LAB-control nodes (BLK_CLK_LIM, LAB_CONTROL_MUX).
3. **Per-row/column offsets.** Mux blocks sit at per-column frame bases (`CB[x]`) and per-row line bases (`RW[y]`).
   Some muxes fall in columns with no LAB (M9K columns, x = 22 and 42), and renumbered wires at the chip edge and
   inside the JTAG rows (18-21) need their own naming and placement rules. These were found one case at a time (D34-2h to D34-2l-e).
4. **Training designs for edge cases.** D34-1 to D34-1c added Quartus designs spread over the chip (4,000 FFs, local
   and some cross-chip nets; 33 designs in about 35 minutes). Later, small hand-made chains (D34-2l-e) supplied a
   case the learner had never seen: a bottom-edge LAB driving C4 index 50.
5. **Status of each code.** The D34 table records, per key, the designs it was seen in. C = one code seen in >= 2 designs,
   S = one design only, X = codes disagree. After D34-2a: 42,591 confirmed finest-level keys (41,377 before).

## Milestones

| Date | NOTES section | Result |
|---|---|---|
| 2026-12-19 | 6z7-6z10 (D29) | Clock tree, pin cells and I/O routes from models. `d29wm11`: UART echo image with clock, C11, D11 and all 8 LEDs from models; 8/8 LEDs correct (6z11w, 6z11x), board echo PASS. |
| 2026-12-19/20 | D34-1 to D34-1c | Whole-chip training designs; link keys 47,837 -> 51,412. |
| 2026-12-20 | D34-2a to D34-2c | Tables rebuilt with the D34 designs, then made the writer's default. The writer's regression passes; a C16 code that was missing before is correct on the board (d34t PASS 3/3, control d34z FAIL 3/3). |
| 2026-12-20 | D34-2d to D34-2h | Hand-listed I/O bits of the echo recipe: 44 -> 0 (replaced by table hop codes). Image stays bit-identical to `d29wm11`. Board PASS; whole-hop control (d34lz) FAIL. |
| 2026-12-20 | D34-2j, 2k | Second ("far") design: echo through three far-apart registers, with R24, C16, long C4 runs and edge wires. Board PASS, control FAIL. |
| 2026-12-20/21 | D34-2l, 2l-b, 2l-c, 2l-d | Far design, hops without a code: 11 -> 7 -> 5 -> 4 -> 3 -> 2 (LAB clock-enable path, R24 wires renumbered in the JTAG rows, JTAG-row R24 as a source, chip-edge C4(12,1,50) as a destination). Controls on the board FAIL each time. |
| 2026-12-21 | D34-2o | `BLK_CLK_LIM -> LI` code was not contradicted; the check in `farbuild.py` was the artifact. Far design: 28 of 29 hops from tables. |
| 2026-12-21 | D34-2l-e, 2p | Bottom-edge C4(x,1,50) as a destination learned from new small designs. **Far design: 29 of 29 hops from tables.** Board: `d34le` PASS 3/3; control `d34lez` FAIL 3/3. |

Numbers for the far design (D34-2l-e): 50 configuration bits written from tables match Quartus's bits, 0 extra, and
1 table bit that Quartus does not set (the lumped IO-tile code of C4(38,33,1) -> LI(39,34,10)). That bit did not affect the board.

Board results use the 9600-baud echo test (518 bytes, 3 runs). A "PASS" is 3/3 runs; each loaded image is bracketed by a
known-good baseline image. The 29/29 image (`d34le`) passes; the matching control with one hop's code cleared (`d34lez`) fails.

## How to reproduce (as recorded in NOTES.md)

Commands are run from the repository roots; Quartus 13.1 is needed only to regenerate training data.

- Writer regression and table checks: these run in the separate writer tool, which is not public yet. They rebuild the
  reference designs (including `d29wm11`, which must stay bit-identical to the board-proven image) with the current tables
  and compare them bit by bit; the expected result is that every build is identical.
- Far design: `work/d34/farbuild.py` in this repo compares the table code for every non-clock hop with Quartus's bits in
  that hop's destination mux and writes the image. `work/` is not tracked, so this step needs the local work tree.
- Board test: SRAM load, then `tools/uart_test2.py` at 9600 baud. After a full echo run a correct image shows LED1 and LED2 on
  (the last test byte is 0x06); after a plain load all LEDs are off.
- Open-flow place and route (older, from Verilog): `python3 tools/pnr/pnr.py design.v NAME` (see README).

## What is verified and what is not

Verified (board, SRAM, 9600-baud echo):
- Echo image with clock, pins and all I/O routes from tables and models (`d29wm11`, same bits as the table-built recipe).
- Far design: all 29 routed hops come from tables; each tested whole-hop code, when cleared, breaks the echo.
- Learned codes were also checked against held-out probes in several steps (for example 15 of 15 changed I/O hop codes confirmed by the probes that use them).

Not done, or only partly:
- **Placement and net choice are still Quartus's** for the far design: the tables only write the codes for hops Quartus
  already routed. The echo design's placement came from our earlier open flow, but its I/O route choice follows Quartus probes. NOTES.md does not record a design placed and routed by an open placer that uses these tables for the full chip.
- **Clocks:** only the R8 pin to global clock G15/G18 path is modelled (G18 used, one clock per design, LAB clock lines I3 and I5). Other clock lines and second clocks: not analysed. **PLL: not started.**
- The one lumped IO-tile bit of C4(38,33,1) -> LI(39,34,10) is in our code and not in Quartus's image; no probe uses that exact hop, so it is unchecked.
- About 5 % of coarse-level codes are ambiguous; ambiguous keys (X) and single-design keys (S) are less trustworthy.
- M9K, multipliers: not in this flow. Timing model: none. Legality against Quartus is not checked for every table-written image.
- Unknown: how well the tables generalise to dense designs, since the far design is a 3-register echo.

## Next steps

- **3a. nextpnr routing graph:** build the routing graph from the tables so nextpnr's router chooses the routes, replacing Quartus's route file.
- **3b. nextpnr-placed design:** a design placed and routed by nextpnr with Quartus out of the loop, checked on the board.
- **1d. PLL training:** training designs that use a PLL and extra clocks, to learn the clock-tree and PLL bits.
- **2m. The odd I/O bit:** find or build a probe that uses C4(38,33,1) -> LI(39,34,10), to settle the single IO-tile bit.
