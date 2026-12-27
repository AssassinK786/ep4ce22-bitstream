# FASM v2 feature names, EP4CE22 side (own flow)

Our side of the feature-name table for kalj/c10lp discussion #86, in the same style: one row per feature family.
Names only; CRAM positions of the clock, PLL and I/O features are not listed here. "CRAM bits" is the number of bits one instance sets.
Naming follows the c10lp FASM v2 scheme (reference only, no code copied). Coordinates are Quartus coordinates (EP4CE22: LAB columns/rows as in Quartus, I/O ring at x=0 / y=34 etc.); N is 0 in every routing wire name.

Status: **decoded** = bits known and verified on hardware or against finished Quartus designs; **partial** = some instances or part of the bits known; **placeholder** = name reserved, no bits yet.

| # | Feature pattern | Meaning | CRAM bits / instance | Status | Example |
|---|---|---|---|---|---|
| 1 | `<dst>.<src>` with `<TYPE>_X<x>_Y<y>_N0_I<idx>` | Wire pip into a LOCAL_INTERCONNECT wire (824,158 pips, 63,027 wires; sources C4, R4, C16, R24, LE_BUFFER, LOCAL_LINE, IO_DATAIN) | 0-4 (mostly 1-2; 97 % of pips coded) | decoded | `LOCAL_INTERCONNECT_X38_Y31_N0_I15.C4_X37_Y28_N0_I18` |
| 2 | `C4_..._I<n>.<src>` | Pip into a C4 wire (641,539 pips, 50,348 wires) | 0-3 (mostly 1-2; 98 % coded) | decoded | `C4_X10_Y9_N0_I3.R4_X9_Y9_N0_I12` |
| 3 | `R4_..._I<n>.<src>` | Pip into an R4 wire (621,248 pips, 66,112 wires) | 0-5 (mostly 1-2; 96 % coded) | decoded | `R4_X10_Y9_N0_I5.C4_X10_Y8_N0_I7` |
| 4 | `C16_..._I<n>.<src>` | Pip into a C16 wire (21,769 pips, 2,795 wires) | 0-16 (mostly 2) | partial (86 % coded) | `C16_X12_Y3_N0_I1.<src>` |
| 5 | `R24_..._I<n>.<src>` | Pip into an R24 wire (19,516 pips, 5,403 wires) | 0-4 (mostly 2) | partial (95 % coded) | `R24_X9_Y5_N0_I15.<src>` |
| 6 | `LAB_CONTROL_MUX_..._I<n>.<src>` | Pip into a LAB control mux (171,072 pips, 6,336 wires): control signal source select | 1-2 | decoded as pips; ENA/ACLR/SCLR/SLOAD role of each index not named | `LAB_CONTROL_MUX_X12_Y9_N0_I3.<src>` |
| 7 | `BLOCK_INPUT_MUX_..._I<n>.<LI wire>` | I/O output path: local interconnect into the I/O block input mux (3,041 pips, 383 wires) | 2-5 | decoded | `BLOCK_INPUT_MUX_X50_Y34_N0_I14.LOCAL_INTERCONNECT_X50_Y34_N0_I14` |
| 8 | `C16_..._I<n>.IO_DATAIN_X<x>_Y<y>_N0_I<n>` (also into C4 / LOCAL_INTERCONNECT) | I/O input path: pad data (268 IO_DATAIN wires) into the fabric; ordinary pips, no PERIPH bits needed | 1-2 | decoded | `C16_X51_Y29_N0_I1.IO_DATAIN_X51_Y34_N0_I0` |
| 9 | `LAB_X<x>_Y<y>.LE<N>.<PORT>.<LOCAL_INTERCONNECT wire>`, PORT = DATAA..DATAD | LE input select; `LE<N>` is Quartus's N itself (LCCOMB_X6_Y9_N6 = `LAB_X6_Y9.LE6`) | 1-2 (as the LOCAL_INTERCONNECT -> SINK pip) | decoded | `LAB_X6_Y9.LE6.DATAC.LOCAL_INTERCONNECT_X6_Y9_N0_I26` |
| 10 | `LAB_X<x>_Y<y>.LE<N>.LUT.INIT[15:0]` | LUT truth table over logical minterms (kalj convention) | 16 | decoded (logical value; CRAM bit order of the 16 bits not compared with the c10lp layout) | `LAB_X5_Y7.LE2.LUT.INIT[15:0] = 16'h0F0F` |
| 11 | `LAB_X<x>_Y<y>.LE<N>.LUT.PERM[7:0]` | Physical input of each logical input; physical 0=DATAC 1=DATAD 2=DATAB 3=DATAA. Our own masks are over physical inputs, so "natural" mode uses PERM = `8'b01001011` and INIT = mask unchanged; "identity" mode uses PERM = `8'b11100100` | encoded in the INIT bit order (we hold no separate PERM bits) | decoded | `LAB_X5_Y7.LE2.LUT.PERM[7:0] = 8'b01001011` |
| 12 | `LAB_X<x>_Y<y>.LE<N>.OSEL.DIRECT_LINE` / `.OSEL.SECOND_PATH<p>` | LE output select (combinational vs registered / second output path) | 1-2 | partial (our OUTSEL/C2BUF bits; names follow c10lp) | `LAB_X5_Y7.LE2.OSEL.DIRECT_LINE` |
| 13 | `LAB_X<x>_Y<y>.LE<N>.USED` | LE in use | 1 | decoded (LEUSED) | `LAB_X5_Y7.LE2.USED` |
| 14 | `LAB_X<x>_Y<y>.LE<N>.FFPAIR` | Register packed with the LUT of the same LE | 1 | decoded (FFUSED) | `LAB_X5_Y7.LE2.FFPAIR` |
| 15 | `LAB_X<x>_Y<y>.LE<N>.CTRL.<port>` | LE-level control port enables (clear / enable / load) | - | placeholder | `LAB_X5_Y7.LE2.CTRL.ACLR` |
| 16 | `LAB_X<x>_Y<y>.CLK<n>.<row-line wire>` | LAB clock source: select among the row clock lines (BLK_CLK_BUF hop); `LAB_X<x>_Y<y>.CLKDIRECT` is the special case | 1-2 | decoded for the LAB clock hop; names proposed | `LAB_X5_Y7.CLK0.<row-line wire>` |
| 17 | `LAB_X<x>_Y<y>.CTRL.<ENA0\|ENA1\|ACLR0\|ACLR1\|SCLR\|SLOAD\|CLK0\|CLK1>.<source>` | LAB control signals (pips of row 6 give the source mux) | 1-2 | partial (muxes known, signal roles not mapped per index) | `LAB_X5_Y7.CTRL.ACLR0.<source>` |
| 18 | `CLOCK.GCLK<g>.SEL.<src>` | Global clock control input select of line g, one feature per source (`PIN_<pad>`, `PLL4_C<k>`); the whole code is set by one feature | 3 | partial (lines 18 and 19 only: pad and PLL output sources) | `CLOCK.GCLK18.SEL.PIN_R8` |
| 19 | `CLOCK.GCLK<g>.ENABLE` | Clock-enable of a global (idle default is set when unclocked) | 1 | partial | `CLOCK.GCLK18.ENABLE` |
| 20 | `CLOCK.SPINE_X<x>_Y<y>.GCLK<g>` | Spine segment of global line g (adds the clock index to c10lp's `CLOCK.SPINE_X<x>_Y<y>`) | 1 per (segment, line) | decoded (frame-based bit per clock line) | `CLOCK.SPINE_X13_Y17.GCLK18` |
| 21 | `CLOCK.ROW_X<x>_Y<y>.GCLK<g>` | Row clock enable of line g | 1 per (row, line) | decoded | `CLOCK.ROW_X13_Y17.GCLK18` |
| 22 | `PLL4.<ctr>.LOW[7:0]`, `.HIGH[7:0]`, `.ODD`, `.BYPASS`, ctr = N, M, C0..C4 | Counter settings of the PLL (8 + 8 + 1 + 1 bits per counter) | 18 per counter | partial (all seven counters; fields decoded, see the PLL note below) | `PLL4.C0.HIGH[7:0]` |
| 23 | `PLL4.MODE.NO_COMP`, `PLL4.FEEDBACK.C0`, `PLL4.SELF_RESET_ON_LOSS_LOCK` | Compensation mode, feedback source, self reset | 1 / 1 / 2 | partial (feedback: low confidence) | `PLL4.MODE.NO_COMP` |
| 24 | `PLL4.LF_R[4:0]`, `PLL4.CFG_CONST<k>` | Loop filter resistor code (binary); constant configuration bits (charge pump, LF C, K, VCO range) never varied | 5 / constants | partial | `PLL4.LF_R[4:0]` |
| 25 | `PLL4.INCLK0.PIN_<pad>` | PLL input pin select | few | partial (low confidence) | `PLL4.INCLK0.PIN_R8` |
| 26 | `IO.<PIN>.OUT_INVERT` | Output inversion per pin | 1 | decoded (per-pin table) | `IO.PIN_C11.OUT_INVERT` |
| 27 | `IO.<PIN>.OE`, `.STANDARD.<std>` (std name must not start with a digit, e.g. `LVTTL`), `.DRIVE.MA<mA>`, `.PULLUP`, `.REG_IN`, `.REG_OUT` | Output enable, I/O standard, drive strength, pull-up, input / output register | - | placeholder (names only, no bits) | `IO.PIN_C11.DRIVE.8` |
| 28 | `OUTPATH.<PIN>_LINE<l>` | Alias for the block-input-mux select of one output pin (c10lp name); equal to the row 7 pip | 2-5 | decoded (alias) | `OUTPATH.D5_LINE3` |
| 29 | `RAW.SET_F<f>_B<b>_P<p>` | Raw CRAM bit: frame, byte, bit; our triples (frame:byte:bit) map onto these (bit index base to be checked before use) | 1 | decoded (as a notation) | `RAW.SET_F108_B101_P7` |

## Notes

- **Wire pips (rows 1-8)**: `pips.tsv.gz`-style database: 2,302,343 pips over 285,530 wires; `<dst>.<src>`, tile prefix omitted. Wire types without a feature of their own (sources only): LE_BUFFER (56,146), LOCAL_LINE (25,344), BLK_CLK_LIM (7,920), IO_DATAIN (268), DSP/M4K buffers, JTAG and PLL pin wires.
- **Wires with a negative coordinate**: 522 pips in our graph touch a wire with x or y below 0 (graph extrapolation at the I/O ring). Finished Quartus designs never contain such a wire (lowest x and y are 0), so the exporter drops them with `--edge-fix drop`.
- **LUT (rows 10-11)**: the conversion is exact in both modes and was checked on all 16 minterms for several functions plus a set of Quartus-compiled LEs; carry/arithmetic LEs are not covered yet.
- **PLL (rows 22-25)**: EP4CE22 has PLL_4 as the one PLL we cover. Only the feature names are given here; positions are not part of this table.
- **Alias rule**: where c10lp already has a name (`CLOCK.TREE_E2`, `OUTPATH.D5_LINE<l>`, `LAB_X<x>_Y<y>.CLKDIRECT`, `PERIPH.F<k>_B<p>_P<b>`), the c10lp name stays valid; our names add the missing index (clock line, pin).
- **Examples** show the name format only; apart from rows 1, 8 and 9 (taken from real exports) the indices are illustrative and the exact source wire depends on the design.
