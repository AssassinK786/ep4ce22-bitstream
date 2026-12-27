# ep4ce22-bitstream: Cyclone IV E EP4CE22 bitstream mapping

Black-box mapping of the configuration bitstream of the Intel/Altera Cyclone IV E
**EP4CE22F17C6** (Terasic DE0-Nano), towards an open place-and-route flow.

The method is clean-room: compile small designs with Quartus, diff the uncompressed `.rbf`
files, and use Quartus's ordinary text outputs (fitter reports, post-fit `.vo` netlists,
timing reports). Nothing here reads Quartus binaries or its internal databases.

Related work: [14sea/Cyclone_CRAM_Mapper](https://github.com/14sea/Cyclone_CRAM_Mapper)
(EP4CE6 die) and [kalj/c10lp](https://github.com/kalj/c10lp) (10CL016 / EP4CE15 die).
The EP4CE22 is a different die, so the constants here are new; no code is shared with those projects.

## Status

| Area | State |
|---|---|
| Container: header, CRC-16, 2386 × 298-byte frames | done; re-encoding is byte-identical to Quartus |
| LUT bits, all LAB sites | done; 1539 sites (Quartus caps the EP4CE22 at 1395 LABs) |
| LUT input order (fitter permutation) | done, via post-fit `.vo` |
| FF and LAB control bits | first pass, consistent across three LABs |
| LUT-input muxes (local line -> LUT input) | done; one code table per port for all 16 LEs, 99.8 % on held-out specimens |
| Routing between LABs (R4/C4/R24/C16 -> local lines) | in progress; chip-wide code tables learned from finished Quartus designs. R24/C16 long wires decoded (driver muxes incl. a second R24 block), links checked with position keys, and register chains rerouted entirely by our router pass on the board (one chain 21/21 hops). See [docs/long_wires.md](docs/long_wires.md) |
| Local-line drivers (LE buffer / R4 / C4 / neighbour -> local line) | structural 2-bit codes per (line, source), read by forcing routes through Quartus `.rcf` files at 3 LABs (60 codes, identical across LABs); statistical model for the rest |
| FF / LE output select, LE used, comb -> LE buffer | decoded (votes at 3+ LABs) |
| Clock chain pin R8 -> global -> LAB clock | decoded for the LABs used by the blinky |
| Pins | settings for every DE0-Nano user pin (8 LEDs, 2 keys, 4 switches, clock) |
| Periphery block | 6 frames x 298 bytes with frame CRCs, same layout as CRAM; written and checked by `rbf.py` |
| DE0-Nano blinky from our own tools | **done**: `examples/de0nano_blinky_model_only.rbf` is built from decoded models only (every CRAM and periphery bit), byte-identical to Quartus's build of the same placed design, and runs on the board (24-bit counter, LED0 on A15). Placement and routing choices still come from Quartus reports. A second layout using R4/C4 entries is 5 bits short. |
| Open place and route (`tools/pnr/`) | **runs on the board**: Verilog -> Yosys -> our packing, annealing placement and routing -> decoded bit models -> `.rbf`, with no Quartus anywhere. `examples/de0nano_cnt24_openflow.rbf` (from `examples/de0nano_cnt24_openflow.v`, a 24-bit counter on LED0) blinks on a DE0-Nano. Inputs and outputs work too: `examples/de0nano_sw_led_openflow.*` (KEY0 -> LED0, DIP SW0-3 -> LED1-4) and `examples/de0nano_key_toggle_openflow.*` (each KEY0 press toggles LED0) run on the board; a 24-bit LFSR runs (LED0 at 50 % duty, measured from video). Carry chains (arithmetic mode) work: `examples/de0nano_cnt25_openflow.*` (25-bit counter in 25 LEs, top 8 bits on LED0-7) and `de0nano_cnt25_led0_openflow.*` run on the board. `examples/de0nano_lfsr_slow_openflow.*` (23-bit carry-chain prescaler stepping a 7-bit LFSR across three LABs; LED0 blinks irregularly, ~6 steps/s) runs on the board. The same design also runs as `de0nano_lfsr_slow_r29_openflow.rbf` (LABs (38,29-31)) and `de0nano_lfsr_slow_r30_openflow.rbf` (LABs (38,30-32)), routed only through vertical chains whose codes were confirmed at three or more rows and then individually blinked on the board; build with `PNR_VALIDATED_ONLY=1` (and `PNR_COLV_ONLY` to name chains). `examples/de0nano_knight_rider_3col_openflow.*` (a dot bouncing over LED0-7) runs on the board with logic in columns 37, 38 and 39 (five LABs): two prescalers in columns 37 and 39 reach column 38 only through vertical C4 chains and horizontal direct links that were each blinked on the board first. Load the `*_open.rbf` that `emit.py` writes, not `*_model_only.rbf`, which lacks carry-chain bits. Power-up-high registers use NOT-gate push-back (no init bit exists). Limits: logic in a few LABs of column 38 next to the pins, routing over measured chain codes only: vertical chains in columns 34-39 and 41 (589 in use, each board-proven at one row or more) and horizontal ones in columns 34-41 (175, all board-proven), fixed pin slots in LAB (38,30), clock from R8, vertical links only between LABs (general R4/C4 routing in progress), flops power up at 0, +1 cycle on inputs. |
| PLL | counters, input divider, feedback multiplier, loop-filter resistor and global-clock source select decoded for PLL_4; an image from the open flow runs from the PLL at 25 MHz and 100 MHz on the board. See [docs/pll.md](docs/pll.md) |
| M9K, multipliers | M9K single/dual-port content partly mapped (see NOTES.md); multipliers not started |

Details are in [NOTES.md](NOTES.md). JTAG reports IDCODE 0x020F30DD, shared by the EP3C25, EP4CE22 and 10CL025 (likely one die).

## Open flow summary

See [docs/open_flow.md](docs/open_flow.md) for the full note (2026-12-21).

- Routing codes are learned in bulk from finished Quartus designs (local lines, C4, R4, R24/C16, I/O tile, clock-enable path) and written by a separate C++ tool.
- The UART echo image (clock, pins and 8 LEDs) and a second, far-apart three-register echo design both pass the board's 9600-baud echo test, with all 29 hops of the far design written from tables (50 bits match Quartus, 0 extra, 1 table-only IO-tile bit).
- Cleared-code controls fail on the board, so the table codes are live.
- A 394-element UART design (34 logic blocks, 2906 routing hops, all routed from the learned tables) passes the board echo test 3 of 3 loads; the PLL-clocked echo image passes at 25 and 100 MHz ([docs/pll.md](docs/pll.md)).
- Not done: placement from our own tables for the whole chip, other PLLs and clock outputs, M9K and multipliers in the open flow. Next: nextpnr routing graph (3a), nextpnr-placed design (3b), PLL training (1d).

## Requirements

- Quartus II 13.1 (Web Edition) with Cyclone IV device support. Set `QUARTUS_BIN` if it is not
  at `~/altera/13.1/quartus/bin`.
- Python 3.

## Usage

```bash
tools/qcompile.sh <dir>               # compile <dir>/top.v (+ extra.qsf) -> top.rbf (~15 s)
python3 tools/rbf.py file.rbf         # check header CRC, frame CRCs, periphery block
J=4 python3 tools/fuzz_le.py          # LUT geometry over LE slots, columns and rows
HALF=L python3 tools/gridmap.py       # map every LAB site (run with HALF=L and HALF=R)
J=3 python3 tools/fuzz_ff2.py         # FF / LAB-control bits
python3 tools/test_roundtrip.py       # patch LUT bits + re-CRC == Quartus output
J=3 N=200 python3 tools/route_fuzz.py # random routing specimens (work/rt_*)
python3 tools/route_solve.py          # bit <-> routing hop tags; route_holdout.py checks it
python3 tools/lim_decode.py           # LUT-input mux codes, LAB-relative; lim_holdout.py checks it
J=3 N=400 python3 tools/route_sparse.py && python3 tools/sparse_solve.py   # single-net specimens
DESIGN=bl2_full python3 tools/blinky_gen.py   # model-only blinky; openFPGALoader -c usb-blaster <rbf>
python3 tools/pnr/pnr.py design.v NAME [--pins NAME.pins]   # open flow step 1: Verilog -> design directory work/NAME/
python3 tools/pnr/emit.py NAME        # open flow step 2: -> work/NAME_open.rbf (load THIS file; adds the carry-in bits,
                                      #   work/NAME/top.rbf is only the empty base image and NAME_model_only.rbf lacks the carry-ins)
```

Builds go to `work/` (not tracked). Results are written to `fuzz/*.json`.

## Licence

Code: Apache-2.0 ([LICENSE](LICENSE)). Data in `fuzz/` and the notes: CC-BY-4.0 ([LICENSE-DATA](LICENSE-DATA)).
