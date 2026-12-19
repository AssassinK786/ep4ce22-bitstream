# EP4CE22: clock tree, I/O pin cells and I/O routing

This note covers the part of the EP4CE22 (DE0-Nano) bitstream that sits between the LAB fabric and the pins: the global clock from pin R8, the I/O pin cells used by a UART echo design (RX D11, TX C11, eight LEDs), and the routing between I/O tiles and LABs. The goal was to write a complete working bitstream for the open-flow UART echo design (`echo4`) from models only, without copying the I/O bits from a Quartus-built design.

Status: a model-built image (`d29wm11`) passes the board echo test and drives all eight LEDs correctly. 44 of its I/O bits are still hand-listed from probe differences instead of per-hop codes (see "Still copied" below).

## Notation

- CRAM bit `(frame, byte, bit)`. Frame length is 298 bytes; bytes 296/297 are the per-frame CRC.
- Periphery byte `i` is stored four times at `PERIPH + 4*i`, with `PERIPH = 330`. Some periphery bytes are block CRC words (for example 1190/1191 and 1488/1489); the writer recomputes them.
- `CB[x]` is the first frame of LAB column `x`, and `RW[y]` is the line base of LAB row `y` (`lab_grid`). Line `L` maps to `(byte, bit)` through `LIN`/`INV`.

## Clock model (`tools/clockmodel.py`)

Pin R8 reaches only the clock controls G15 and G18.

1. **Global select:** `(1212/1216, 2, 7)` for G15 and `(1252/1256, 2, 7)` for G18.
2. **Quadrant spine:** column S = 15 (x ≤ 26) or 37 (x ≥ 27), frame `CB[S]+16`, line `RW[8 or 24] + 6` (G18) or `+ 23` (G15). The idle "triple" in that block belongs to this spine.
3. **Row:** frame `CB[S]+17` (x ≤ S) or `CB[S]+18` (x > S), line `RW[y] + 56` (G18) or `+ 61` (G15). The left spine frame 17 uses `+45`/`+50`. When a row is used, line `+7` is set to 1 and line `+8` to 0.
4. **LAB clock line:** lines I5 and I3 are modelled, with offsets `{5: (0, 7, 8), 3: (-14, -21, -13)}`.
5. **R8 pin chain:** 7 CRAM bits are cleared, and periphery bytes 325/326 = 0, 329 = 68.

`python3 tools/clockmodel.py` checks the model against 38 Quartus probes (0 mismatches). Probes that ask for 2 clocks per LAB now fit (`tools/d29_clk2.py`), but other LAB clock lines are not analysed yet.

## Pin cells

- **UART TX (C11):** owns bit 6 of periphery bytes 949–968.
- **UART RX (D11):** owns bit 6 of periphery bytes 1392–1396. The input enable is a **2-bit field**: 1392.6 and 1393.6 together turn it off, and no single bit disables the input.
- **LED outputs:** one template per pin (10 periphery offsets with fixed values) at each pin's base/lane (`work/d29/ledcells.json`).
- **Output-used bits:** one CRAM bit per output pin, cleared when the pin is used. They are C11 (1905,295,0), A11 (1975,295,0), B13 (2266,295,0), A13 (2280,295,0), F3 (9,40,1), L3 (9,80,5), B1 (9,198,1) and D1 (9,283,2). A15's bit is in `fuzz/pins.json`.
- The I/O path bits (2306,295,0) and (2309,295,0) are set whenever D11 is used.

## I/O ↔ LAB routing

### Method

1. **Single-pin probes** (`tools/d29_iop.py PIN:x,y[,n]`): Quartus routes RX → one FF at a chosen LAB slot → one output pin, and the routing is back-annotated (`.rcf`).
2. **Per-hop codes:** a hop's code is the set of bits common to the probes that use the edge, minus the bits common to all probes, inside an I/O-tile window (`work/d29/iotile2.py`). The left I/O column needs a wider window: frames ≤ 80 and ±70 lines around the row base.
3. **Joint probe** (`tools/d29_iopall.py`): all nine outputs at the exact `echo4` slots in one design, so Quartus routes them together. Single-pin probes can give two pins the same wire (A13 and B13 both used R24(41,31,0)); combining them creates a two-driver wire.
4. **Hop codes from training designs:** when a link appears in only one probe, its code covers the whole chain. D1's tail was split using the Quartus-built `echo4` design: R4(1,25,32) → LI(0,25,14) = (29,236,2), and LI(0,25,14) → block input = (13,277,2), (17,276,2). These are stored in `work/d29/hopcodes_t6.json`, and the route composer prefers them over chain-level codes.
5. **Bits set in every design:** (1837,171,0) is set in all 115 Quartus probes and in the Quartus-built `echo4` design. The learner subtracts the bits common to all probes, so it dropped this bit; it is now added explicitly.

