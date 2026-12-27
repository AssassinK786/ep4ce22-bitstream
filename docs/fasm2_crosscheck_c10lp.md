# FASM v2 cross-check: kalj/c10lp `cnt_en` example vs our EP4CE22 names

Reverse check of the c10lp FASM v2 example (`docs/fasm_example_cnt_en.fasm`, 10CL016, one certified design) against our own name table (`fasm2_names_ep4ce22.md`), exporter (`tools/fasm2_export.py`) and LUT conversion (`tools/lut_fasm2.py`). Positions are on a different die (10CL016 vs EP4CE22), so only names and kinds are compared, never coordinates or bit positions. Inputs used: c10lp `docs/FASM_NAMES.md`, `docs/fasm_example_cnt_en.fasm`, `data/le_output_select.json` (read as data only).

## Result in one paragraph

All 703 feature lines of the example parse with the standard `fasm` Python package (704 lines = 703 features + the header comment). Every name family of the file either has the same name in our table or differs only in the clock wire names. Four lines/families have no equivalent on our side: `LE<N>.FEEDBACK` (20 lines), the clock path pips between `GLOBAL_CLK_H` and `BLK_CLK_BUF` (their five-hop Quartus wire names), LE inputs fed straight from a `LOCAL_LINE` wire (12 lines; our exporter calls that hop unmappable), and `CFG.DW` / `BASELINE.OWN` (header markers). We have no FASM importer, so "map every line" means: every line can be matched to a row of our name table, except the ones above.

## Counts per family (703 lines, 450 unique: 253 repeats, routing pips shared by several nets and the per-LE `CLKDIRECT`)

| Family (c10lp) | Lines | Unique | Our row | Status |
|---|---|---|---|---|
| Routing PIP `<dst>.<src>` (LOCAL_INTERCONNECT, C4, R4, C16, R24 destinations) | 275 | 141 | 1-5 | 1:1 form. 18 of the 22 distinct (destination type, source type) pairs of the file exist in our pip table; the other 4 are the clock path (below) |
| LAB control mux PIP | 24 | 6 | 6 | 1:1 (`LAB_CONTROL_MUX_..._I<k>.LOCAL_INTERCONNECT_..._I<l>`) |
| Block input mux PIP (pad D5) + alias `OUTPATH.D5_LINE10` | 1 + 1 | 1 + 1 | 7, 28 | 1:1 (we keep their alias, add the pin name for other pads) |
| LE input select `LAB_X_Y.LE<N>.DATA<A-D>.<wire>` from LOCAL_INTERCONNECT | 74 | 74 | 9 | 1:1, N = Quartus LCCOMB number on both sides |
| LE input select from `LOCAL_LINE` wire | 12 | 12 | 9 (pattern only) | Same name pattern; our exporter only maps LOCAL_INTERCONNECT -> LE input and lists any other source as unmappable. Not yet checked whether our graph has a direct LOCAL_LINE -> LE input hop |
| `LE<N>.LUT.INIT[15:0]` | 36 | 36 | 10 | 1:1 |
| `LE<N>.LUT.PERM[7:0]` | 36 | 36 | 11 | 1:1 (see LUT note) |
| `LE<N>.USED` | 36 | 36 | 13 | 1:1 |
| `LE<N>.FFPAIR` | 24 | 24 | 14 | 1:1 |
| `LE<N>.CTRL.ENA` | 24 | 24 | 15 | 1:1 (marker; we also write `CTRL.ACLR` / `CTRL.SCLR`, absent in this example) |
| `LE<N>.OSEL.SECOND_PATH<p>` (7 x p=0, 5 x p=1) | 12 | 12 | 12 | 1:1 since 2026-12-27 (see OSEL below); our flow only writes p=0 |
| `LE<N>.OSEL.DIRECT_LINE` | 2 | 2 | 12 | Same name and bit position rule; our flow has no LE -> local line output, so we never write it |
| `LAB_X_Y.CLKDIRECT` (one line per registered LE) | 24 | 6 | 16 | Naming only: we write `LAB_X_Y.CLK<n>.<GCLK wire>` (line index plus source wire); `CLKDIRECT` is the same bit with the line left out |
| Clock path pips `GLOBAL_CLK_V<-GLOBAL_CLK_H`, `SCLK_TO_ROWCLK_BUF<-GLOBAL_CLK_V`, `LAB_CLK<-SCLK_TO_ROWCLK_BUF`, `BLK_CLK_BUF<-LAB_CLK` | 96 | 13 | 16, 18-21 | Naming only. Same idea (the clock is written as pips, as kalj said), different wires: our clock network is `CLKPAD -> CLKCTRL_IN -> GCLK -> BLK_CLK_BUF` plus the spine/row bundles `CLOCK.GCLK<g>.SEL.<src>`, `CLOCK.SPINE_...`, `CLOCK.ROW_...` |
| `CLOCK.TREE_E2` | 1 | 1 | 18 | Alias kept (ours: `CLOCK.GCLK<g>.SEL.PIN_<pad>` plus spine/row) |
| `PERIPH.F<k>_B<p>_P<b> = 1'b<v>` | 3 | 3 | 29 (RAW) | Raw bits of one tile; our raw notation is `RAW.SET_F<f>_B<b>_P<p>`; positions are die specific |
| `LE<N>.FEEDBACK` | 20 | 20 | none | No equivalent. 20 of the 24 registered LEs carry it, so it looks like a per-LE register-feedback select; we have not decoded such a bit |
| `CFG.DW`, `BASELINE.OWN` | 2 | 2 | none | Header markers of their flow (no hardware meaning known to us) |

Their `FASM_NAMES.md` additionally lists `LAB_X_Y.CLKDIRECT` bundles, `CLOCK.SPINE_X_Y`, `CLOCK.ROW_X_Y` and `RAW.*` forms that do not occur in this example; our table covers them with the per-line index (`.GCLK<g>`, `.W|.E`).

Families only we write (no counterpart in their file): `LE<N>.FF.D.LUT`, `LE<N>.CTRL.ACLR|SCLR`, `LAB_X_Y.CTRL.<ENA0|ACLR0|SCLR>.<mux wire>` + `ACTIVE_HIGH|ACTIVE_LOW`, `LE<N>.MODE.ARITH` / `CIN.*` (carry LEs; their table lists arithmetic LEs as "none yet"), `PLL4.*`, `IO.<PIN>.*`.

## LUT note

All 36 `LUT.PERM` values are valid permutations of 0..3 (1 is our natural mode `8'b01001011`, 14 are identity `8'b11100100`, 21 are other permutations). Every (INIT, PERM) pair converts to a mask over our physical inputs and back through our LUT converter with identical function (36 of 36 checked on all 16 input vectors). So the LUT family maps 1:1 in both directions, not only the two fixed modes our exporter writes.

## Output select (OSEL)

c10lp (`le_output_select.json`): each LE has two output select bits in its own LUT plane, set = combinational, clear = registered. `OSEL.DIRECT_LINE` at frame +9 from the LE's LUT frame 0; `OSEL.SECOND_PATH<p>` at frame +8, byte selected by LE parity XOR p.

Ours (our LE model): OUTSEL = frame +9, byte `LEOFF[N] + 1` for even LE pairs and `LEOFF[N]` for odd pairs, value 1 when the LUT drives the local line; C2BUF = frame +8, byte `LEOFF[N] + (1 - p)` for even pairs and `LEOFF[N] + p` for odd pairs (p = LE_BUFFER index - N), value 1 when combout drives LE_BUFFER. So: same frame offsets (+9 direct line, +8 second path), same polarity (set = combinational), and the byte of the second path is p XOR a pair-parity term, as kalj states. OUTSEL = DIRECT_LINE, C2BUF = SECOND_PATH<p>. A registered LE sets neither bit in both schemes.

Checked on the real image of the echo design converted from the nextpnr routed JSON: 94 comb LEs have the C2BUF bit set at frame +8 (all p=0), 48 registered LEs have it clear, the OUTSEL bit at frame +9 is clear for all 142 LEs (no LE of that design drives a local line). Limits: the +9 bit of this chip is only verified through the LE model (derived from finished Quartus designs), not by this image; p=1 was never exercised because our converter always uses LE_BUFFER_I<N>; the byte rule of kalj's JSON is stated relative to a die-specific reference byte, so only the structure (frame offsets, polarity, parity XOR p) is compared, not byte numbers.

Consequence: our FASM export now writes `OSEL.SECOND_PATH0` for combinational LEs and nothing for registered LEs (`--osel-names legacy` restores `OSEL.COMB` / `OSEL.REG`). `docs/fasm2_example_echo.fasm` was regenerated (1,779 lines, parsed by the standard `fasm` package; earlier bit checks unchanged: 297 + 75, one known overlay).

## Open

- `LE<N>.FEEDBACK`: ask what it selects; check whether one of our undecoded per-LE bits matches.
- LE input directly from a LOCAL_LINE wire: check the graph, extend the exporter's SINK mapping if the hop exists.
- Clock wire names: kalj's chain of four hops has no counterpart in our graph; we keep our own wires and the `LAB_X_Y.CLK<n>` form.