### Final D1 route

LE_BUFFER(38,31,10) → C4(38,27,15) → C4(38,24,15) → R4(35,25,18) → R4(32,25,19) → R4(29,25,19) → R4(25,25,19) → R24(5,25,0) → R4(1,25,32) → LI(0,25,14) → BIM(0,25,13).

### LAB input select for the RX reader

The input selects of the RX reader (LE N10 datab) come from the LAB input-mux rules by adding the pip `LOCAL_INTERCONNECT_X38_Y32_N0_I5 → LCCOMB_X38_Y32_N10.datab`, which produces (1848,183,0) and (1856,183,0).

## Whole-bitstream writer

`tools/pnr/emit.py`:

- Reads the design's recorded build environment (`auto.json` `env`) as defaults.
- `IOMODEL=<bits.json>` writes the I/O route bits from the model.
- `IOMODEL_ALL=1` skips the pin table completely.
- The default behaviour is unchanged; `work/aux/regress_emit.sh` checks that `echo4` still comes out bit-identical.

## Board evidence (DE0-Nano, SRAM load, 512-byte UART echo × 3)

| Image | Content | Echo |
|---|---|---|
| d29c / d29cm | clock tree from the model | PASS 3/3 |
| d29xm | clock model + D11 input model | PASS 3/3 |
| d29ym2 | + C11/D11 routes from the model | PASS 3/3 |
| d29wm11 | no pin table; clock, pin cells, C11/D11/8 LED routes, LAB selects from models | PASS 3/3, all 8 LEDs correct |

Controls, each failing as predicted:

- Clearing a row select bit, the D11 2-bit enable, the D11→C16 code (2326,284,0), the C4→IO code (1876,290,0) of C11, or the LAB select (1848,183,0) makes the echo fail.
- Dropping F3's route bit (18,29,1) turns LED5 on while the echo still passes.

## Lessons from the LED checks

- **The LEDs show the last received UART byte.** The board test sends a fixed-seed stream whose last byte is 0x06. After a test run, a correct image therefore shows LED1 + LED2 on; after a plain load it shows all off. Mixing the two kinds of check produced a false "A13/B13 fault".
- **Probes routed one pin at a time can share wires.** Take routes from a joint probe instead.
- **(615,114,2)** belongs to a driver-select pair on Quartus's single-probe D1 detour over row 31. Set alone it disturbs other outputs, so a half-written pair is worse than none.
- **Bits set in every design** disappear when the learner subtracts the common bits. Check the training designs for them.

## Still copied rather than modelled

- The B1 and L3 route bits come from the joint-probe difference: they are correct for their chains, but not split per hop.
- B13's route is taken from the joint probe, with hop codes from the tables.
- The D1 tail split was learned from one training design.
- Only clock lines I3 and I5 are modelled.

### Exact count (update)

The final image `d29wm11` is reproducible bit-for-bit from one recipe in the C++ tool (`cyclone4-tool emit ... --clock-model --io-model --io-recipe echo4_wm11`; recipe `models/recipes/echo4_wm11.tab` in the tool repo, each step with its origin). About 148 of its I/O route bits come from learned hop codes. 44 bits are still hand-listed from probe differences, with no rule yet:

- 22 set: 2 D11 input-path bits, 11 LED probe-difference bits (B1/L3 chains), 8 B13 joint-path bits, and 1 bit that every Quartus design sets.
- 22 cleared: 15 bits of an earlier D1 route, 4 earlier B13 guesses, and 3 bits of a probe-only receive-line branch.

Replacing these with per-hop rules needs a chip-wide route table (more training designs per position).
