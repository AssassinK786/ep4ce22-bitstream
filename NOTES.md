# Cyclone IV E (EP4CE22F17C6) bitstream notes

Clean-room: derived only from Quartus II 13.1 compiler output (fuzzing). Tools in `tools/`.

## Container (.rbf, uncompressed, 718569 bytes) — DONE, see tools/rbf.py
- [0:32) FF, [32]=0x6A sync, [33:73) option header (holds JTAG USERCODE), [73:75) CRC-16 LE.
- [330:7482) periphery block: 1788 bytes, each byte sent 4x (meaning TBD: I/O, PLL, clocks?).
- [7482:) 2386 frames x 298 B: byte0=0x00, bytes 1..295 data, 296..297 CRC-16 LE over 1..295.
- CRC-16: poly 0x8005 reflected (0xA001), init 0xFFFF (MODBUS). Tail 59 x FF.
- Fix USERCODE (`USE_CHECKSUM_AS_USERCODE OFF`) or the header changes with every design.
- Verified: fix_crcs() is identity on Quartus output; patched base == Quartus variant byte-exact.

## LUT bits (logic element combinational part)
- One LAB column = 8 consecutive frames for LUT bits (X20: frames 708..715).
- Column frame pitch 35 between logic columns (X19: 673.., X20: 708.., X21: 743..);
  X22 is not logic (LCCOMB placement fails); X23 starts at 1071 (memory/DSP column in between).
- Inside a frame, a LAB row occupies ~70 bytes at one bit lane:
  Y10 -> bytes 68..133 bit 5, Y11 -> ~203 bit5, Y12 -> ~273 bit5, Y9 -> ~63 bit5,
  Y13 -> ~49 bit4, Y20 -> ~245 bit3, Y1 -> ~91 bit7  (rows packed across bytes and bit lanes).
- 16 LEs per LAB in byte pairs, N0 highest bytes (133/132), then N2 (131/130), N4 (125/124) ...
  Gaps between pairs (e.g. 126..129, 110..113, 96..105) are LAB-level and FF bits (to fuzz).
- Each LUT = 16 bits over 8 frames x 2 bytes. Stored bit = mask bit (no inversion).
- The mask-bit -> slot assignment changes with location because the fitter permutes LUT
  inputs to suit routing. The physical truth-table order needs input-pin knowledge (routing fuzz).

## Next
- FF / LAB-control bits; complete row->(byte,bit) map for Y1..Y30; all logic columns.
- Fix LUT input permutation (read back fitter pin assignment: quartus_cdb / chip planner tcl).
- Periphery 4x block; header option bits.

## LAB grid (fuzz/lab_grid.json, tools/gridmap.py) — DONE for LUT N0
- Die has 1539 LAB sites (37+11 logic columns X1..X52, rows Y1..Y33, some columns 28 rows).
  Quartus accepts each site but caps EP4CE22 at 1395 LABs total ("device contains only 1395 LABs").
  All 1539 sites have distinct, regular LUT bits (two half-grid compiles, 24624 bits, 0 exceptions).
- Column frame base: 35 frames per LAB column; +25 at X13/X42, +293 at X22/X33 (M9K/mult columns),
  +4 at X16/X38 (clock spine?). Row -> (high byte, bit lane): 4-5 rows per lane, pitch 70 bytes.
- LUT slot table (physical index k after fitter input permutation, from .vo):
  frame = colbase + 7 - k//2 ; byte = hibyte - s[k] with s = 0,1,1,0 repeating per k%4; odd LE pairs mirror.

## FF (fuzz/ff.json, X20_Y10 N1) — first pass
- FF use / ena / aclr / sclr bits sit in frames 700..707 and 716..719 (around the 8 LUT frames),
  bytes 99..103 (LAB control region) and 132..135 (per-LE).
- Clock inversion = single bit (709,103,5). power_up=high not placeable as written (retry).

## FF + LAB control (fuzz/ff_db.json, tools/fuzz_ff2.py) — DONE first pass
Coordinates relative to the LAB: (frame - colbase, row hibyte - byte, bit - row lane).
Verified identical at X20Y10, X5Y20, X45Y3 for N0/N14/N30.
- LAB-wide: clock invert (1,30,0); clock enable used (-1,30,0)+(0,30,0); aclr used (6,32,0);
  sclr used (-4,32,0)+(9,32,0); FF clock on (-12,32,0)+(-11,32,0)+(1,30,0).
  (Frames -12..-1 = columns' frames before the LUT block; 8..11 = after it.)
- Per LE (frames +8..+11): ff_used (8,a)+(11,b), aclr (10,b), sclr (11,a'); offsets per slot in ff_db.json.
- Remaining diff bits are routing (to be decoded in the routing phase).

## Routing — enabler found
`quartus_sta -t tools/routes.tcl` (report_path -show_routing) lists every routing element of a path
with its delay, e.g. IOIBUF -> CLK_BUFFER -> GEN_CORE_BUF -> R24_X45_Y17 (H_SEG24) -> C4_X20_Y13 (V_SEG4)
-> LOCAL_INTERCONNECT_X20_Y10_N0_I13 (LAB_LINE) -> LCCOMB datad -> LE_BUFFER -> C4/R4/R24 ->
BLOCK_INPUT_MUX (LEIM) -> IOOBUF. Gives wire names (graph) and per-hop delays (timing model).
Plan: per design, pair consecutive wires (pips) with diff bits; solve bit<->pip by intersecting
many random-routed designs (Project X-Ray style). Grid: I/O at X53 / Y34 edges.

## Routing, batch 1 (2026-11-25) — tools/route_fuzz.py, route_solve.py, route_holdout.py
200 specimens: 40 random LUT+FF cells pinned in LABs X19..21 x Y9..11, random 4-input wiring;
quartus_sta report_timing -show_routing gives ~650 wire hops per specimen (16402 distinct tags).
14003 CRAM bits vary. Pass 1 (bit pattern == one tag): 2565 unique + 2119 ambiguous.
Pass 2 (bit == OR of tags, shared mux bits): the remaining 9319, but large covers over-fit.
Hold-out (solve on 150, predict 50): single-tag bits 99.4 %, 2-4-tag covers 97-98 %,
9+-tag covers 80 % -> those are not real yet.
Unique matches by kind: LE_BUFFER->R4 356, LOCAL_INTERCONNECT->datad 319, R4->LI 299, C4->LI 253,
LE_BUFFER->C4 221, LE_BUFFER->LI 220, LI->datac 216, C4<->R4 ~180 each, LI->datab 146, LI->dataa 65,
FF->datac 54 (LE feedback), clock spine/LAB clock buffers.
Next: pool specimens in LAB-relative coordinates (same mux structure in every LAB), more specimens
and other regions; decode mux encodings (shared bits = mux select codes) instead of OR covers.

## LAB-relative mux decode (2026-11-26) — tools/mux_decode.py (MODE=lim|li), lim_decode.py, lim_holdout.py, rlabel.py
- Row byte wrap (needed for rows whose LAB runs past the frame start, e.g. Y9): a row runs downward from its
  high byte through frame bytes 295..2 and continues on lane+1 at byte 295 (period 294, bytes 2..295).
  rlabel.relbyte(); the earlier window without wrap left N28/N30 undecoded.
- LUT-input muxes (fuzz/lim_codes.json, 200 specimens, majority rule: sources with >=3 samples, >=90 % agreement):
  64/64 muxes decoded; bits per mux dataa 10, datab 12, datac 11, datad 12 (N12.datac 19 = 8 spurious).
  Every source has a distinct code. Hold-out (decode on 150, test 50): 7423/7437 = 99.81 % exact;
  97 samples from sources never seen in training (mostly LOCAL_LINE_I*_N0 feedback).
  Code tables are identical in all 16 LE slots for dataa/datab/datad (378/378, 454/454, 320/320) and
  284/303 for datac (misses from N12's extra bits). Frames: dataa -12,-11,-5..-3; datab -10..-6,-2;
  datac -12..-9,-3,-1; datad -8..-4,-2. Slot pitch 4 bytes, +8 extra between N14 and N16.
- Local-line drivers (MODE=li, fuzz/li_codes.json): NOT decoded. 38 lines (I0..I37), 8-23 sources each
  (C4 196, R4 187, LE_BUFFER 54, BLK_CLK_LIM 5 source labels). Per-source bit consistency fails in windows
  up to frames -45..45, bytes -80..150 and all 8 lanes: 0-4 bits per line at 90 % agreement; 80-96 % hold-out
  at looser thresholds with colliding codes. Separating bits sit in the column-edge frames (-17..-13, +18) at
  72-81 % agreement, and the bits that are always set for a C4 source are wire-usage bits at the wire's
  driver (same set for C4..._I19 into I30 or I1). Likely a two-level mux with a first stage shared between
  lines (or between the two LABs of a routing channel); needs a joint model, not per-line consistency.

## DE0-Nano blinky from our tools (2026-11-26) — tools/blinky_design.py, tools/blinky_gen.py
Design: 26-bit synchronous counter with no carry chain (LUT4 + FF per bit, an enable LUT every
3 bits; 34 LEs in LABs X38 Y31..33), clock 50 MHz on R8, q[25] -> LED0 (A15), ~1.34 s period.
Baseline work/bl_empty (M1 -> L3 only). Baseline vs Quartus build of the blinky: 529 CRAM bits
in 47 frames + 30 periphery bytes (x4).
Model check against the Quartus build:
- LUT contents (slot table + column/row model + .vo physical masks): 528 / 528 bits correct.
- LUT-input muxes (lim_codes.json + STA sources): 956 / 964 correct; 20 inputs fed from
  LOCAL_LINE (LE feedback) have no code yet.
- ff_db "ff_used": per-LE (8,a) never flips here and (11,b) flips in 17 / 26 LEs -> these are
  LE output-select bits (registered/comb to LE_BUFFER / LOCAL_LINE), not "FF used".
  LAB "ff_clock_on" matches in 2 of 3 LABs -> it encodes the LAB clock-line choice.
Residual copied as measured from the Quartus build: 199 CRAM bits (153 not modelled: global
clock spine/row buffers, LAB clock select, LE_BUFFER -> C4 -> IO-block LAB line -> LEIM ->
IOOBUF A15, LE feedback lines, clearing the baseline's M1 -> L3 path; 46 where the FF model
above is wrong), and the 120 periphery bytes (IOB standard/enable for A15 and R8).
Output work/blinky_ours.rbf: byte-identical to Quartus (by construction for the residual).
Load: openFPGALoader -c usb-blaster work/blinky_ours.rbf (SRAM).
Open for a model-only blinky: global clock chain bits, output-path bits (LE output select,
LE_BUFFER -> C4, IO LAB line -> LEIM -> IOOBUF), IOB periphery bytes, LOCAL_LINE codes.

## DE0-Nano blinky generator v2 (2026-11-26) — tools/blinky_gen.py (v1: blinky_gen_v1.py)
Baseline is now an "empty device": bitwise majority of three trivial pin-to-pin designs
(work/bl_e1..e3, disjoint pins/paths). Output stays byte-identical to Quartus (residual copied).

| group | source | checked vs Quartus |
|---|---|---|
| LUT contents | lut_slots + lab_grid | 544/544 |
| LUT-input muxes | lim_codes_ll.json (+128 LOCAL_LINE feedback codes, tools/lim_ll.py; slot fallback per port) | 1184/1184 (82 via slot fallback); 0 inputs without code |
| LE local-output driver select | lab_solve.py on 64 work/lb_* specimens: frame +9, byte LEOFF+1 (even pair member) / +0 (odd); 1 = comb, 0 = reg | 28/28 |
| Pin I/O (8 LEDs out, KEY0/1 + 4 DIP in) | fuzz_pins.py + pin_solve.py: per pin 0-3 CRAM bits + 5-14 periphery bytes (fuzz/pins.json) | A15 used: ok |
| A15 output path from (38,31) N3 | fuzz_vote.py three-design vote (A15 vs A13 vs B13): 14 bits + 12 periph bytes (fuzz/paths.json) | 14/14 |
| R8 clock tree to LABs (38,31..33) | fuzz_vote.py vote (R8 vs E1 vs J15 as clock): 10 bits + 3 periph bytes (fuzz/clock_tree.json) | 8/10 |
| Clock chain common to 12 LABs | fuzz_clk.py + clk_solve.py: 7 chain bits + 1 LAB-relative bit (fuzz/clock.json) | 10/10 |

Copied as measured: 199 CRAM bits + 30 periphery bytes (v1) -> 107 CRAM bits + 4 periphery bytes (v2).
Left: ~79 bits inside the three LABs (per-LE FF/LE-buffer bits at frames -1, 8, 11, 13/14 next to each
LE's byte offset; LAB-level (-12,32) (-11,32) (1,30) (-8,30) (-2,31) (-13,4) (-13,20); inter-LAB
routing LE_BUFFER -> R4/C4 -> LOCAL_INTERCONNECT drivers), ~26 outside (rest of the clock spine
and row enables), 2 wrong clock-tree bits, 4 periphery bytes.
Notes: the old ff_db.json "ff_used" (8,a) bits are not FF-used bits; STA reports list only some
paths, so labels derived from them (LE-buffer select, FF used) are too incomplete to decode those
bits — they need labels by construction (vote designs), like the path and clock tables.
Per-LE / per-LAB "clock region" tables from ck/nc pairs were wrong (62/76): ck and nc also differ
in routing; the vote method replaced them.

## DE0-Nano blinky, round 3 (2026-11-26): two-LAB layout, votes
- n flops give at most 2^n states; a visible blink at 50 MHz needs ~24 bits, so one LAB (16 LEs) cannot
  blink visibly. New layout tools/blinky2_design.py (work/bl2_full): 24-bit counter, LAB A (38,32) bits
  0..11 + enables, LAB B (38,31) bits 12..23, bit 23 FF at (38,31) N3 -> A15 (decoded path). Only one net
  (t4) crosses, on a direct link (LE_BUFFER_X38_Y32_I30 -> LOCAL_INTERCONNECT_X38_Y31_I15). LED toggles ~0.17 s.
- New decoded rules: per-LE register-used bit (11, b) = 1 at the old ff_db "(11, b)" positions
  (fuzz_vote2.py, common to 3 LABs; 20/22 right on bl2); the old (8, a) "ff_used" bits were wrong.
  R8 clock tree for LABs (38,31)+(38,32) by vote (R8 vs E1 vs J15): 8 bits + 3 periph bytes, 8/8.
- Generator: DESIGN=bl2_full TREE=clock_tree2.json python3 tools/blinky_gen.py
  -> work/bl2_full_ours.rbf (byte-identical, residual copied), work/bl2_full_model_only.rbf.
- Still copied for bl2: 72 CRAM bits + 4 periphery bytes:
  * local-line (LAB input) mux drivers: Quartus routes 12 intra-LAB nets through LE_BUFFER -> own LAB
    LOCAL_INTERCONNECT, plus the t4 direct link. Per-(line, source) majority codes from 650+ specimens are
    mostly right (8 of 13 hops exact) but not exact; the direct-link code was wrong (9/10 bits). The LAB
    line mux shares select bits between lines (per-line consistency fails); the pairing is not identified
    (a "partner line" search was dominated by rare-line artefacts).
  * per-LE frame -1 bit pairs (one per LE: (-1, 1/2), (-1, 9/10), ...), frame 8 and 13/14 bits — likely
    LE_BUFFER drive / LAB-line driver side; the FF vote did not isolate them (X/Y chains also route differently).
  * LAB-level (-12,32) (-11,32) (1,30) (-8,30) (-2,31) (-13,x): LAB clock line select / LAB control.
  * 17 bits outside the LABs in frames 1837..1843 (left neighbour column: LAB-line / clock spine side).
  * 4 periphery bytes (logical 296/297/594/595 region: global I/O or clock settings).
- Next: decode the LAB-line mux jointly (pairs of lines, source per line) with targeted specimens that fix
  one line's source and vary its partner; then the frame -1/8/13/14 driver bits fall out of the same data.

## Local-line round (2026-11-26)
- tools/li_joint.py: joint decode of LAB local-line (LOCAL_INTERCONNECT I0..I37) driver bits, LAB-relative,
  window frames -25..25 (the left column's frames -21..-15 hold line-driver bits too). Per bit: the line (or
  line pair) whose sources determine it, with a real-dependence test (table takes both values; beats the
  bit's majority rate by >= 80 % of its error). 145 bits explained; holdout (train 230 specimens, test the
  rest): 46184 right, 241 wrong, 120 unseen source combos -> 99.48 %. Structure: lines I0..I14 -> frames
  13..15 (bytes stepping with the line index), I15..I29 -> left-column frames, I30..I37 -> frames -14/-13,
  I7/I8 also -9..-2 and 11/12. Almost every bit depends on ONE line's source; pairs are rare.
- tools/feat_solve.py: (-1, x) per LE = "LE used" (any output used), not "FF present" (comb-only LEs that
  drive outputs set it too); BLK_CLK_LIM_I5 used -> (11,35), (-18,35); BLK_CLK_BUF_I0 -> (18,30), (-17,30).
- tools/fuzz_vote3.py (comb -> LE_BUFFER vote at 3 LABs): LE n owns LE_BUFFER I<n> and I<n+1>; combout ->
  buffer I<m> sets (8, LEOFF[n] + m - n). (11, b) is ~90 % "FF present", ~96 % "FF drives the LE_BUFFER";
  neither is exact.
- Periphery block = 6 logical frames x 298 bytes with the CRAM frame layout and CRC-16 (logical bytes
  296/297, 594/595, ... are CRCs). rbf.fix_crcs()/check() now cover them; verified on all 1124 Quartus
  bitstreams (0 failures; fix_crcs is the identity on Quartus output).
- bl2_full model-only (work/bl2_full_model_only.rbf): periphery identical; 24 CRAM bits differ from Quartus:
  LAB 31: (-12,32) (-11,32) (1,30) (-13,45) (8,16) (8,17) (11,6) (11,13) (13,13) (14,12);
  LAB 32: (-13,4) (13,13) (13,21) (13,44) (14,12); 9 in the left column (frames 1837..1843);
  i.e. local-line bits whose source combination was never seen in training, the LAB-31 bits tied to the
  clock entering as data (BLK_CLK_LIM_I5 -> line I8), the (11, b) rule (2 LEs), one (8, .) buffer bit.

## Closing round (2026-11-26) — not yet byte-identical
- Training data: tools/fuzz_bv.py, the bl2 counter at 10 other LAB pairs (work/bv_*), added to
  li_joint.py / feat_solve.py / li_or.py.
- LAB clock via the control mux: LAB_CONTROL_MUX_I1 fed from local line I8 (BLK_CLK_BUF -> BLK_CLK_LIM ->
  I8 -> LAB_CONTROL_MUX_I1) sets (-12,32), (-11,32), (1,30) (feat_solve.py, now a feature).
- tools/li_or.py: line bits as an OR of (line, source) indicators (shared first stage). ACC 0.985:
  24 bits, holdout 99.27 %. Looser thresholds add bits but lose accuracy (0.95: 68 bits, 97.6 %).
- Row wrap fixed: rows use frame bytes 1..295 (295 per lane) before continuing on the next lane
  (rlabel.py; was 294 / from byte 2). Found with bl3 (row Y30 wraps): LUT 8 wrong -> 0, LIM 23 -> 0.
- Generalisation design bl3 (tools/blinky2_design.py bl3_full 38 30 38 31: LAB A below the LED LAB;
  clock tree by vote, fuzz/clock_tree3.json).
- Model-only vs Quartus (CRAM bits differ; periphery identical in both):
  bl2_full 25: left column 9 (line drivers of I15..I29), frame 8 LE-buffer select 5, frames 13-15
           (lines I0..I14) 5, frame 9 3, (11, b) 2, frames -14..-2 1.
  bl3_full 20: left column 11, frames -14..-2 2, frame 8 2, frames 13-15 2, frame 9 1, frames 19/21 2.
  Most are local-line bits whose value depends on more than one (line, source) pair, plus the LE-buffer
  select bits (frame 8) and the (11, b) rule.

## Structural round (2026-11-26) — routing constraints (.rcf)
- `quartus_cdb top --back_annotate=routing` writes top.rcf: the COMPLETE routing of every net
  (LOCAL_LINE / LE_BUFFER / R4 / C4 / LOCAL_INTERCONNECT hops, branch points, and the physical LUT input
  `route_port` for every destination). Re-fitting with ROUTING_BACK_ANNOTATION_FILE makes the fitter
  follow an edited .rcf; an illegal hop is reported ("Error on line number N in Routing Constraints
  File") and that fan-out is re-routed. Ordinary Quartus input/output -> clean-room controlled experiments.
  (STA reports only list nets on reported paths; the .rcf is the better label source.)
- tools/rcf_probe.py: move a LE_BUFFER -> LOCAL_INTERCONNECT hop to every other line and re-fit.
  Block (38,30) of bl3, 7 such hops: every move of LE_BUFFER I7 (line I31) and I15 (line I33) to any other
  line is illegal -> each own LE_BUFFER reaches exactly ONE local line of its LAB (fixed wiring:
  I1->I15, I3->I30, I7->I31, I12->I5, I15->I33, I20->I35, I22->I25 seen). So the (line, own LE_BUFFER)
  code is fixed per line; what varies is which of a line's legal sources (own LE_BUFFER, neighbour
  links, R4/C4) drives it. Next experiment: keep the line, change its source (move the driving net to a
  neighbour LAB / an R4 entry via the .rcf).
- (11, b) is not the clock source index (BLK_CLK_BUF_I*) nor "lowest register of each 4-LE group"
  (lowest: 556x0 / 4954x1, others: 442x0 / 2575x1) in this data.
- bl2_full / bl3_full model-only: unchanged this round (25 / 20 CRAM bits differ; periphery identical).

## .rcf source sweep (2026-11-26)
- tools/src_sweep.py: single-net designs (source FF at a chosen LE -> dest LUT L.N0 datab), complete routing
  from the .rcf, code = diff vs the same design with datab = 0. LAB (20,10): neighbour links are fixed
  wiring with a regular map: left LAB LE_BUFFER I0/2/4/8/10/12/... -> lines 15/16/17/18/19/20/...,
  I6 -> 31, I14 -> 33, I17 -> 34; right LAB LE_BUFFER I1/3/5/... -> lines 0/1/2/.../13.
  Every (line, source) sets a 2-bit code inside the line's own group: right-LAB sources (13, 4k) + (15, 4k);
  left-LAB sources (-19, b) + (-17, b') for lines 16..29, (-16, x) + (-14/-15, x') for 31/33/34;
  C4 sources frame 14 (+13); R4 sources frames -19/-17, -18 or -14. (Shared "first-stage" bits = the
  two halves of these 2-bit codes.)
- tools/force_probe.py: own-LAB and vertical hops forced with edited .rcf (label/branch_point) and re-fit;
  accepted pairs give codes, e.g. own I3 -> line 30: (-13,4); I5 -> 17: (-18,7)+(-17,7); I7 -> 31:
  (-16,11)+(-15,11); I12 -> 5: (13,21)+(14,20); I22 -> 25: (-18,50)+(-17,51); I27 -> 13: (13,60)+(14,61);
  I28 -> 29: (-18,66)+(-17,66); I30 -> 29: (-19,67)+(-17,67). Many pairs were rejected by the fitter
  (likely .rcf syntax when the pin branch shares the buffer, or the pair is not legal) — incl. the
  vertical links and own I1/I8/I11/I15/I19/I20 that bl2/bl3 use.
- tools/li_struct.py -> fuzz/li_struct.json: 46 (line, source) codes; 7 seen identical at >1 LAB, 1
  disagreeing (31|LE_BUFFER_I7 at (12,5): extra bits, probably a second net). Generator applies them (LI-S):
  bl2 8/8, bl3 8/8 right.
- Model-only vs Quartus: bl2_full 23 CRAM bits, bl3_full 19 (periphery identical). Left: OR-model local-line
  bits for the pairs whose code was not measured (bl2 6, bl3 2 wrong), the (11,b) rule (bl2 2), one frame-8
  buffer bit each, plus unmodelled bits of the vertical link and own I1/I8/I11/I15/I19/I20 lines.
- Next: fix the .rcf edit for the rejected pairs (avoid branch_point: give the pin its own source LE, so
  the forced net has a single branch), then sweep every own buffer and both vertical directions.

## Single-branch .rcf sweep (2026-11-26)
- tools/force2_probe.py: the source FF drives ONLY the dest LUT (single-branch net); its .rcf block is replaced
  by LE_BUFFER I<m> -> LOCAL_INTERCONNECT I<k> -> dest WITHOUT route_port (pinning the physical LUT input made
  most forced lines illegal: each line reaches only some LUT inputs). Diff vs the naturally routed design:
  bits that turn on = the forced pair's code; bits that turn off = the natural hop's code (also harvested).
  3 LABs ((20,10), (30,25), (12,5)): 20-22 of 88 candidate pairs legal per LAB (the rest: lines a buffer does
  not reach). Codes are 2-bit and LAB-relative, e.g. own I8->3 (13,13)+(14,12), I19->10 (13,44)+(14,45),
  I20->35 (-16,44)+(-13,45), I15->33 (-16,28)+(-15,28), I9->18 (-18,15)+(-17,14), I4->1 (13,4)+(14,4).
  Line 15 is the default selection: own I1, own I3, vertical (above) I30 -> 15 all have an all-zero code.
- fuzz/li_struct.json: 60 (line, source) codes, 22 seen identical at >1 LAB, 0 disagreeing (the old
  multi-branch force_*.json results are no longer used).
- Generator: structural codes win; the statistical joint/OR tables are skipped for lines with a structural
  code and never write element-plane frames (-1, 8, 9, 11) — that was where 6 of the OR errors came from.
  New rule: LAB with clocked FFs -> (-21, 64) = 0 (1 in every empty design; 0 in 1096/1147 clocked LABs).
- Model-only vs Quartus (periphery identical):
  bl2_full 9:  LAB 32 (-19,68) (-17,68) (-17,35); frames 1840/1841 byte 203 (outside the LAB windows);
               LAB 31 (8,17) unmodelled + (8,16) C2BUF wrong (LE-buffer select of the LED FF N2/N3);
               LAB 31 (11,13) (11,6) (11,b) rule wrong.
  bl3_full 11: LAB 30 (-18,12) (-17,12) (-17,35), LAB 31 (-18,68) (-17,68) (-18,35) (14,12), (8,16)/(8,17),
               LAB 30 (19,65) (21,65).
  The row-byte 68 bits sit just outside the 0..69 window the probes measured (the neighbouring row's
  share of a line group); frame 8/11 are the register-side LE-buffer select and the (11, b) bit.

## bl2_full model-only = Quartus, byte for byte (2026-11-26)
work/bl2_full_model_only.rbf is byte-identical to Quartus's bl2_full build (sha256 95c091a230fd55b4...),
built from decoded models only: the generator reads Quartus's report files for the design (placement, post-fit
LUT masks, routing hops) but never its bitstream (that is used only to score the model). Last steps:
- tools/force2_wide.py: force2 codes re-derived with a wide window (row bytes -12..82). Line 15 codes live in
  the previous row's bytes: own I1 -> 15 = (-18,-2)+(-17,-2); own I3 -> 15 = (-18,-1)+(-17,-1);
  vertical (LAB above) I30 -> 15 = (-19,-2)+(-17,-2) (tools/tied_probe.py, common to 3 LABs).
- Register driving its LE_BUFFER needs no select change (force2 src_bits empty) -> frame 8 = 0 for registers.
  Comb -> LE_BUFFER I<m> of LE n sets (8, LEOFF[n] + off), off = m-n for odd pair members and 1-(m-n) for
  even ones (mirrored like the LUT slots).
- (11, b) = clock-pair select: 0 when the FF is clocked straight from BLK_CLK_BUF in a LAB where some FF uses
  the LAB_CONTROL_MUX clock, else 1 (training data ~97 %; exact on bl2/bl3).
- LAB clock line i: direct FF clocking from BLK_CLK_BUF_I<i> sets (-17, 30+i) without, (-18, 30+i) with the
  clock also entering a local line (BLK_CLK_LIM_I<i>); neither if no FF is clocked directly.
- LAB with clocked FFs: (-21, 64) = 0.
bl3_full model-only: 5 CRAM bits left, all tied to its R4 / C4 entries (line 2 <- R4 I16 in LAB 30,
line 3 <- C4 I11 in LAB 31) and their wire drivers: LAB 30 (-18,12) (-17,12), LAB 31 (14,12),
LAB 30 (19,65) (21,65). Next: force2 with R4/C4 sources to get those codes.

## Open P&R prototype (tools/pnr/, 2026-11-26)
Verilog -> bitstream with no Quartus in the flow:
- `pnr.py`: Yosys generic synth (`synth -flatten; abc -lut 4`) -> pack (DFF joins the LUT on its D,
  else a route-through LUT) -> annealing placement over a vertical LAB stack -> per-LAB router
  (backtracking over LUT-input port permutations) -> design directory in the format
  `tools/blinky_gen.py` reads (extra.qsf placement, LUT masks as .vo defparams, hops as pips.json).
  The decoded bit models then write the RBF (`DESIGN=<name> TREE=clock_tree_pnr.json blinky_gen.py`;
  use the `*_model_only.rbf`; its "score" is against an empty-device placeholder and means nothing).
- Router hop types, each used only when both codes are decoded: own FF -> datac (FF_N{n+1}), LE local
  line (LOCAL_LINE_I{n/2}), own LE buffer I{n}/I{n+1} -> local interconnect line (li_struct.json),
  vertical neighbour buffer (down: LE N30 buffer I30 -> line 15; up: LE N0 buffer I1 -> line 29),
  then the line's LUT-input code (lim_codes_ll.json). Unused LUT ports are made don't-care in the mask.
- Fixed by what is decoded: LED0 only, from the FF of LE N2 in LAB (38,31) (fuzz/paths.json); clock
  from R8, every FF on BLK_CLK_BUF_I5; LABs (38,30..32) (`fuzz/clock_tree_pnr.json` = union of the
  two measured trees, no conflicts on their 9 shared entries).
- `simcheck.py`: cycle simulation of the emitted LE netlist (masks + routed ports, read back from the
  design directory) against the counter. `qcheck.py`: compiles the same LE netlist in Quartus with our
  placement as location assignments and compares every LUT function.

Results:
- cnt24 (24-bit counter, LED0 = c[23]): 31 LUTs/24 DFFs -> 31 LEs in 3 LABs, 156 hops, every LUT input
  has a code, 0 model conflicts -> work/pnr_cnt24_model_only.rbf (container checks OK).
  simcheck: 5000 cycles, 0 mismatches (97 routed inputs). qcheck: Quartus accepts the placement, LUT
  functions equal 31/31.
- Model generality check: same placement, Quartus routing, bit models vs Quartus's bitstream: 7 bits differ
  (2 CLOCK: clock.json "lab" entry (11,-2) lands in the row above, likely the (11,b) register bit of the
  LAB above, right for bl2's layout only; 5 unmodelled bits at frames 1840/1841/1845, column-edge frames).
  So pnr_cnt24_model_only.rbf may carry the same 2 CLOCK-bit errors; not board-tested (not loaded).
- Limits: one decoded link per direction between stacked LABs, tied to LE N30 (down) / N0 (up), so
  designs with more cross-LAB nets often don't place (burst.v: best cost one violation).
  Next: inter-LAB R4/C4 codes (tools/routing_model.py), input pins, the other LED paths, clock trees
  for any LAB, LAB-wide control signals (ena/clr), carry chains.

## Inter-LAB wires and the routing_model API (2026-11-26)
- tools/force3_probe.py: force any LAB-relative chain [(LE_BUFFER, dx, dy, m), (R4|C4|R24|C16, dx, dy, i), ...,
  (LOCAL_INTERCONNECT, 0, 0, k)] with an edited .rcf; bits that turn on = the chain's code (wide window).
  Findings: wires are fixed-wired into lines like LE buffers (C4 I11 at (x, y) reaches ONLY local line 3 of
  that LAB; all 14 other lines rejected); legality of an R4 index depends on the column (R4 I16 from own I7
  into line 2 legal at X38 and X30, not at X20/X26/X14/X34/X12) — wire indices are column-phase dependent,
  so wire codes must be keyed by the wire's own position, not just by the LAB. Partial chains (fitter to
  complete the rest) are rejected.
- fuzz/wire_codes.json: chain codes, so far 1: LE_BUFFER I7 -> R4 I16 -> line 2 = (-18,12)+(-17,12)+(14,9)
  (one LAB only). bl3's C4 chain (LE_BUFFER@0,-1 I31 -> C4 I11 -> line 3) is legal everywhere tried but its
  code does not show in a forced-vs-natural diff (natural route = forced); needs a base where the line is
  unused, which the fixed wiring makes hard.
- tools/routing_model.py — API for tools/pnr/ (keep stable):
    m = RoutingModel()
    m.lut(x, y, n, mask) / m.lut_input(dst, src) / m.local_line(x, y, k, src) / m.wire_chain(buf, wire, line)
    m.hops_to_bits([(a, b), ...]) -> ({(frame, byte, bit): value}, [unknown hops])
  Names as in Quartus timing/.rcf reports. Positions absolute (tools/rbf.py). Unknown hops are returned,
  never guessed. Element-plane rules (LE used, output/clock selects, (11,b), frame 8) and the clock tree
  are still applied by tools/blinky_gen.py.
  Self-check (python3 tools/routing_model.py <design dir>): bl2_full 1107/1107, bl3_full 1112/1112,
  bv_00 1105/1105, bv_05 1107/1107 routing bits equal to Quartus; unknown hops = clock tree, clock into a
  local line, and C4 chains.
- bl2_full model-only: still byte-identical. bl3_full model-only: 3 CRAM bits left, all from its C4 chain:
  LAB 31 (14,12) and LAB 30 (19,65) (21,65).
- Coverage: local lines from own LE_BUFFERs (~20 pairs), left/right neighbour links (~30), vertical links
  (2), sweep entries for several C4/R4 -> line hops at one LAB, one R4 chain. NOT yet: general LE_BUFFER ->
  R4/C4/R24/C16 driver codes and wire-to-wire continuations, per wire index and column phase.
- lfsr (24-bit XNOR LFSR, LED0 = s[23]): 1 LUT + 24 DFFs -> 24 LEs (23 route-through LUTs), 3 LABs,
  67 hops, 0 conflicts, every input coded -> work/pnr_lfsr_model_only.rbf. simcheck 5000 cycles 0
  mismatches; qcheck: placement accepted, the real LUT equal 1/1 (Quartus absorbs the 23 route-throughs).
- burst.v (counter + registered c[23]&c[21]): no legal placement with the decoded vertical links.
- FF power-up values: registers power up at 0; pnr.py refuses a Verilog initial value of 1
  (power-up high is not decoded), hence the XNOR LFSR.

## The 5 board-bisected bits (pnr_cnt24, 2026-11-26)
Board bisection (pnr_cnt24 at LABs (38,30..32), Quartus routing + our models did not run; these 5 bits fixed it):
- (1840,64,0) (1841,65,0) = LAB 31 (-18,67) + (-17,66): local line 29 driven by the VERTICAL link from the
  LAB below (LE_BUFFER I1 of (38,30)). li_struct had an EMPTY code for "29|LE_BUFFER@0,-1_I1" (the forced and
  natural routes were the same, so the force diff showed nothing). Measured against tied bases
  (force3 natural build vs datab tied to 0, source kept alive by a pin) at (20,10) (30,25) (12,6):
  common code (-18,67)+(-17,66) -> fuzz/vbelow_code.json, folded into li_struct.
- (1840,148,0) (1841,149,0) (1845,157,0) = LAB 32 (-18,53) + (-17,52) + (-13,44): the chain own LE_BUFFER I22
  -> R4 I11 -> local line 35 (driver (-18,53)+(-17,52), line (-16,45)+(-13,44)); force3 at (38,20) (38,10)
  (30,20) identical -> fuzz/wire_codes.json (applied by blinky_gen; routing_model.wire_chain).
- The 2 "(11,-2)" clock bits came from a stale clock.json "lab" entry ((11,-2) = 1 is N0's clock-pair select,
  set properly by the (11, b) rule); removed from blinky_gen.
Results: pnr_cnt24_q model-only == Quartus (byte-identical); bl2_full still identical; bl3_full 3 bits (C4 chain).
pnr_cnt24 / pnr_lfsr regenerated with OUR routing (tools/pnr/pnr.py): every local line they use has a 2-bit
structural code (incl. the vertical-below link, used by both). Lesson: an empty forced-probe code means
"not measured", not "all zero" — measure such pairs against a tied base.

## General inter-LAB decode, first attempt (2026-11-26) — random harvesting does not converge
- tools/wire_harvest.py: 200 naturally routed single-net designs (source FF -> LUT datab in another LAB of
  X30..41 x Y24..33), route from the .rcf, on-bits vs a base without the source/net, minus element-plane
  positions; per-hop codes by intersection with explained-bit subtraction; 80/20 hold-out.
- Result: 675 distinct hops (LE_BUFFER>C4 116, C4>R4 89, R4>LOCAL_INTERCONNECT 94, C4>LOCAL_INTERCONNECT
  62, R4>R4 57, C4>C4 50, LE_BUFFER>R4 40, R4>C4 34, C16 2), but only 12 occur twice even with relative
  keys (destination column exact, row phase y%4, source as offset). No held-out route is fully covered,
  so there is no accuracy figure; random pairs are too diverse (wire index x position) to repeat.
- Infrastructure in place for when codes exist: routing_model.wire_hop(a, b) (fuzz/wire_hops.json),
  hops_to_bits uses it; blinky_gen emits WIREHOP bits; tools/pnr/pnr.py routes through fully decoded
  chains (fuzz/wire_chains.json, CHAINS/REACH, "wire" option, wires as owned resources) and its placer
  treats LAB pairs with a decoded chain as connected (backup: tools/pnr/pnr.py.bak_wires).
- lfsr_slow still fails to place ("needs an undecoded inter-LAB path"): only 4 decoded chains.
- Next (targeted, should converge): enumerate the chains Quartus uses inside one column stack
  (x = 38, y = 26..34) — LE_BUFFER -> C4 -> LOCAL_INTERCONNECT between rows y and y +/- 1..4 — and
  replicate each relative chain with force3_probe at >= 3 rows of the same y%4 phase. That gives the
  router vertical reach of 4 rows with few distinct codes (C4 index x source buffer x line).

## Open P&R: input pins and LED1-7 (tools/pnr/io_probe.py, 2026-11-26)
Pins (DE0-Nano manual): KEY0 J15, KEY1 E1 (debounced, active low), SW0-3 M1 T8 B9 M15, LED0-7 A15 A13 B13
A11 D1 F3 B1 L3, clock R8, all 3.3-V LVTTL.
- Each pin has a fixed slot LE in LAB (38,30): inputs J15 E1 M1 T8 B9 M15 at N2..N12 (pin -> LUT port ->
  FF), LEDs A13 B13 A11 D1 F3 B1 L3 at N14..N26 (slot FF -> pin). LED0 keeps (38,31) N2/FF N3.
- Measured TOGETHER in one Quartus design (`io_probe.py --all`, work/io_all) so the pin routes don't
  collide: single-pin probes put E1, M1 and B9 all on local line I1. Bundle table fuzz/io_paths_all.json:
  166 CRAM + 120 periphery bits = the bits where the models differ from Quartus's build of io_all, with
  Quartus's values. Input routes (from top.rcf): J15 line 26, E1 3, M1 16, T8 9, B9 12, M15 11, all into
  LUT port datad. (fuzz/io_paths.json = single-pin probes; output entries there are contaminated by an
  undecoded cross-LAB route in the probe design; not used.) io_paths_all_lab32.json = an earlier bundle
  with the LED slots in LAB (38,32); not used (two LABs away from the inputs).
- pnr.py: `--pins file` ('port[bit] PIN'); every input pin gets an inserted register at its slot (+1
  cycle); an output driven by a design register gets that register placed at the LED slot (no extra
  cycle), else an output register is inserted; if that can't be placed, retry with insertion everywhere.
  When the bundle is used, all 13 slots are reserved and all six input lines are owned by their pins.
  emit.py = blinky_gen.py (model-only) + the whole bundle -> work/<name>_open.rbf.
- Placer: start temperature 2000 (PNR_T0) so the 500/1000 vertical-link penalties can be crossed;
  attempts PNR_ATTEMPTS (25).
Results (no Quartus in the flow; not board-tested):
- sw_led (LED0 = ~KEY0, LED1..4 = SW0..3 registered): 7 LUTs/10 DFFs -> 11 LEs, LABs (38,30),(38,31),
  15 hops, 0 conflicts -> work/pnr_sw_led_open.rbf. simcheck2 (vs Yosys netlist, random inputs, latency
  accounted) 4000 cycles 0 mismatches.
- key_toggle (KEY0 press toggles LED0): 4 LEs, 11 hops, 0 conflicts -> work/pnr_key_toggle_open.rbf.
  simcheck2 4000 cycles 0 mismatches.
- qcheck2: Quartus accepts our placement + pins; the real LUTs match (Quartus turns route-throughs into
  feeders or feeds the FF directly). Models + bundle on Quartus's own routing of the same placement are
  NOT byte-identical: the bundle drives all 13 pins (Quartus's build only the used ones) and Quartus
  routes pins differently per design. Bits outside the bundle's positions: key_toggle 1 ((1841,96,0)),
  sw_led 35 (long pin routes in far columns: Quartus chose other routes than in io_all).
Limits: one fixed slot per pin (all in LAB (38,30)); the bundle always configures all 13 pins (unused LEDs
are driven by empty slot FFs = 0, i.e. off); +1 cycle on inputs; LED0's path is always emitted by the
models even if unused; KEY1 (E1) is a clock-capable pin (route starts at CLK_BUFFER) but is used as data.

## Open P&R: power-up high and carry chains (2026-11-26)
Power-up high (`reg x = 1'b1`):
- There is no init bit: Quartus reports "NOT Gate Push-Back" and implements x = 1 as a power-up-0 register
  holding ~x (work/pu_hi: dffeas power_up "low", LUT computes ~x_next, the pin reads it as `.i(!x~q)`).
- pnr.py push_back(): such registers store ~x; the LUT on D is inverted (or an inverter added), every
  LUT reading it has that input inverted in its mask, copying registers read through an inverting
  route-through. An LED driven by it: the register sits at the LED slot and the pin inverts it.
- Output inversion in the I/O cell: one CRAM bit per LED (io_probe.py --inv / --invmap, three
  binary-coded builds): fuzz/io_out_invert.json: A15 (1869,295,0) A11 (1974,295,0) B13 (2265,295,0)
  A13 (2279,295,0), F3 (8,40,1) L3 (8,80,5) B1 (8,198,1) D1 (8,283,2).
Carry chains (arithmetic mode), from Quartus's own counter masks (work/ar_rtl, ar_rtl2):
- cin takes datac's place; datad is left unconnected (reads 1); combout = mask[8 + a + 2b + 4cin],
  cout = mask[a + 2b + 4cin]. Quartus alternates carry polarity along the chain counted from its start
  (LE i: cout inverted for odd i, cin inverted for even i >= 2), whatever the start position (chains starting
  at k = 0, 1, 3, 5, 9 all follow it), so there is no position-dependent inversion in the silicon.
- Chain runs N0 -> N30 in a LAB, then on into N0 of the LAB below (y - 1).
- CRAM: the only arithmetic bit is (-1, LEOFF[n] + (k even)) = 0 on every LE that takes a carry in (the
  LUT input-C select: datac vs cin); the chain's first LE keeps 1. Probes ar_a/ar_b/ar_c (WYSIWYG chains,
  with/without a LAB crossing) and ar_n (same places, normal mode) separate it from routing bits.
  A chain whose last LE is N30 changes block-level bits (-21, 64/63/56/22/21/14) in the LAB below: pnr
  never ends a chain at N30.
- pnr.py: Yosys keeps $alu as ALUKEEP (tools/pnr/alukeep.v), one arithmetic LE per bit (X/CO outputs
  must be unused); chains are placed first as contiguous runs (fixed members respected: a chain register
  can be an LED register); dataa/datab routed, cin not; masks from the semantics. PNR_PEEL=1 moves bit 0
  out of the chain like Quartus. emit.py clears the cin-select bit and picks the measured clock tree for the
  LAB rows that have registers (an unused LAB's row enable stays off).
- Quartus check: cnt18 (18-bit counter, pure chain, LED0 = c[17]) with our placement: models + chain bit on
  Quartus's routing are BYTE-IDENTICAL to Quartus's bitstream (Quartus swaps dataa/datab on its own routing).
- io_out31 bundle (io_probe.py --out31): LED1..7 at LAB (38,31) N4..N16, next to LED0 (N2), outputs only
  (111 CRAM + 86 periphery bits); pnr.py --bundle out31.
- --place file ('reg[bit] x,y,n') fixes registers; a chain follows a fixed member.
Demos (not board-tested):
- cnt25 (25-bit counter, LED0..7 = c[17..24]): 25 LEs = one chain (LUT-only flow: 31+ LEs for 24 bits)
  -> work/pnr_cnt25_open.rbf; simcheck2 0 mismatches. On Quartus's routing: 27 bits differ (Quartus routes
  the LED pins differently than in the io_out31 measurement).
- pu_rot (pattern 1010_1010 rotating on LED0..7 every 2^24 clocks ~0.34 s, three-stage 14+5+5 prescaler,
  four power-up-high registers): -> work/pnr_pu_rot_open.rbf, LED1/3/5/7 pins inverted. Fast variant
  pu_rot_s (3+2+2 prescaler, same structure) simcheck2: 6000 cycles (~46 rotations) 0 mismatches.

## Fix: pin bundles switched off clock rows (2026-11-26)
cnt25 (out31 bundle) was dark on the board. The bundles are residuals against the MERGED 3-LAB clock tree,
so they contained "row enable = 0" for LABs the probe design didn't clock: io_paths_out31 turns off
(1837,138,0),(1837,145,0) [tree2: LAB (38,32)] and (1837,5,0),(1837,293,1) [tree3: LAB (38,30)];
io_paths_all turns off the two LAB (38,32) bits. cnt25's chain starts in (38,32) -> no clock there.
emit.py now never takes clock-tree positions from a bundle (the design's own tree decides). Changed bits:
cnt25 2, pu_rot 4; sw_led and key_toggle (LABs 30/31 only, board-tested) byte-identical to before.
Still suspect in io_paths_out31: 4 entries at frames -18/-17 in LAB (38,31) block rows 8/12/13 are
local-line driver positions, probably corrections for the probe's own toggle ring rather than pin bits.
cnt25_led0 (two chains 17 + 8 bits, LED0 = bit 24 via the LED0 path, no bundle): Quartus check on its
routing = 1 bit off ((1869,126,0), the (11,b) clock-pair rule for Quartus's LAB_CONTROL_MUX clocking;
our own routing clocks every FF from BLK_CLK_BUF).

## Column-38 vertical chains (2026-11-26) — structure found, codes not yet exact
- tools/col_vert.py record: 108 natural single-net designs in column 38 (source 1..4 rows above/below
  rows 26..33, source LEs N2/N30): 101 use exactly LE_BUFFER -> C4 -> LOCAL_INTERCONNECT, 7 the direct
  vertical links. 38 distinct dest-relative chains; some appear at all 8 rows (phase-free), most at 2.
- Code measurement attempts:
  1. forced build vs a base without the source: 20-29 noisy bits (the source's pin input route differs
     per compile) — unusable;
  2. two re-fits of one compile with an alternative chain: no legal same-source alternative exists
     (each buffer/C4 is fixed-wired, other buffers belong to other LEs);
  3. (current) forced_iso: the source also drives a dummy LUT in its own LAB; variant = re-fit with the
     chain + dummy branch, base = same design with the dest input tied off, re-fitted with the SAME .rcf
     for every net. Per row 10-29 bits; intersection over rows gives cores such as C4 -> line 0 =
     (13,1)+(15,1), C4 driver bits at the source row (frames 19/22, db -280 = 4 rows up, -210 = 3 rows),
     plus (19,-2)/(21,-1) in almost every chain (a base artefact, not the chain).
     Leave-one-out over 27 chains with >= 4 rows: the training core is contained in the held-out row's
     diff in 114/133 cases (86 %); not exact, so no entry was accepted (fuzz/col_vert_38.json empty).
- Likely remaining noise: tying the dest input to 1'b0 lets Quartus simplify the dest LUT and its input
  muxes; next try a base where ld.datab is driven by another existing local signal (same LUT mask), and
  subtract the constant (19,-2)/(21,-1) artefact explicitly.
- Integration is ready: blinky_gen applies col_vert entries (COLV, chain + row phase), pnr.py expands them
  into CHAINS/REACH. lfsr_slow does not place/route yet (no accepted entries).
- 2026-11-26 later: accepted 12 column-38 chains into fuzz/col_vert_38.json: consistent in every
  leave-one-out fold after removing the constant base artefact (19,-2)/(21,-1) (115/133 folds contain the
  core; 12/27 chains pass all folds) AND every core bit is set in each natural Quartus build that used
  that chain (42 builds). Source offsets covered: dy = -1 (phases 0, 2), -2 (phase 3), -3, -4, +3, +4
  (phase-free). routing_model.wire_chain also serves these.
- lfsr_slow still has no routable placement in (38,30..32): the stack needs sources 1-2 rows ABOVE
  (only +3/+4 decoded) and the -1/-2 chains exist only for some row phases; widening the stack needs the
  clock tree of more rows (only (38,30..32) measured).
- 2026-11-26, more chains + clock trees: +2 accepted chains (source 1 row above, any phase; 2 rows above,
  phase 3) -> 14 in fuzz/col_vert_38.json, covering source offsets -4..+4 (some phase-limited).
  Clock trees: a union of single-FF per-row votes does NOT reproduce the measured stack tree (single-FF votes
  pick up output-path bits); pair-set votes do (as clock_tree_pnr.json was built). New:
  fuzz/clock_tree_38_29_30.json (pair vote, tools/clk_rows.py set) and fuzz/clock_tree_stack_29_31.json
  (= pair (29,30) + pair (30,31)). Stack (38,29..31) has only one undecoded LAB pair; lfsr_slow places
  there with cost 530 but is rejected: every decoded C4 chain starts at LE N2 or N30 (the recording used
  only those source slots), so only ~4 of 16 LEs per LAB can drive another LAB. lfsr_slow needs more.
- Next: record + force chains for all 16 source slots (each LE has its own two LE_BUFFERs, fixed-wired to
  different C4 wires) at dy = +-1, +-2 for the stack rows; ~16 x 4 chains x 4 rows, with the same
  leave-one-out + natural-build acceptance.

## Slow LFSR demo + --place fix (2026-11-27)
- pnr.py: a register named in --place is never absorbed into an LED slot (before: the absorption was
  overridden by --place but still recorded, so LED0 was driven by whatever register landed on its slot).
- lfsr_slow: prescaler chains a (17 bits, (38,32) N0 -> (38,31) N0) + b (6 bits, (38,31) N4..), tick
  registered at (38,31) N30 (down link), 7-bit XNOR LFSR (x^7 + x^6 + 1) in (38,30) N0..N12, l[0] at N0
  (up link) -> inserted LED0 register at (38,31) N2. 3 inter-LAB nets. -> work/pnr_lfsr_slow_open.rbf.
  simcheck2: fast variant (3 + 2 prescaler bits, same placement) 8000 cycles (~250 LFSR steps) 0 mismatches.
  Quartus check on its routing of the same placement: 1 bit ((1869,126,0), the (11,b) clock-pair rule
  under Quartus's own LAB_CONTROL_MUX clocking), same as the board-tested cnt25_led0.
- 2026-11-27 board: pnr_lfsr_slow_model_only.rbf (sha 18e5f4ad, first natiso pass, single-row C4 codes) ->
  LED0 steady ON. It used 3 UNVALIDATED C4 chains (29->30 C4 I3 -> line 6 @31? / 30->31 C4 I11 -> line 3 /
  31->29 C4 I12 -> line 13). Also found: natiso_accept had replaced 4 validated entries by single-row ones
  (fixed: validated entries win). New switch PNR_VALIDATED_ONLY=1 (pnr.py and blinky_gen.py) skips
  unvalidated col_vert entries. Bisection build: work/pnr_lfsr_slow_v_model_only.rbf (sha af240a0b) =
  lfsr_slow on (38,29..31) with validated hops only (C4 chain 29->31 = LE0m22_C40m10_LO0012, phase 3, plus
  the direct link 30->29 line 15). cnt24 on (38,29..31) does not route with validated hops only.
- Board: pnr_lfsr_slow_v (af240a0b, validated hops only) -> LED0 steady ON too. LED should start OFF
  (l[0] = 0 at power-up), so ON = stuck at 1 / wrong output value, not merely "not stepping".
  Bisection builds (validated hops only):
  * work/pnr_lfsr_slow_30_model_only.rbf (sha 20a24c07): lfsr_slow on the board-proven (38,30..32) tree
    (clock_tree_pnr.json); inter-LAB: direct links 30<->31 and the C4 chain 31 -> 30 (source 1 row above).
  * work/pnr_row29_model_only.rbf (sha 8052407a): work/pnr/row29.v, 23-bit prescaler in rows 30/31, its MSB
    sampled by ONE FF in row 29, re-registered at LED0; uses exactly the two inter-LAB hops of the failing
    validated build (direct 30 -> 29 line 15, C4 29 -> 31) and the (38,29..31) stack tree.
- 2026-11-27 ROOT CAUSE of all three lfsr_slow / row29 board failures: I delivered work/*_model_only.rbf
  (blinky_gen output). The carry-in bits (LUT input C on cin, one per carry-chain LE) are added only by
  tools/pnr/emit.py -> work/NAME_open.rbf. Every prescaler is a carry chain, so none counted.
  Board-proven cnt25_led0 was the _open file (it differs from its _model_only by 25 bytes).
  Regression check: old pnr_cnt25_led0 directory through the CURRENT emit/tables -> byte-identical to the
  board-proven rbf (tables/merge did not regress). Re-emitted (_open vs _model_only = carry bits only, 23-24 B):
  pnr_lfsr_slow_30_open.rbf (62d760fa), pnr_row29_open.rbf (e99caa3f, TREE=clock_tree_stack_29_31.json),
  pnr_lfsr_slow_v_open.rbf (742c1b93, same TREE). Rule: always ship NAME_open.rbf from emit.py; for
  stacks other than 30..32 pass TREE explicitly (emit's default is clock_tree_pnr.json).
- 2026-11-27 board (_open builds): pnr_row29_open (e99caa3f) blinks ~6 Hz = PASS (row-29 clock tree
  clock_tree_stack_29_31, C4 chain LE(0,2,31)->C4(0,-2,23)->line 6 phase 3, direct link 30->29 line 15 all
  board-proven). pnr_lfsr_slow_v_open (742c1b93, rows 29..31) switches irregularly ~6/s = PASS: lfsr_slow
  works through the fully open flow. pnr_lfsr_slow_30_open (62d760fa, rows 30..32) LED0 steady ON = FAIL.
- Build-1 failure: its only C4 hop is 31->30 = LE_BUFFER(0,+1,I2) -> C4(0,-3,12) -> line 13 (src N0-ish
  buffer I2 of (38,31), C4_X38_Y27_I12, LOCAL_INTERCONNECT_X38_Y30_I13). Its "validated" col_vert entry had
  bits = [] (EMPTY core): it passed leave-one-out + natural-superset trivially, so nothing was emitted ->
  no route on silicon. BOARD-SUSPECT. Three validated entries had empty cores; all now validated False +
  "suspect" (backup scratchpad col_vert_38_before_suspect.json); natiso_accept no longer validates an
  empty code. natiso measurements of that chain: dest 30 (phase 2) 10 bits + artefact
  [(-16,20)(-15,21)(0,-290)(13,60)(14,60)(15,-300)(19,-282)(19,-70)(22,-282)(22,-70)], dest 33 and dest 26
  differ (block-relative positions change with the row) -> not phase-free, not validated.
- 2026-11-27 rows 25..28 natiso pass finished (256 results). Acceptance: 209 chains, 0 validated, 174 disagree
  across rows. Even grouped by (chain, dest row phase): 0 agree, 223 disagree, 50 single -> per-row natiso
  codes are NOT reproducible between rows 4 apart (block-relative bit positions shift with the dest row, or
  the base still carries per-compile noise). col_vert_38.json: 180 entries, 11 validated (the 14 minus the 3
  empty-core suspects), +35 single-row unvalidated. Suspect chain LE(0,1,I2)->C4(0,-3,12)->line 13:
  measured codes at dests 26/30/33 are all non-empty and all different -> contradicts the empty
  "validated" entry; no confirmed code yet.

## Why natiso codes didn't repeat across rows — diagnosed + fixed (2026-11-27)
- Compile noise: NONE. Re-ran specimens (31->32 sn0, 30->31 sn2) with SEED 2 and 3 (col_vert.py natiso with
  CVN_TAG/QSEED env, test-only hooks): codes byte-identical to the default-seed runs. Codes are deterministic.
- Row normalisation (relbyte/LIN vs lab_grid.json): correct. Known-truth check: direct link LE(0,-1,1) ->
  line 29 yields exactly (-18,67)+(-17,66) at all 8 dest rows 25..32, across lane boundaries and phases.
- Cause: the codes carry deterministic DESIGN artefacts of the tie-off base that move with the dest row:
  (a) top-periphery output-pin routes (y->A15, z->B13): absolute lin < 24 (above row 33), e.g. (0,14) in
  400/496 results — in dest-relative coordinates they shift by 70 per row; (b) dest-side reshuffles (the dt
  input lands on another local line, LUT input-mux bits (-5..-8,-2)), different per row; (c) (19,-2)/(21,-1).
  Identity-across-rows acceptance therefore validated nothing. A per-row frequency filter over-strips (it
  removed the true (-17,66) at yd 32) — rejected.
- Fix (tools/natiso_accept.py rewritten): core = intersection over >= 3 dest rows of the cleaned codes
  (minus top periphery and (19,-2)/(21,-1)), leave-one-out (core of any n-1 rows == core), guard (no core
  bit in >= 40 % of all results at each of its rows), non-empty. Accepted entries: phase None,
  method "natiso-core" (all span >= 2 row phases).
- Result on existing rows 25..32 data (496 results, 209 chains, no new Quartus runs except the 4 seed
  builds): 38 accepted (166 have < 3 rows, 5 fail leave-one-out). col_vert_38.json: 214 entries, 48
  validated (38 natiso-core + 10 earlier). Cross-checks: the one earlier forced-build entry that overlaps
  (LE(0,-2,2)->C4(0,-1,0)->line 12) is identical; the board-suspect 31->30 chain LE(0,1,2)->C4(0,-3,12)->
  line 13 now has a 4-bit code (13,60)+(14,60)+(19,-70)+(22,-70) at rows 25/28/29/32 (was EMPTY).
  Note: the old validated LE(0,-1,2)->C4(0,0,0)->line 11 (phase 0) contains (-5,-2), a type-(b) artefact.
  Backups: scratchpad col_vert_38_before_core.json, natiso_accept.py.bak, col_vert.py.bak.
- Rebuild: work/pnr_lfsr_slow_30b_open.rbf (sha 8aab0d8be0e4e892), PNR_VALIDATED_ONLY=1, (38,30..32),
  clock_tree_pnr.json. The router did not use the 31->30 I12 chain; it uses 4 natiso-core chains (none
  board-proven): 31->30 LE I14->C4 Y27 I16->line 10 and LE I17->C4 Y27 I18->line 2; 30->31 LE I12->C4 Y31
  I4->line 1 and LE I19->C4 Y31 I8->line 4. 15 COLV bits emitted (= 3+4+4+4), lut_inputs_without_code 0.
- 2026-11-27 board: pnr_lfsr_slow_30b_open (8aab0d8b) LED0 steady ON = FAIL; its 4 natiso-core chains board-suspect.
  Checks:
  * Clock tree: all 13 clock_tree_pnr positions and all periphery bytes identical to board-proven
    pnr_cnt24_model_only.rbf -> not the clock.
  * 1->0 bits: for chains A-D and S, no consistent bit that the natural build clears vs the base
    (natiso only records 0->1; nothing missed on that side).
  * Structure vs S = (13,60)+(14,60) line select + (19,-70)+(22,-70) source driver: B (13,9)+(15,8) +
    (19,-29)+(21,-29), C (13,5)+(14,4) + (19,89)+(21,89), D (13,17)+(14,16) + (19,118)+(21,119): complete,
    no test-design residue. A (LE(0,1,I14)->C4(0,-3,16)->line 10) had ONE line bit (14,44): its second bit
    alternates with dest-row parity, (13,44) at odd rows, (13,45) at even rows; the intersection silently
    dropped it. Build 30b's A hop lands in row 30 (even) -> (13,45) missing -> line 10 half-selected.
  * natiso_accept fix: every row's leftover bits in the chain area (frames 12..22, |db| <= 400) must be a
    common artefact (>= 25 % of that row's results), else the chain is split by dest-row parity (each half
    >= 2 rows, stored as phase entries, method natiso-core-parity). Rerun: 52 phase-free + 6 parity-split
    chains; col_vert_38.json 228 entries, 62 validated. A now: even rows (13,45)+(14,44), odd rows
    (13,44)+(14,44), + (19,-47)+(21,-47).
  * pnr.py: PNR_COLV_ONLY="buf,c4,line" restricts column chains to one (bisection); backup pnr.py.bak_colvonly.
- Single-chain bisection builds (PNR_VALIDATED_ONLY=1, PNR_COLV_ONLY=<one chain>, PNR_NO_IO_RESERVE=1 = new
  opt-out: --place used to reserve the other pins' LE slots even for clk/LED0-only designs; --labs
  38,30:38,31:38,32). Prescaler 17-bit a + 6-bit b (b[5] toggles every 2^22 clocks), b[5] on the chain's
  source LE; each uses exactly one natiso-core chain + one board-proven direct link:
  * pnr_chA_open.rbf (eee53c49) ch_dn: b[5] (31 N14) -> A -> r30 (30 N0, line 10) -> up link I1 -> line 29
    -> LED reg. Row-30 code written: (13,45)+(14,44)+(19,-47)+(21,-47) (checked in the rbf).
  * pnr_chB_open.rbf (486cba79) ch_dn: b[5] (31 N16) -> B -> r30 line 2 -> up link -> LED.
  * pnr_chC_open.rbf (ac9c6d0e) ch_up: a in 32/31, tick t (31 N30) down link I30 -> line 15 (proven in
    pnr_row29), b in row 30, b[5] (30 N12) -> C -> LED reg (31 N2) line 1.
  * pnr_chD_open.rbf (1a3430f2) ch_up: same, b[5] (30 N18) -> D -> LED line 4.
  Expected each: LED0 square wave, period 2^23 / 50 MHz = 0.168 s (~6 Hz), starts off.
- 2026-11-27 board, single chains: chA PASS, chB PASS, chC PASS, chD (1a3430f2) FAIL (LED0 stays off).
  D = LE(0,-1,I19)->C4(0,0,8)->line 4, code (13,17)+(14,16)+(19,118)+(21,119), accepted from rows
  25,26,27,29 only (dest row 31 never measured). col_vert_38.json: D set validated=false + "board" FAIL note.
  D's code was NOT patched. chD2 used a different table entry for the same C4 wire -> line 4:
  LE(0,-1,I21)->C4(0,0,8)->line 4, code (13,17)+(14,16)+(19,119)+(22,119), measured at rows incl. 30/31.
  The line-select bits are the same; only the source-driver bits differ ((19,118)+(21,119) vs
  (19,119)+(22,119)), so D's driver half (I19) is the probable bad part (unproven).
  work/pnr_chD2_open.rbf (f538356e) = ch_up with b[5] at (38,30,20), PNR_COLV_ONLY=21,8,4 -> board PASS.
  Entries A/B/C/D2 now carry "board": "PASS ..." in col_vert_38.json (backup in scratchpad col_vert_38_before_Dfail.json).
- pnr.py: (1) the router's solve() could backtrack without limit on an LAB with no solution (first 30c run hung
  40+ min with an empty log). New PNR_SOLVE_BUDGET (default 200000 calls) aborts that placement attempt;
  backup pnr.py.bak_budget. (2) PNR_COLV_ONLY now takes a ';'-separated list of chains.
- Rebuild work/pnr_lfsr_slow_30c_open.rbf (cf756191165c0bab), PNR_VALIDATED_ONLY=1,
  PNR_COLV_ONLY="14,16,10;17,18,2;12,4,1;21,8,4" (board-proven only), (38,30..32), rbf.py OK. Cross-row
  hops: chain B (31 I17 -> C4 Y27 I18 -> 30 line 2), direct links 30 I1 -> 31 line 29 and 31 I30 -> 30 line 15
  (both board-proven). An unrestricted validated-only build picked 2 unproven chains (31 I2->C4 Y27 I12->line 13,
  30 I14->C4 Y31 I5->line 3) and was discarded. Expected: LED0 starts off, irregular ~6 steps/s, period 127 steps.
- 2026-11-27 line-11 entry with (-5,-2): LE(0,-1,I2)->C4(0,0,0)->line 11, phase 0 (dest rows %4==0), old method
  (rows 8,16,28,32), still validated=true. The natiso-core rerun did not accept or replace this chain (no
  method tag). Code: (-5,-2)+(13,9)+(13,48)+(14,8)+(14,48)+(19,69)+(22,69).
  Single-chain test work/pnr/ch_up32.v (dest row 32 because of phase 0; source I2 = the LED LE (31 N2) itself):
  LED reg r31 -> chain -> r32 (32 N30) -> proven down link I30 -> line 15 -> r31; r31 <= ~r32 on every b[8] edge.
  Prescaler a[13:0] (row 30) -> tick t (30 N0) -> proven up link I1 -> line 29 -> b[8:0] (row 31). The full
  placement is pinned in work/pnr/place/pnr_chL11.txt, because the annealer did not converge without it.
  PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=2,0,11 PNR_NO_IO_RESERVE=1.
  * work/pnr_chL11_open.rbf (98f06a08) writes all 7 bits.
  * work/pnr_chL11b_open.rbf (833387fd) is the same with (-5,-2) dropped (emit run with a temporary table edit,
    restored afterwards).
  Expected: chain OK -> LED0 starts off, steady ~6 Hz blink (toggles every 2^22 clocks). Chain dead -> LED0
  goes ON at the first b[8] edge and stays on.
- 2026-11-27 board: pnr_chL11_open (98f06a08, all 7 bits) PASS and pnr_chL11b_open (833387fd, without (-5,-2))
  PASS. Both start off, then blink steadily at ~6 Hz. So (-5,-2) is not part of the chain (test-design residue).
  col_vert_38.json: (-5,-2) removed from LE(0,-1,I2)->C4(0,0,0)->line 11 (phase 0), which is now marked board PASS
  (backup in scratchpad col_vert_38_before_L11pass.json).
  (-5,-2) is still in 16 other entries:
  * Validated (2): LE(0,-1,I4)->C4(0,0,1)->line 3, phase 0 and phase 2, rows 28,32. Same old method, likely the
    same residue, not yet board-tested.
  * Unvalidated single-row entries (14), not used by validated-only builds:
    19/8/12, 2/0/12, 27/10/11, 27/10/0, 17/6/11, 17/6/13, 19/7/3, 17/7/3, 8/14/13, 14/5/1, 21/8/12, 12/15/11,
    6/14/13, 23/8/12 (buffer/C4/line indices).

## Horizontal hops, columns 37/38/39 (2026-11-30) — tools/row_horiz.py, row_horiz_accept.py
- Method = column-38 natiso, generalised (tools/row_horiz.py, work/rhn_<xs>_<ys>_<xd>_<yd>_<sn>/): source FF at
  (xs, y, sn+1) -> dest LUT (xd, y, N0).datab + dummy load in the source LAB; base = dest input tied off, every route
  pinned by the natural .rcf. Diff window spans both columns' frames; code relative to (CB[xd], dest row). Default
  fitter only (no QFAST; results carry "qfast").
- Pilot (56 specimens, rows 30/31, 4 source slots): ADJACENT LABs ALWAYS use direct links
  (LE_BUFFER(+-1,0) -> LOCAL_INTERCONNECT), never R4. R4 appears only from 2+ columns away (36/35/40 -> 38:
  LE_BUFFER -> R4 -> line); those R4 chains vary per row and slot (few repeats), not yet accepted.
- Direct-link codes are just the 2 dest line-select bits: into 38 from the left (-19,a)+(-17,b) (= li_struct's
  first two bits), into 37 from the right (13,a)+(15,b). No source-side bit.
- li_struct.json's horizontal entries carry 3-4 more bits (-16,2)(-15,3)(8,0)(15,17); Quartus never sets them in any
  natural 37->38 build (nat and base checked) -> artefacts of that experiment. With PNR_HORIZ, blinky_gen uses the
  measured row_horiz code for such a (line, source) instead.
- Acceptance (tools/row_horiz_accept.py XD -> fuzz/row_horiz_<XD>.json): natiso_accept rules keyed by absolute
  source column; LOO tolerates bits that are row-common artefacts (>= 40 % of that row's results), needed for the
  column-37 artefact (23,-2)+(25,-1) which is absent at row 29 only. R4 chains also need a non-line-select bit.
  Data: rows 28..32 (both parities, incl. 30/31/32), 16 source slots, 37<->38: 192 results.
  Accepted: into 38 from 37: 11 hops; into 37 from 38: 13 hops (all phase-free, all 5 rows). Rejected 8 for
  "unexplained local residue" (the dt line moves at row 29 etc.; conservative).
- pnr.py: PNR_HORIZ=1 (default off) loads validated row_horiz entries into CHAINS/REACH and drops li_struct
  horizontal options; PNR_HORIZ_ONLY="xs,xd,buf,line;..." restricts them. PNR_CLKLINE="x,y:i;.." sets a LAB's clock
  line (default I5) - needed because Quartus's tree builds do not always use I5 (lset 37:32 used I3).
  blinky_gen.py: PNR_HORIZ adds row_horiz entries to COLV; measured TREE tables are now re-applied last (they win
  over LAB-relative rules; prior builds had no such conflicts, so they are unchanged).
- Clock trees outside column 38: clk_rows.py lset "x:y,.." (set vote over LABs of several columns). The vote
  drops pin-independent clock bits, and column-37 LAB rules land in the spine frames 1836/1837 between columns
  37 and 38 (FEAT (18,30) "BLK_CLK_BUF_I0" clears (1837, row db 30), Quartus keeps 1; LABCLK-like (1836,..)=0 is
  missed). tools/tree_gap.py adds, for the tree's own LAB set, the Quartus tree build's values in frames 1836/1837
  where our rbf differs (table "R8_gap_frames"). (Frames 1833..1835 are column 37's own frames df 14..16 - not spine.)
  Check: all frames 1210/1212/1216/1835..1837 of the final rbfs equal the Quartus tree build of the same LABs+lines.
- Board tests (PNR_HORIZ=1 PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=99 (no vertical chains) PNR_NO_IO_RESERVE=1):
  * work/pnr_hzA_open.rbf: work/pnr/hz_in.v, prescaler (17-bit a + 6-bit b, one carry chain each) entirely in
    (37,32)/(37,31) (only dedicated carry between them), b[5] (37,31 N12) -> ONE hop LE_BUFFER(37,31) I12 ->
    (38,31) line 20, code (-19,23)+(-17,23) -> LED register (38,31). TREE=clock_tree_L37x32_37x31_38x31.json,
    PNR_CLKLINE="37,32:3". simcheck2 0 mismatches; qcheck2: Quartus routes the same hop, no difference at the hop
    (clock area differs: Quartus clocks its own build on other lines).
  * work/pnr_hzB_open.rbf: work/pnr/hz_out.v, prescaler in (38,32)/(38,31), b[5] -> (38,31) I15 -> (37,31) line 7
    (13,28)+(15,28) -> r (37,31 N6) -> route-through N28 -> I29 -> (38,31) line 28 (-19,62)+(-17,62) -> LED reg.
    TREE=clock_tree_L38x32_38x31_37x31.json (all I5). simcheck2 0; qcheck2: Quartus picks the same two hops,
    models vs Quartus 1 bit = (1869,126,0), the known clock-pair bit (as board-proven cnt25_led0).
  Expected each: LED0 starts off, steady ~6 Hz square wave (period 2^23 / 50 MHz = 0.168 s). hzB needs both hops;
  interpret it after hzA (hzA FAIL + hzB FAIL -> suspect the column-37 clock first).
- 2026-11-30 board (SRAM): pnr_hzA_open PASS and pnr_hzB_open PASS (both start off, steady ~6 Hz). Board-proven:
  hops (37,31) I12 -> (38,31) line 20, (38,31) I15 -> (37,31) line 7, (37,31) I29 -> (38,31) line 28 (entries carry
  "board": "PASS ..."), the column-37 clock trees with the spine-frame gap bits, PNR_CLKLINE (37,32 on I3), and the
  column-37 carry chain across rows 32 -> 31. First open-flow logic outside column 38.
- 2-column lfsr_slow: work/pnr_lfsr2c_open.rbf (sha256 35add2768ae364eb...), work/pnr/lfsr_slow.v unchanged,
  place work/pnr/place/pnr_lfsr2c.txt: prescaler a (37,32 N0 -> 37,31 N0), b + eb + t2 in (37,31), t2 at N12 ->
  board-proven hop I12 -> (38,31) line 20 (the only inter-LAB net), LFSR l[6:0] in (38,31) N4..N16, LED reg N2.
  PNR_CLKLINE="37,32:3" PNR_HORIZ=1 PNR_HORIZ_ONLY=37,38,12,20 PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=99
  PNR_NO_IO_RESERVE=1, TREE=clock_tree_L37x32_37x31_38x31.json (same LAB set/lines as hzA; spine frames = tree build).
  simcheck2 6000 cycles 0 mismatches; rbf.py OK. Expected: LED0 starts off, switches irregularly ~6 steps/s
  (period 127 steps), like the board-proven pnr_lfsr_slow_v_open.
- 38<->39 (rows 28..32, 16 slots, 160 results): accepted into 38 from 39: 8 hops, codes (13,a)+(15,b); into 39 from
  38: 14 hops, codes (-19,a)+(-17,b) (two into lines 33/34 use (-16,a)+(-14,b)). Direct-link codes are the SAME
  for 37->38 and 38->39 (and 38->37 and 39->38) wherever both were accepted: column-independent, depend only on
  direction, buffer and line. Totals: fuzz/row_horiz_37.json 13, row_horiz_38.json 19, row_horiz_39.json 14 = 46.
  Sha256 of the board-passed files: hzA 50abc7c35c227854..., hzB e903428d2d43d756....
- work/pnr_hzC_open.rbf (sha256 559fe9aa75990d7e...): hz_in.v with the prescaler in (39,32)/(39,31), b[5] (39,31) ->
  hop I24 -> (38,31) line 12, code (13,56)+(15,57) -> LED reg. TREE=clock_tree_L39x32_39x31_38x31.json (+1 spine
  gap entry (1837,158)), PNR_CLKLINE="39,32:3". simcheck2 0; spine frames = tree build; qcheck2: Quartus picks the
  same hop; 7 differing bits, all clock (1837 row 32, (1841,96)) because Quartus clocks its own build of (39,32) on
  I5. Expected: LED0 starts off, steady ~6 Hz.
- R4: not decoded yet. Natural R4 use needs sources 2+ columns away; pilot chains (36/35/40 -> 38) mostly differ
  per row/slot, so they need a larger per-chain specimen set (or forcing by .rcf).
- 2026-11-30 board: pnr_hzC_open (559fe9aa) PASS (hop (39,31) I24 -> (38,31) line 12 and tree L39x32_39x31_38x31 board-proven). pnr_lfsr2c_open (35add276) FAIL: LED0 does not blink; hzA reloaded after it still PASS.
- lfsr2c FAIL (LED0 steady OFF) diagnosis: the XNOR LFSR's all-zero power-up state is valid (it steps to 1), so OFF
  = the LFSR never steps = t2 never fires. Cause, found by qcheck2 (Quartus refuses the netlist, Error 14038 "LUT_MASK
  dependent on unconnected input ports"): pnr gave the FIRST LE of carry chain b ((37,31) N14, b[0]) its own FF
  on datac (mask 5AA0 = dataa + datac). pnr allowed datac for arith LE i==0; hzA/hzB had the same chain start on
  dataa/datab (6688) and passed. Not the horizontal hop (same hop, same tree as hzA). The same datac-on-chain-start
  is in pnr_chD (board FAIL, blamed on chain D's driver bits) and NOT in chD2 (PASS). So chain D's code
  (LE(0,-1,I19)->C4(0,0,8)->line 4) is probably fine; re-test it with a fixed build before re-validating.
  Also in pnr_pu_rot / pnr_pu_rot_s (not board-tested here).
- Fix: pnr.py arithmetic LEs use dataa/datab only (PNR_ARITH_DATAC=1 restores the old set; backup scratchpad
  pnr.py.bak_arithc). Rebuild work/pnr_lfsr2d_open.rbf (sha256 e75aecd219b8724b...), same place file and env as
  lfsr2c: b[0] now on dataa/datab, only inter-LAB net = board-proven hop I12 -> line 20. simcheck2 6000 cycles 0;
  rbf.py OK; qcheck2: Quartus accepts every cell, takes the same hop, 6 differing bits all column-37 clock spine
  (1836, row 32; Quartus clocks its own build on other lines, as in hzA). Expected: LED0 starts off, then switches
  irregularly ~6 steps/s (period 127 steps).
- Chain D re-test: work/pnr_chD3_open.rbf (sha256 7ebd2b1681600b29...), fixed pnr.py (no datac on arithmetic LEs).
  The original ch_up.v layout no longer routes (b[0] at (38,30) N8 cannot read its own local line I4 on
  dataa/datab), so work/pnr/ch_upD.v sources the chain from a plain register s <= b[5] pinned at (38,30) N18
  (buffer I19); b chain (38,30) N2..N12, t at (38,31) N30 -> proven down link -> line 15.
  PNR_COLV_ONLY=19,8,4 PNR_NO_IO_RESERVE=1 (no PNR_VALIDATED_ONLY: D is validated=false), place
  work/pnr/place/pnr_chD3.txt, default tree clock_tree_pnr.json. Cross-row hops: chain D LE(38,30,I19) -> C4 X38 Y31
  I8 -> (38,31) line 4 (bits (13,17)(14,16)(19,118)(21,119), same as chD) and the proven down link. simcheck2 0;
  rbf.py OK; qcheck2: Quartus accepts every cell (it routes its own build via C4 I7 -> line 13, so the 4 non-clock
  differences are that chain's, plus the known (1869,126,0)). Expected: LED0 starts off, steady ~6 Hz.
  PASS -> chain D's code is good and chD failed only because of the datac bug; restore validated=true.
- 2026-11-30 board: pnr_chD3_open (7ebd2b16) PASS. Chain D LE(0,-1,I19)->C4(0,0,8)->line 4 is validated again with board PASS in col_vert_38.json (backup scratchpad col_vert_38_before_D3.json); the old chD FAIL was the datac-on-carry-chain bug, not the chain code.

## Column-37 vertical chains (2026-11-30) — col_vert.py natiso 37, natiso_accept.py 37
- natiso run X=37, dest rows 29..32, dy +-1/+-2, 16 slots: 240 results, 197 distinct chains. Column-37 C4 chains often
  use C4 wires of column 36 (e.g. LE(0,-1,I22) -> C4(-1,0,8) -> line 32).
- Per-column artefacts re-checked: column 37's constant base artefact is (23,-2)+(25,-1) (= 38's (19,-2)/(21,-1)
  shifted by the 4 spine frames); per-row dt/pin artefacts as in 38. natiso_accept.py: ART per column, residue
  window frames -25..26 outside column 38 (C4 in the left neighbour), LOO tolerates row-common artefacts outside
  column 38 (column-38 behaviour unchanged; backup scratchpad natiso_accept.py.bak_x37). Do NOT rerun it for 38
  without carrying board notes (it recomputes natiso-core entries).
- fuzz/col_vert_37.json: 4 accepted (190 chains seen at < 3 rows -> need dest rows 25..28/33 for more):
  direct link LE(0,-1,I1) -> line 29 (-18,67)+(-17,66) (= column 38's, board-proven there), rows 29-32;
  LE(0,-1,I22) -> C4(-1,0,8) -> line 32 (-16,20)(-16,119)(-15,21)(-15,119), rows 29-31;
  LE(0,-2,I22) -> C4(-1,-1,8) -> line 19 (-19,18)(-17,18)(-16,189)(-15,189), rows 29-32;
  LE(0,1,I9) -> C4(-1,-3,15) -> line 24: ONE line-select bit (-19,47) only -> set validated=false (suspect: the
  second bit probably alternates with row parity, as chain A).
- Board test work/pnr_v37_open.rbf (sha256 10827a64491139194b29...): work/pnr/v37.v, 20-bit counter (37,31) N14 ->
  (37,30) N20 + 3-bit LUT divider in (37,30); d2 at (37,30) N22 -> ONE vertical hop LE I22 -> C4 X36 Y31 I8 ->
  (37,31) line 32 -> r (37,31) N12 -> board-proven I12 -> (38,31) line 20 -> LED reg. Place
  work/pnr/place/pnr_v37.txt; PNR_HORIZ=1 PNR_HORIZ_ONLY=37,38,12,20 PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=22,8,32
  PNR_NO_IO_RESERVE=1; TREE=clock_tree_L37x31_37x30_38x31.json (all I5; + tree_gap). Checks: hop bits written;
  spine frames = tree build; simcheck2 6000 cycles 0 (divider not reached); rbf.py OK; qcheck2: Quartus accepts all
  cells and routes the SAME vertical chain and horizontal hop, 13 differing bits all clock (1836/1837 + (1841,98)).
  Expected: LED0 starts off, steady ~6 Hz (period 2^23 clocks).
- 2026-11-30 board: pnr_v37_open (10827a64) PASS. Board-proven: column-37 chain LE(0,-1,I22) -> C4(-1,0,8) -> line 32 (C4 of column 36) and tree clock_tree_L37x31_37x30_38x31.json. natiso_accept.py now keeps 'board' notes when it recomputes an entry (see below).
- Column 37, dest rows 25..33 (natiso 528 results, 221 chains): natiso_accept 37 -> 29 cores. Fixes (X != 38 only):
  * a core needs exactly 2 bits in the dest row band (0 <= db < 70) = the line select; 1 bit = partner probably
    alternates with row parity (chain A) -> kept with validated=false + "suspect" (13 entries, e.g. (-19,14) alone);
  * rows of one parity only (e.g. 25/29/33, all phase 1) -> one entry per observed phase, not phase-free;
  * entries with a "board" note are never dropped by a recompute (the board-proven I22 -> C4(-1,0,8) -> line 32 has
    the identical 4-bit code at rows 25,26,27,29,30,31,33 but was rejected for dt-line residue at 25-27 and was
    deleted by the first rerun; restored by hand with its board note).
  fuzz/col_vert_37.json: 32 entries, 19 validated (1 board PASS).
- Board test work/pnr_v37b_open.rbf (sha256 83e2c64e1f7f2338...): work/pnr/v37b.v, 19-bit counter (37,31) N14 ->
  (37,30) N18 + 4-bit LUT divider; d3 at (37,30) N20 -> ONE vertical hop LE I20 -> C4 X36 Y31 I7 -> (37,31) line 28,
  code (-18,63)+(-17,62)+(-16,112)+(-13,112) (rows 26,27,30,31, phase-free) -> r (37,31) N12 -> proven I12 ->
  (38,31) line 20. Same LAB set/tree as v37 (board-proven). PNR_COLV_ONLY=20,7,28, place work/pnr/place/pnr_v37b.txt,
  other env as v37. Checks: hop bits written, spine frames = tree build, no datac on arithmetic LEs, simcheck2 0,
  rbf.py OK, qcheck2: Quartus routes the same vertical chain and horizontal hop; 19 differing bits all clock
  (spine 1836/1837, (37,31) clock-line selects, (1841,98)). Expected: LED0 starts off, steady ~6 Hz.

- 2026-12-01 board: pnr_v37b_open.rbf (83e2c64e) PASS, LED0 off then steady ~6 Hz: column-37 chain LE(0,-1,I20) -> C4(-1,0,7) -> line 28 board-proven (marked in fuzz/col_vert_37.json).

## lfsr_slow over columns 37/38 with a vertical + horizontal hop (2026-12-01)
- work/pnr_lfsr2v_open.rbf (sha256 2b02f1eebeb0a57c...): work/pnr/lfsr_vh.v (lfsr_slow with t1 registered), place
  work/pnr/place/pnr_lfsr2v.txt: a (37,31 N16 -> 37,30), ea + t1 in (37,30), t1 at N20 -> LE I20 -> C4 X36 Y31 I7 ->
  (37,31) line 28 (v37b chain); b + eb + t2 in (37,31), t2 at N12 -> I12 -> (38,31) line 20 (hzA hop); LFSR l[6:0] in
  (38,31) N4..N16, LED reg N2. PNR_HORIZ=1 PNR_HORIZ_ONLY=37,38,12,20 PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=20,7,28
  PNR_NO_IO_RESERVE=1, TREE=clock_tree_L37x31_37x30_38x31.json + tree_gap. Spine frames = tree build, simcheck2
  6000 cycles 0, rbf.py OK. qcheck2 pending (Quartus slots held by natiso 39).
- 2026-12-01 board: pnr_lfsr2v_open (2b02f1ee) PASS: LED0 off, then irregular ~6 steps/s. Both hops and the tree were
  already board-proven; first open-flow design using a vertical AND a horizontal inter-LAB hop.
- lfsr2v qcheck2: Quartus accepts every cell; it takes the same vertical C4 (X36 Y31 I7) but lands on (37,31) line 27
  instead of 28, plus the same horizontal hop. Models-on-Quartus-routing vs Quartus: 4 bits, (1803,19)(1806,19)
  (1810,107)(1816,106) = the line-27 vs line-28 choice; nothing else.

## Column-39 vertical chains (2026-12-01) — col_vert.py natiso 39, natiso_accept.py 39
- natiso X=39, dest rows 25..33, dy +-1/+-2, 16 slots: 528 results (rows 32/33 fewer), 226 chains.
- Column 39 has NO (19,-2)/(21,-1). Its constant base artefact lies in column 38's frames 19/20 (= 39's -16/-15):
  (-16,-1)+(-15,-1) at dest rows 25,26,27,30,31 and (-16,2)+(-15,3) at rows 28,29,32,33 (64/64 at every row).
  natiso_accept.py: ART for X == 39 = these 4 bits (backup scratchpad natiso_accept.py.bak_x39).
- natiso_accept 39: 11 cores (172 < 3 rows, 26 leave-one-out, 17 residue). fuzz/col_vert_39.json 12 entries,
  8 validated, 4 suspect (one line-select bit). Codes match column 38's where both exist, e.g.
  LE(0,-1,I12)->C4(0,0,4)->line 1 = (13,5)(14,4)(19,89)(21,89) = column-38 chain C (board-proven there).
- Board test work/pnr_v39_open.rbf (sha256 42456b45b4fc6c04...): work/pnr/v39.v. 14-bit counter + e + toggle d3 in
  (39,32) (d3 at N0); ONE vertical hop LE(39,32) I0 -> C4 X39 Y28 I12 -> (39,31) line 12, code (13,57)(14,57)(19,-70)
  (21,-70) (phase-free, rows 25,28,29,32); in (39,31) each d3 toggle increments b[8:0]; r <= b[8] at N24 -> board-
  proven I24 -> (38,31) line 12 -> LED. LAB set + tree = board-proven hzC (clock_tree_L39x32_39x31_38x31.json,
  PNR_CLKLINE="39,32:3"). Place work/pnr/place/pnr_v39.txt; PNR_HORIZ=1 PNR_HORIZ_ONLY=39,38,24,12
  PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=0,12,12 PNR_NO_IO_RESERVE=1. Checks: hop bits written, spine frames = tree
  build, no datac on arithmetic LEs, simcheck2 40000 cycles 0 (b steps covered), rbf.py OK. qcheck2: Quartus accepts
  all cells, same horizontal hop, but its own vertical choice is LE I1 -> C4 X38 Y28 I12 -> line 28; 11 differing
  bits = that chain's 4 ((1874,68)(1876,68)(1877,201)(1878,201)) + clock (1837 row 32, (1841,96)), as hzC.
  Expected: LED0 starts off, steady ~6 Hz (period 2^23 clocks).
  (A tree for 39:31,39:30,38:31 was also built, fuzz/clock_tree_L39x31_39x30_38x31.json, unused/unproven.)

## Column-37 2-rows-below chain test (2026-12-01)
- work/pnr_v37d_open.rbf (sha256 1f60988e53431e6a...): work/pnr/v37d.v (= v37b with the counter in (37,30) N0.. ->
  (37,29), divider in (37,29)); d3 at (37,29) N22 -> ONE vertical hop LE I22 -> C4 X36 Y30 I8 -> (37,31) line 19,
  code (-19,18)(-17,18)(-16,189)(-15,189) (accepted at all 9 rows 25..33) -> r (37,31) N12 -> proven I12 -> (38,31)
  line 20. NEW tree fuzz/clock_tree_L37x31_37x30_37x29_38x31.json (clk_rows lset; Quartus uses I5 everywhere) +
  tree_gap (6 entries); not board-proven. Place work/pnr/place/pnr_v37d.txt; PNR_HORIZ_ONLY=37,38,12,20
  PNR_COLV_ONLY=22,8,19, other env as v37. Checks: hop bits written, spine frames = tree build, simcheck2 0, rbf OK;
  qcheck2: Quartus routes the SAME vertical chain and horizontal hop; 13 differing bits all clock (1836/1837, (1841,98)).
  Expected: LED0 starts off, steady ~6 Hz. FAIL -> suspect the new tree first (LAB 37,29).
- 2026-12-01 board: pnr_v37d_open (1f60988e) PASS (LED0 off, then steady ~6 Hz). Board-proven: column-37 chain LE(0,-2,I22) -> C4(-1,-1,8) -> line 19 (marked in col_vert_37.json) and tree clock_tree_L37x31_37x30_37x29_38x31.json.
- 2026-12-01 board: pnr_v39_open (42456b45) FAIL (LED0 no blink; board re-checked with hzA PASS). Chain LE(0,1,I0)->C4(0,-3,12)->line 12 set validated=false + board FAIL in col_vert_39.json. Its per-row natiso codes are identical at rows 25/28/29/32 (no parity bit visible), but dest row 31 (phase 3) and row 30 were never measured for it; cause open.
- Alternative work/pnr_v39b_open.rbf (sha256 61b9aea0e049ef60...): work/pnr/v39b.v = v39 rebalanced (11-bit counter c +
  e + toggle d3 in (39,32); 12-bit b counting d3 toggles + e2 + r in (39,31); period 2^23). Vertical hop: d3 (39,32) N2
  -> LE I3 -> C4 X38 Y28 I13 (column-38 C4) -> (39,31) line 28, entry LE(0,1,I3)->C4(-1,-3,13)->line 28, code
  (-19,63)(-17,63)(-16,-63)(-13,-63), phase-free, rows 25,26,29,30 (both parities; this is also the C4 wire
  Quartus chose for v39). Then the proven I24 -> (38,31) line 12. Same board-proven tree/LAB set as hzC.
  Fully pinned placement work/pnr/place/pnr_v39b.txt (annealer kept splitting the counters across LABs otherwise).
  PNR_COLV_ONLY=3,13,28, other env as v39. Checks: hop bits written, spine frames = tree build, no datac on arith,
  simcheck2 20000 cycles 0, rbf.py OK. qcheck2: Quartus accepts all cells and uses the SAME source buffer I3 and
  C4 X38 Y28 I13 (it lands on line 29, we on 28) and the same horizontal hop; 14 differing bits = clock (1837,
  (1841,96)) + the line 28/29 choice and LUT-input selects. Expected: LED0 off, then steady ~6 Hz.
- 2026-12-01 board: pnr_v39b_open (61b9aea0) FAIL (LED0 no blink). Two column-39 vertical chains fail (v39 line 12, v39b
  line 28 via column-38 C4), while hzC (same LAB set + tree) passes.
- Diagnosis without board time:
  * qcheck2 "models on Quartus's routing vs Quartus" in the column 38/39 window: v39 = exactly Quartus's own chain
    (I1 -> C4 X38 Y28 I12 -> line 28: (-19,63)(-17,63)(-16,-70)(-15,-70)), which our table lacks; v39b = Quartus's own
    line-29 landing ((-19,67), driver (-16,-63)(-13,-63)) plus (-12,54)(-3,55)(8,31)(11,55). So no evidence that the
    line-28 select or the C4 driver bits we wrote are wrong: Quartus's line 28 from a column-38 C4 is (-19,63)+(-17,63),
    the same bits v39b wrote; Quartus's driver for C4 X38 Y28 I13 from I3 is (-16,-63)+(-13,-63), the same as ours.
  * Quartus's select of line 29 from C4 X38 Y28 I13 is ONE bit, (-19,67) (scan of frames -20..-13, db 0..69 vs v39_q).
    In v39b our own buffer I30 -> line 29 used (-19,67)+(-17,67) (li table) for another net.
  * LIM (LUT-input) codes: fuzz/lim_codes_ll.json is one LAB-relative table (bits at frames -10..-2 of the LAB's
    CB, samples from work/rt_*/lb_*), not measured per column. hzC proved it in column 39 only for lines fed by
    the LAB's own LE buffers (lines 1,3,5,15,30-34). Lines fed by C4 (12, 28) into column-39 LEs on datab
    (v39: N22/N28.datab, v39b: N26/N30.datab) have never been seen working in column 39. Quartus reads the C4 line
    on datad (N26/N30.datad in v39b_q). That is still a suspect.
  * The 4 extra v39b/v39c Quartus bits (-12,54)(-3,55)(8,31)(11,55) appear only when Quartus's sinks are N26/N30.datad
    from line 29 (not in v39m_q). Unexplained so far; they may belong to that datad use.
- Bisection builds (same board-proven tree/LAB set as hzC, PNR_CLKLINE="39,32:3", PNR_HORIZ_ONLY=39,38,24,12):
  (a) work/pnr_v39m_open.rbf (sha256 743170b25511e87a...): work/pnr/v39m.v, 13-bit counter + e + toggle d3 in (39,32)
      (d3 N2); hop I3 -> C4 X38 Y28 I13 -> (39,31) line 28 -> plain forward register f (39,31) N24 (datab; the only LE
      in that LAB) -> proven I24 -> (38,31) line 12; e2 + 10-bit b + LED reg in (38,31) (board-proven LAB). Period 2^23.
      PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=3,13,28, place work/pnr/place/pnr_v39m.txt. simcheck2 20000 cycles 0, rbf OK.
      qcheck2: Quartus takes the same source/C4 but lands on line 29; model-vs-Quartus = that chain + 3 clock bits.
  (b) work/pnr_v39c_open.rbf (sha256 3b7f2d9ca631b94a...): v39b with Quartus's own line choice, line 29, code
      (-19,67)(-16,-63)(-13,-63) (new col_vert_39.json entry, validated=false, method quartus-own-build). PNR_COLV_ONLY=
      3,13,29 (no PNR_VALIDATED_ONLY). Sinks N26/N28.datab. simcheck2 20000 cycles 0, rbf OK. qcheck2: Quartus routes the SAME
      chain (I3 -> C4 X38 Y28 I13 -> line 29) and hop; model-vs-Quartus only the 4 unexplained bits above.
  Expected each: LED0 off, then steady ~6 Hz. Reading: (a) PASS = the hop is fine and v39b failed in its (39,31) logic;
  (a) FAIL + (b) PASS = line-28 selection; both FAIL = suspect C4-fed line -> datab LIM in column 39, or the 4 bits.
- 2026-12-01 board: pnr_v39m_open (743170b2) FAIL, pnr_v39c_open (3b7f2d9c) PASS. The hop LE(39,32) I3 -> C4 X38 Y28 I13 works.
  Quartus's line-29 select (-19,67) works, but the natiso line-28 code (-19,63)(-17,63) is wrong at dest row 31.
- Why natiso gave line 28 (diagnosis): for C4(-1,-3,13) -> line 28 natiso measured (-19,63)(-17,63) only at dest rows
  25,26,29,30 (row mod 4 = 1,2; nat vs base: no 1->0 bits). At dest 31 (mod 4 = 3), Quartus's own v39 build used the
  same two bits for a DIFFERENT wire, C4 X38 Y28 I12 -> line 28. So the C4-wire -> line-mux input mapping
  shifts with the dest row mod 4 (the C4 tap position). At row 31 our bits picked the I12 input, which nothing
  drives, so line 28 stayed constant. Our acceptance rule had taken "both parities seen" (mod 2) as enough for
  phase-free. v39 (C4 X39 I12 -> line 12, rows 25,28,29,32 = mod 4 1,0) is the same case at the unmeasured phase 3.
- Audit: every board PASS chain in columns 37/38 was used at a dest row whose mod-4 phase WAS measured (38: chC 31,
  chB 30, chD/D2/D3 31 with row 27, L11 phase 0; 37: v37 31, v37b 31, v37d all rows). The two v39 FAILs are the only
  uses at an unmeasured phase -> consistent. Column 38 still has 27 validated phase-free C4 entries with < 4 phases
  measured (not recomputed here; per NOTES do not rerun natiso_accept 38 blindly). Treat them as proven only at
  their measured phases until split.
- natiso_accept.py (X != 38): C4 chains are phase-free only if all 4 dest-row phases were measured; otherwise one
  entry per measured phase (backup scratchpad natiso_accept.py.bak_phase4; table backups col_vert_39/37_before_phase4).
  Reruns: col_vert_39.json 26 entries / 12 validated, col_vert_37.json 44 / 24 validated (+ the v37 hand entry
  I22 -> C4(-1,0,8) -> line 32 split by hand into phases 1/2/3, PASS kept on phase 3 only; v37b PASS kept on phase 3 only).
  Column 39: the line-29 entry (quartus-own-build) is now phase 3, validated, board PASS. The board FAILs of v39/v39b/v39m are
  recorded on the measured-phase entries as notes ("phase 3 never measured"). No column-39 entry remains for
  (I0,C4 12,line 12) or (I3,C4 13,line 28) at phase 3. Caveat: natiso_accept sets validated=false on any entry whose board
  note contains FAIL, so a rerun will unvalidate those measured-phase entries (conservative).

## Column 38 under the 4-phase rule (2026-12-01)
- natiso_accept.py generalised (backup scratchpad natiso_accept.py.bak_phase4 = before; tables *_before_phase4.json,
  *_before_gen.json): the 4-phase split of C4 chains now applies to ALL columns (mod-2 split still X != 38 only);
  phase entries keep only rows of their own phase (dropped if none). Board notes move to the recomputed entry of the
  same chain at "board_phase" (else the old entry's phase). A note marks validated=false only if it contains FAIL and
  does not start with PASS (chD3's PASS note mentions the earlier FAIL).
- col_vert_38.json board_phase set by hand from the board designs: chC LE(0,-1,I12)->C4(0,0,4)->line 1 dest 31 -> 3;
  chB LE(0,1,I17)->C4(0,-3,18)->line 2 dest 30 -> 2; chD/chD3 I19 and chD2 I21 ->C4(0,0,8)->line 4 dest 31 -> 3; chA
  LE(0,1,I14)->C4(0,-3,16)->line 10 dest 30 -> 2; line-11 (old entry, phase 0) -> 0. The dy=-2 chain
  LE(0,-2,I12)->C4(0,-1,4)->line 1 carried a "PASS pnr_chC" note by mistake (chC used dy=-1) -> note removed.
- Recompute 38 (496 results): 249 entries (was 228), 83 validated (was 62; the increase is from splits, one entry per phase);
  34 (chain,phase) keys removed and 55 added; no entry that kept its key changed bits or validated state. 25
  validated chains are now per-phase only. Board marks after the recompute: chC phase 3 rows 27,31; chB phase 2 rows
  26,30; chD phase 3 row 27; chD2 phase 3 rows 27,31; chA phase 2 rows 26,30; line-11 phase 0. 37/39 rerun with the
  same code: board marks unchanged (37: 46 entries/26 validated; 39: 26/11, the measured-phase entries carrying the v39 FAIL notes are now unvalidated).
- Correction to the numbers above: after adding dest row 33 (natiso 38 DROWS=33, 528 results total) the recompute gave 250
  entries / 84 validated. Against the pre-row-33 table: 0 keys removed, 1 added ([23,8,4] dy -2 phase 1, row 33 only),
  no same-key changes, and the 6 board marks were unchanged. Row 33 adds only phase 1. No board-proven chain gained a NEW phase
  (chD2 already had phase 1 from rows 25/29). Still unmeasured: phase 0 for chC/chD/chD2 and phase 3 for chB. Natural
  natiso cannot force a chain to appear there.
- Single-select-bit guard for column 38 too (natiso_accept.py; X != 38 keeps "!= 2"; X == 38 flags exactly 1 select
  bit in db 0..69, because 3-4-bit cores there are known residue cases): 28 entries suspect/unvalidated, e.g. [23,8,4]
  dy -2 (15,17) alone where line 4 is otherwise (13,17)+(14,16). col_vert_38.json now 250 entries / 58 validated;
  board marks intact (backup scratchpad col_vert_38_before_sel1.json).
- Local-line conflict found while building the test: line 10 of a LAB is also the own-feedback line of a carry-chain LE at
  N18 (LE_BUFFER I19 -> LOCAL_INTERCONNECT I10 -> N18.dataa in every carry-chain build). A vertical chain landing on
  line 10 can't share its LAB with a carry chain spanning N18. Lines 15/29/1 are likewise N0/N30/N4 feedback lines.
- Board test work/pnr_chA31_open.rbf (sha256 f4005da4aaad4998...): work/pnr/chA31.v. Chain A LE(0,1,I14)->C4(0,-3,16)->
  line 10 at dest (38,31) = phase 3, MEASURED at rows 27/31 (odd-row code (13,44)+(14,44)+(19,-47)+(21,-47)) but
  board-proven so far only at phase 2 (even-row code with (13,45)). (38,32): c 6 bit + ec, c2 5 bit + e, toggle d3 at N14
  (every 2^11 clocks) -> chain A -> (38,31) line 10 -> f (N30, only LE there besides LED reg) -> proven down link I30 ->
  (38,30) line 15 -> e2 + 12-bit b; r <= b[11] at (38,30) N0 -> proven up link I1 -> (38,31) line 29 -> LED reg. Fully
  pinned place work/pnr/place/pnr_chA31.txt; PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=14,16,10 PNR_NO_IO_RESERVE=1,
  default tree clock_tree_pnr.json (board-proven; clock frames identical to pnr_chD3_open). Checks: pips contain
  LE_BUFFER X38Y32 I14 -> C4 X38 Y28 I16 -> line 10; rbf has (13,44)(14,44)(19,-47)(21,-47)=1 and (13,45)=0 at (38,31);
  no datac on arithmetic LEs; simcheck2 20000 cycles 0; rbf.py OK. qcheck2: Quartus uses the same source I14 but
  C4 X38 Y28 I17 -> line 8 (no table entry), so 7 bits differ = that chain + clock (1840/1841). Expected: LED0 starts off,
  then steady ~6 Hz (period 2^23). FAIL -> chain A's odd-row/phase-3 code is wrong (the down and up links are proven).
- 2026-12-01 board: pnr_chA31_open (f4005da4) PASS (LED0 off, then steady ~6 Hz). Chain A LE(0,1,I14)->C4(0,-3,16)->line 10 phase 3 (odd-row code (13,44)(14,44)(19,-47)(21,-47)) is board-proven at dest (38,31); col_vert_38.json phase-3 entry marked PASS, board_phase 3 (phase 2 keeps its own PASS).

## Three-column demo: Knight Rider on LED0..7 (2026-12-01) — work/pnr/knight.v
- LED1..7 ARE reachable: the out31 bundle (LED1..7 at LAB (38,31) N4..N16, next to LED0 N2) is board-proven by
  examples/de0nano_cnt25_openflow (after the 2026-11-26 clock-row fix). Pins = examples/de0nano_cnt25_openflow.pins.
- Design (only board-proven hops/phases): column 39 = v39c prescaler ((39,32) c[10:0]+e+d3 -> I3 -> C4 X38 Y28 I13 ->
  (39,31) line 29, phase 3; e2 + b39[11:0]; r39 at N24 -> I24 -> (38,31) line 12): r39 toggles every 2^22 clocks.
  Column 37 = lfsr2v prescaler (a 37,31 N16 -> 37,30; t1 37,30 N20 -> I20 -> C4(-1,0,7) -> (37,31) line 28; b, eb, t2
  at 37,31 N12 -> I12 -> (38,31) line 20): t2 pulses every 2^23. Column 38 (38,31): m toggles on t2 (run/pause every
  2^23 clocks ~0.17 s), s = edge(r39) & m, 4-bit carry chain k += s, LED[i] <= (pos == i), pos = k[3] ? ~k[2:0] : k[2:0].
  So a dot bounces LED0 -> LED7 -> LED0 (2 steps dwell at each end), stepping every 2^22 clocks (~12 steps/s) while m=1
  and pausing while m=0 (bursts of ~2 steps alternating with ~0.17 s pauses).
- New 5-LAB tree fuzz/clock_tree_L37x31_37x30_38x31_39x32_39x31.json (clk_rows lset; Quartus clocks all five LABs on I5,
  so no PNR_CLKLINE) + tree_gap (5 entries). Not board-proven as a set (each LAB/line already was).
- Build: place work/pnr/place/pnr_knight.txt (39/37 prescaler cells pinned as in v39b/v39c and lfsr2v),
  PNR_HORIZ=1 PNR_HORIZ_ONLY="37,38,12,20;39,38,24,12" PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY="20,7,28;3,13,29",
  --pins work/pnr/knight.pins --bundle out31 --labs 37,31:37,30:38,31:39,32:39,31. 70 LEs, 235 hops. The only inter-LAB
  routes are the 4 board-proven hops (checked in pips). Checks: hop bits written ((-17,67)=0 at 39,31 as v39c), spine
  frames = tree build, no datac on arithmetic LEs, simcheck2 20000 cycles 0 mismatches (8 outputs), rbf.py OK.
  qcheck2: Quartus accepts every cell and takes the same 4 hops (37 lands on line 27 like lfsr2v). 35 bits differ: the
  line-27/28 bits, the four (39,31) datad-related bits seen in v39c, clock, and far-column LED pin routes (known out31
  behaviour).
- work/pnr_knight_open.rbf sha256 a155e73ccdc3f3da1bad515d4353c2ad04ad1ff29cff925729a6e106cc109149.
  Expected: LED0 lights at once (k = 0), stays ~0.17 s (m = 0), then a single dot moves LED0->LED7->LED0 in short
  bursts (~12 steps/s), pausing ~0.17 s between bursts; a full sweep there and back takes ~2-3 s.
  Interpretation: dot never moves (LED0 stays on) = 39 path or m path dead (both hops individually proven -> suspect tree).
- 2026-12-01 board: pnr_knight_open (a155e73c) PASS: dot moves LED0 -> LED7 and back. Tree clock_tree_L37x31_37x30_38x31_39x32_39x31.json board-proven. Copied to examples/de0nano_knight_rider_3col_openflow.{rbf,v,pins}.

## R4 (long horizontal wires), first pass (2026-12-01)
- Specimens: row_horiz.py PAIRS=36:38,40:38 DROWS=25..32, 16 slots: 256 designs. The source is placed 2 columns away,
  so Quartus must route it; every result is LE_BUFFER -> R4 -> LOCAL_INTERCONNECT (36: R4 at x-1 or x-2, 40: at x-1).
  99 distinct chains, 26 seen at >= 3 rows.
- R4 driver codes depend on dest-row parity (e.g. 36 I10 -> R4 X37 I3 -> line 3: driver (-58,20)(-56,20) at even
  rows, (-58,16)(-56,17) at odd rows; line select (13,13)(15,13) both). row_horiz_accept.py: R4 chains are phase-free
  only if all 4 dest-row phases were measured, else one entry per measured phase; phase entries keep only rows of
  their own phase (backup scratchpad row_horiz_accept.py.bak_r4, row_horiz_38_before_r4.json). Result: 21 R4
  phase entries in fuzz/row_horiz_38.json (40 entries total). Several have a single line-select bit
  (e.g. (-18,23) for line 20, (14,4) for line 1), treat as suspect.
- Board test work/pnr_r4a_open.rbf (sha256 522ad5ff5462cd64...): work/pnr/r4a.v = hz_in with the prescaler in
  (36,32)/(36,31) (a[0] 36,32 N4, b[0] 36,31 N12), s <= b[5] at (36,31) N10 -> ONE R4 hop LE_BUFFER(36,31) I10 ->
  R4 X37 Y31 I3 -> (38,31) line 3, code (-58,16)(-56,17)(13,13)(15,13) (phase 3, measured at dest 27 and 31) -> LED reg.
  New tree fuzz/clock_tree_L36x32_36x31_38x31.json (Quartus clocks (36,32) on I1 -> PNR_CLKLINE="36,32:1") + tree_gap
  (2 entries). Env: PNR_HORIZ=1 PNR_HORIZ_ONLY="36,38,10,3,3" PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=99 PNR_NO_IO_RESERVE=1,
  place work/pnr/place/pnr_r4a.txt. Checks: hop bits written, spine frames (1210/1212/1216/1835-1837) = tree build,
  no datac on arithmetic LEs, simcheck2 6000 cycles 0, rbf.py OK. qcheck2: Quartus accepts all cells and routes the
  SAME R4 hop. 25 bits differ, 19 of them clock (1836/1837, (1841,98)). The other 6, (1772,99)(1773,99)(1776,101)(1782,100)
  (1785,101)(1797,96), are around columns 35/36: probably Quartus's own clocking of (36,32/31), not checked bit by bit.
  Expected: LED0 starts off, steady ~6 Hz. FAIL -> suspect the new column-36 tree first (no column-36 LAB has run yet).
- 2026-12-01 board: pnr_r4a_open (522ad5ff) PASS (LED0 ~6 Hz). First board-proven R4 hop: (36,31) I10 -> R4 X37 Y31 I3 -> (38,31) line 3, phase 3, marked in fuzz/row_horiz_38.json. Tree clock_tree_L36x32_36x31_38x31.json (column 36, (36,32) on I1) board-proven. row_horiz_accept.py now unvalidates R4 entries with exactly one line-select bit (suspect): 7 phase entries (36: I19->R4 6->line 20, I12->R4 5->line 19, I1->R4 X36 1->line 1).

## Automatic multi-column placement (2026-12-01) — tools/pnr/auto.py, pnr.py PNR_PROVEN_ONLY / PNR_CHAIN_SHUFFLE
- pnr.py (backups scratchpad pnr.py.bak_auto = before, pnr.py.bak_stage):
  * PNR_PROVEN_ONLY=1: only table entries whose "board" starts with PASS, expanded only at their proven phase
    (board_phase, else the entry phase) and dest rows 25..33; old fuzz/wire_chains.json not loaded; vertical direct
    links (I1 up / I30 down) only in column 38 (cost and router).
  * PNR_CHAIN_SHUFFLE=1 (unpinned designs; off = old behaviour, pinned builds unchanged): chain start order
    shuffled per seed; whole-chain moves in the annealer; stage 1 = LAB assignment (a hop counts as available if the
    LAB pair has ANY proven buffer; more crossing nets than buffers of a pair = +1000 each), stage 2 = positions inside
    the LABs (single-LE swaps within a LAB + chain shifts) with the exact-buffer cost (+300 when the LAB pair has a hop
    but the source LE is on the wrong N); then a repair step (move each hop source to a slot whose buffer has the hop,
    shifting a carry chain out of the way) and a greedy polish (chain starts incl. sideways moves, then LE pair swaps).
    Placements with cost >= 300 are retried.
  * PNR_DEBUGCOST=1 lists nets without a hop after annealing.
- tools/pnr/auto.py: LAB set = --labs, or candidates (board-proven tree sets of fuzz/proven_trees.json, then sets
  grown from (38,31) over two-way hops). pnr runs FIRST (clock lines from fuzz/clock_tree_<L>.clk.json if cached);
  only a successful placement gets a tree (clk_rows.py lset, Quartus) and measured clock lines (tree build rebuilt
  with back-annotation; re-placed if lines differ). Then emit, tree_gap, re-emit, checks (spine frames = tree build,
  no datac on arithmetic LEs, inter-LAB hops), simcheck2, rbf.py, optional qcheck2. Clock-line caches seeded for the
  7 proven trees. Lesson: the first version built trees for every candidate before trying pnr (~6 needless Quartus
  tree builds: clock_tree_L38x31_38x30_37x30 etc., unproven).
- Limits found: (a) the hop source must sit on one exact N (e.g. (36,31) N10 for the R4 hop, (39,31) N24); a carry
  chain entering a LAB always starts at N0, so a chain from the row above blocks low N (the 25-bit c36 chain made the
  R4 source slot unreachable; "tri" 3-counter design over 36/37/39 did not place). (b) 97 %-full LAB sets (Knight in
  its 5 proven LABs) do not converge; auto picked a less full set instead. (c) LFSR-32 (32 shift nets) needs more
  proven links per LAB pair than exist; not placed.
- Board-test files (all unpinned, PNR_PROVEN_ONLY):
  * work/pnr_lfauto_open.rbf (sha256 c42998b8f2fc3337...): work/pnr/lfsr_vh.v auto-placed in the proven set
    L37x31_37x30_38x31 (= lfsr2v's LABs and tree, which passed). Hops: (37,30) I20 -> C4 X36 Y31 I7 -> (37,31) line 28,
    (37,31) I12 -> (38,31) line 20. simcheck2 0, spine = tree build, qcheck2: Quartus same hops, 4 bits = line 27 vs 28
    (as lfsr2v). Expected: LED0 off, then irregular ~6 steps/s (period 127 steps).
  * work/pnr_duo_open.rbf (sha256 54e27d0e3453db77...): work/pnr/duo.v, counters in columns 37 and 39, LED logic in 38
    (3 columns). Auto LAB set L37x32_37x31_39x32_39x31_38x31 (NEW tree, all I5, not board-proven). Hops: (37,31) I29 ->
    (38,31) line 28 (hzB), (39,31) I24 -> (38,31) line 12 (hzC); pins work/pnr/tri.pins (LED0-2), bundle out31.
    simcheck2 0; qcheck2: Quartus same two hops; 101 CRAM + 70 periphery bits differ, the far ones from unused LED3-7 pin
    routes that the bundle drives and Quartus does not (known out31 behaviour). Expected: LED0 ~6 Hz, LED1 ~3 Hz,
    LED2 = LED0 XOR LED1; LED3-7 off.
  * work/pnr_kauto_open.rbf (sha256 53abad1a4cc118b7...): Knight Rider (examples/de0nano_knight_rider_3col_openflow.v)
    auto-placed; auto chose L38x33_38x32_38x31_37x33_37x32 (NEW tree; Quartus clocks (37,33)/(38,33) on I3, not
    board-proven). Hops: (38,32) I14 -> C4 X38 Y28 I16 -> (38,31) line 10 (chain A phase 3, chA31) and (37,32) I29 ->
    (38,32) line 28 (hzB code, row 32, not board-tested at that row) + carry/vertical in column 38. simcheck2 0
    (8 outputs); qcheck2: Quartus uses I14 -> C4 I17 -> line 8 instead of chain A; differences = that, clock
    (1836/1837, (1869,..)), far LED pin routes. Expected: the bouncing dot like the board-proven 3-column Knight.
- R4 3-4 columns away: first run stopped after 72 results (35->38 only); rerun in progress. From 35: 3 phase entries
  LE(-3,0,I12) -> R4(-2,0,5) -> line 19. The recompute of row_horiz_38 DROPPED all 8 39->38 direct links (incl. board
  PASS I24 -> line 12) because the new specimens shift the row-common statistics; restored by hand (note_restored)
  and row_horiz_accept.py now never drops board-noted entries.

- 2026-12-01 board test (DE0-Nano, SRAM): pnr_lfauto_open.rbf PASS (irregular ~6/s), pnr_duo_open.rbf PASS (LED0 6 Hz, LED1 3 Hz, LED2 XOR; tree L37x32_37x31_39x32_39x31_38x31 proven), pnr_kauto_open.rbf PASS (Knight Rider bounce; tree L38x33_38x32_38x31_37x33_37x32 and hzB line 28 at row 32 proven).
- R4 3-4 columns away completed (34, 35, 41 -> 38; 128 specimens each, all LE_BUFFER -> R4 -> line). row_horiz_accept 38: 83 entries; validated R4 phase entries now 34: 15, 35: 4, 41: 18 (+6 suspect single-select), 36: 8, 40: 6. All four board PASS entries kept (39 I24, 37 I12/I29, 36 R4 I10). Backup scratchpad row_horiz_38_before_r4c.json. None of the new 34/35/41 entries is board-tested.

## R4 board tests from columns 34 and 41 (2026-12-03) — work/pnr/r4b.v, r4c.v
- Same design as r4a (prescaler a in (X,32), b + s in (X,31), s <= b[5] -> ONE R4 hop -> LED reg in (38,31)); only
  the source column changes. New trees (Quartus, clk_rows.py lset, not board-proven): clock_tree_L34x32_34x31_38x31.json
  ((34,32) on I1 -> PNR_CLKLINE="34,32:1"), clock_tree_L41x32_41x31_38x31.json ((41,32) on I3 -> "41,32:3").
  Note: LE_BUFFER I<b> belongs to LE N(b & ~1) (buffers m, m+1 of LE m): I13 -> s at N12 (N13 failed to route).
- work/pnr_r4b_open.rbf (sha256 3cfeb7307d53442e...): place s 34,31,12 / b[0] 34,31,16 / a[0] 34,32,4.
  Hop LE_BUFFER(34,31) I13 -> R4 X34 Y31 I5 -> (38,31) line 19, code (-162,24)(-161,24)(-19,18)(-17,19) (phases 1/2/3).
  PNR_HORIZ_ONLY="34,38,13,5,19". Checks: hop bits set, spine frames = tree build, no datac on arith, simcheck2 6000 0,
  rbf.py OK, tree_gap 2. qcheck2: Quartus routes the SAME hop; 25 bits differ (19 clock 1836/1837/1841, 6 at
  1702..1727 = the same 6 source-column clock bits as r4a, shifted 2 columns).
- work/pnr_r4c_open.rbf (sha256 b9482b06c6830178...): place s 41,31,8 / b[0] 41,31,12 / a[0] 41,32,4.
  Hop LE_BUFFER(41,31) I8 -> R4 X38 Y31 I20 -> (38,31) line 3, code (13,12)(14,12)(118,14)(119,15) (phase 3, rows 27/31;
  4 select bits, not suspect). PNR_HORIZ_ONLY="41,38,8,20,3". Same checks pass; tree_gap 1; qcheck2: same hop, 7 bits
  differ, all column-38 clock frames (1837, 1841).
- Expected (both): LED0 starts off, then steady ~6 Hz blink (toggle every 2^22 clocks = 84 ms). FAIL -> suspect the new
  tree (column 34 / 41 never run on the board) before the R4 code.

- 2026-12-03 board test (DE0-Nano, SRAM): pnr_r4b_open.rbf PASS (34->38 R4 I5 line 19, tree L34x32_34x31_38x31 proven), pnr_r4c_open.rbf PASS (41->38 R4 I20 line 3, tree L41x32_41x31_38x31 proven); LED0 off then steady ~6 Hz.

## Columns 34..41 auto-placed: r4duo (2026-12-03) — work/pnr/r4duo.v
- fuzz/row_horiz_38.json: the r4b/r4c R4 entries are now marked board PASS at phase 3 (index 30: 34 I13 -> R4 I5 ->
  line 19; index 11: 41 I8 -> R4 X38 I20 -> line 3), so PNR_PROVEN_ONLY sees them (backup scratchpad
  row_horiz_38_before_r4bc_mark.json; file rewritten with indent=0 as before).
- Design: counter in column 34 (LED0, bit 22 equiv.), counter in column 41 (LED1, bit 23 equiv.), (38,31) registers
  both and XORs them (LED2). The plain 23/24-bit counters did NOT place (cost 600 = both hop sources on the wrong
  N): a chain spilling from (X,32) into (X,31) fills slots 0..12/0..14, which contain the R4 source slots 12 (34) and
  8 (41). Splitting with "if (&lo) hi++" gave 83 LEs (> 75 slots), the enable version 77 LEs (enable on arithmetic
  LEs costs an extra LUT per bit). Final: lo 15 bits, hi 8 (34) / 9 (41) bits with hi <= hi + (p & ~lo[14]),
  p <= lo[14] (no enable; same period as one wide counter). Placed with NO pinning.
  Also added: auto.py passes --place through to pnr.py (not used for the final file).
- auto.py --labs 34,32:34,31:41,32:41,31:38,31 (PNR_PROVEN_ONLY, --pins work/pnr/tri.pins --bundle out31).
  NEW tree fuzz/clock_tree_L34x32_34x31_41x32_41x31_38x31.json (Quartus, all LABs on I5; NOT board-proven; note
  r4b's tree had (34,32) on I1 and r4c's (41,32) on I3, this one differs).
  Placement: q34 (34,31) slot 12, q41 (41,31) slot 8. Hops: LE_BUFFER(34,31) I13 -> R4 X34 Y31 I5 -> (38,31) line 19,
  LE_BUFFER(41,31) I8 -> R4 X38 Y31 I20 -> (38,31) line 3 (both board-proven). Checks: spine diffs 0, datac on arith 0,
  simcheck2 20000 cycles 0 mismatches, rbf.py OK; qcheck2: Quartus routes the SAME two R4 hops; 110 CRAM bits
  (73 elsewhere, 37 col-38 frames) + 70 periphery differ (same class as pnr_duo: clock + unused LED3-7 bundle routes).
- work/pnr_r4duo_open.rbf sha256 7a948b2bb1b120b24a6ba624cb6728d503661375c764c9890690f2b29fc06197.
  Expected: all LEDs off at start; LED0 (A15) ~6 Hz (period 2^23 clk = 168 ms), LED1 (A13) ~3 Hz (336 ms),
  LED2 (B13) = LED0 XOR LED1 (per 84 ms step L0 0101, L1 0011, L2 0110: ~3 Hz like LED1 but 84 ms later); LED3-7 off.
  FAIL -> suspect the new 5-LAB tree first (LED0/LED1 both dead = tree; only one dead = that column).

- 2026-12-03 board test: pnr_r4duo_open.rbf PASS (LED0 6 Hz, LED1 3 Hz, LED2 XOR); auto-placed 34..41 via R4 hops; tree L34x32_34x31_41x32_41x31_38x31 proven.

## Horizontal hops into columns 37 and 39 (2026-12-03) — more columns, step 1
- Sweep (default fitter, no QFAST, J=1, 8 source slots SNS=0,4,..,28; narrower than column 38's 16 slots):
  direct 40->39 and 36->37 at dest rows 29..32 (64 specimens, work/logs/rh_3739_sweep.log); R4 39->37 and
  37->39 (2 columns away) at dest rows 26..31 (96, work/logs/rh_3739_r4.log). LAB columns near 38 (LEG): 30-32,
  34-41, 43-45. NOT swept: R4 from 3-4 columns away (33/34/35 -> 37, 41/43 -> 39), R4 35->37 and 41->39, direct
  into 36 or 40 (so 36/40 are leaf columns for auto's two-way rule).
- row_horiz_accept 37 / 39 after the direct specimens: no entry lost or changed; new 36->37: I0 -> line 15
  (-19,-1)(-17,-2) and I17 -> line 34 (-16,36)(-14,37); new 40->39: I24->12, I5->2, I16->8, I28->13. Codes are the
  same as for the same buffer/line in 37->38/38->39 (left) and 39->38/38->37 (right): column-independent again
  (I0 -> line 15 has no counterpart yet).
- After adding the R4 specimens the recompute DROPPED 5 38->37 and 3 38->39 direct entries (row-common statistics
  shift, same as 2026-12-01). Fixed by merging: fuzz/row_horiz_<37|39>.json = the post-direct tables (backups
  scratchpad bak/row_horiz_*_after_direct.json, pre-session bak/row_horiz_3[789].json) + only the new R4 entries.
  Do not rerun row_horiz_accept 37/39 blindly; merge.
- R4 39->37: chains vary per row/slot (max 4 repeats of 96 sample chains) -> nothing accepted. R4 37->39 accepted
  (phase entries): I1 -> R4 X37 I2 -> line 2, I13 -> R4 X37 I5 -> line 19 (phase 3 rows 27/31: (-92,24)(-91,24)
  (-18,18)(-17,19)), I20 -> R4 X37 I12 -> line 11. Totals: row_horiz_37 15 entries, row_horiz_39 24.
- pnr.py / blinky_gen already load every fuzz/row_horiz_*.json keyed by the entry's dest column "x" (codes relative
  to CB[x]), so the new tables are used as they are. auto.py: new --cols X0,X1 (column range of grown LAB sets,
  default 36,40 = old behaviour). Default auto mode (--proven) does not see the new entries until they carry board
  PASS notes; the builds below used --validated + PNR_HORIZ_ONLY. 38 unchanged: rebuilt r4b as pnr_r4bre with its
  original env -> sha256 3cfeb730... identical to the board-passed file.
- Board-test files (auto.py --labs .. --validated --place work/pnr/place/<N>.txt --qcheck, PNR_COLV_ONLY=99, SIMN=6000;
  same counter design as r4b plus a register t in the new destination LAB, then a board-proven hop into (38,31)):
  * work/pnr_r4_39_open.rbf sha256 282d3bf9f0b3c7114179629c52f023d18ddc945535603e5e29d9c46b2fd73c86, work/pnr/r4_39.v:
    NEW R4 LE_BUFFER(37,31) I13 -> R4 X37 Y31 I5 -> (39,31) line 19 -> t (39,31) N24 -> proven I24 -> (38,31) line 12.
    Proven tree L37x32_37x31_39x32_39x31_38x31 (duo, all I5). Quartus routes the same hops; 23 bits differ (clock).
  * work/pnr_hz39_open.rbf sha256 fe9ba25549f6232ad5d2a3ca641cec10ff4ab0ae8723eee01736448e57dc400d, work/pnr/hz39.v:
    NEW direct (40,31) I24 -> (39,31) line 12 (13,56)(15,57) -> t N24 -> proven I24 -> (38,31) line 12. NEW tree
    L40x32_40x31_39x31_38x31 (all I5; column 40 never run on the board). Quartus same hops; 1 bit differs (1841,96).
  * work/pnr_hz37_open.rbf sha256 bc8ff153048b64efbec76cd93c89728a34b4d71d8f030472f899ef86b12ac171, work/pnr/hz37.v:
    NEW direct (36,31) I17 -> (37,31) line 34 (-16,36)(-14,37) -> t (37,31) N12 -> proven I12 -> (38,31) line 20. NEW
    tree L36x32_36x31_37x31_38x31 (all I5). Quartus same hops; 19 bits differ (clock, same class as r4a).
  All: spine diffs 0, datac on arith 0, simcheck2 6000 cycles 0 mismatches, rbf.py OK.
  Expected each: LED0 off at start, then steady ~6 Hz. FAIL in hz39 -> suspect the new column-40 tree first.
  Lesson: a 17-bit chain from (X,32) N4 spills into (X,31) N0..N4, so b[0] must start at N6 or above.

- 2026-12-03 board test: pnr_hz37_open.rbf PASS (36->37 I17 line 34; tree L36x32_36x31_37x31_38x31 proven), pnr_hz39_open.rbf PASS (40->39 I24 line 12; tree L40x32_40x31_39x31_38x31 proven), pnr_r4_39_open.rbf FAIL (LED0 stays off; R4 37->39 I13->I5->line 19, tree already proven).

## Follow-up after the 2026-12-03 board results: hz37/hz39 marked, r4_39 FAIL diagnosed
- fuzz/row_horiz_37.json 36 I17 -> line 34 and row_horiz_39.json 40 I24 -> line 12 now carry board PASS (hz37/hz39);
  trees L36x32_36x31_37x31_38x31 and L40x32_40x31_39x31_38x31 added to fuzz/proven_trees.json.
- r4_39 FAIL cause: the R4 hop bits themselves equal Quartus's (our 4 code bits = Quartus build of the same netlist),
  but emit ALSO set (-19,19)=1 at (39,31) (frame 1874 = CB[39]-19, row 31 line-select band): li_joint.json's single-line
  rule for line 19 has table {"R4@-2,0_I5": 1, "LE_BUFFER@-1,0_I10": 1}, learned in another column; at (39,31)
  Quartus selects line 19 from that R4 with (-18,18)(-17,19) and leaves (-19,19)=0, so line 19 got a mixed select.
  qcheck2 had reported it as (1874,112,0) under "col 38 frames" -> I took it for clock; lesson: classify each
  qcheck2 bit by its dest-LAB position, not by frame range.
- Fix (tools/blinky_gen.py, backup scratchpad bak/blinky_gen.py.bak_lijclear): when a measured COLV/row_horiz chain
  code is applied, li_joint 1-bits of single-line entries for that chain's line that are not part of the code are
  cleared. Re-emit of 10 earlier files (r4duo, duo, kauto, lfauto, hz37, hz39, r4a/b/c, hzC) is byte-identical.
- Retry work/pnr_r4_39b_open.rbf sha256 605d40fe18b9e46850f4fbe20cf978fed1888f33fdb2988295ba65cfbbf75d66: same
  placement/routing as r4_39, only frame 1874 changes ((-19,19) -> 0 + that frame's check bits), all now = Quartus.
  spine 0, datac on arith 0, simcheck2 6000 cycles 0, rbf.py OK; qcheck2: same hops, 22 bits differ (r4_39 had 23; the
  removed one is (1874,112,0)). Entry 37 I13 -> R4 I5 -> line 19 (row_horiz_39) kept validated with board FAIL note +
  "suspect" until the retry; a recompute would unvalidate it (FAIL in board). Expected: LED0 off, then ~6 Hz.
- 2026-12-03 pnr_r4_39b_open.rbf PASS (R4 37->39 I13->I5->line 19 board-proven after blinky_gen stray-bit fix).

## LAB-set growth with one-way hops; tri placed, LFSR-32 still not (2026-12-03)
- tools/pnr/auto.py --oneway (backup scratchpad bak/auto.py.bak_oneway; old modes unchanged): LAB sets grown over
  --cols X0,X1 / --rows Y0,Y1 (default 28,33), sizes --min-labs..--max-labs, from the proven hop graph (REACH of
  PNR_PROVEN_ONLY = every board-PASS per-destination table row_horiz_37/38/39 + col_vert_*, plus the column-38 I1/I30
  links). A LAB may join if a DIRECTED path joins it to/from (38,31) (pure source columns like 36 have no proven hop
  back, which the old two-way rule excluded). Ranked: fewest LABs outside proven trees, fewest columns, smallest row
  span; at most --max-cands (60). --no-proven-sets skips the proven-tree sets; AUTO_DRY=1 lists candidates only.
- Carry chain vs hop-source slot (item 2): no placer change needed. With 7 LABs the annealer simply puts the counters
  where no chain covers a hop source (q36's chain conflict disappears because the 3 counters need not sit in 36/37/39:
  the design does not pin columns). Each candidate failure costs ~2-3 min (3 attempts x 80000 iterations).
- work/pnr_triauto_open.rbf sha256 db5352d5a202f600e5a890929d01e892c19ef03f6aa79ea869ae74d2084fd084, work/pnr/tri.v
  unchanged, pins work/pnr/tri.pins, bundle out31. auto.py --oneway --cols 36,39 --rows 30,32 --min-labs 7
  --max-labs 7 --no-proven-sets --qcheck (PNR_ATTEMPTS=3 PNR_ITERS=80000); 8th candidate placed:
  L38x31_38x30_39x32_37x32_37x31_39x31_37x30, 80 LEs (37,30 15; 37,31 16; 37,32 14; 38,30 5; 38,31 7; 39,31 13; 39,32 10).
  NEW tree fuzz/clock_tree_L38x31_38x30_39x32_37x32_37x31_39x31_37x30.json (Quartus, all I5) NOT board-proven.
  Hops (all board-proven): (37,31) I12 -> (38,31) line 20 (hzA); (37,30) I29 -> (38,30) line 28 (hzB code, row 30 not
  board-run before, direct links are phase-free); (39,31) I24 -> (38,31) line 12 (hzC); (38,30) I12 -> C4 X38 Y31 I4 ->
  line 1 (chC) and (38,30) I19 -> C4 I8 -> line 4 (chD3). Column 36 unused.
  Checks: spine diffs 0, datac on arith 0, simcheck2 20000 cycles 0 mismatches (3 outputs), rbf.py OK. qcheck2: 119 CRAM
  + 70 periphery bits; classified by LAB position (scratchpad qclass.py): 0 bits in any destination LAB (rows 30-32 of
  37/38/39); 2 clock-spine, the rest in far rows (1-21) of columns 38/39 and other columns = unused LED3-7 bundle routes
  (known out31 class). Quartus takes the same hops except (38,30) I19 -> C4 I7 -> line 13 instead of our C4 I8 -> line 4.
  Expected: LEDs off at start; LED0 (c37[22]) ~6 Hz (period 2^23 clk = 168 ms), LED1 (c39[23]) ~3 Hz (336 ms),
  LED2 (c36b[3]) ~1.5 Hz (2^25 = 671 ms); LED3-7 off. FAIL -> suspect the new 7-LAB tree first.
- Re-emit after the auto.py change (emit untouched): pnr_r4duo, pnr_duo, pnr_kauto, pnr_lfauto, pnr_r4_39b byte-identical.
- LFSR-32: lfsr32.v's step enable t2 fans out to all 32 l LEs; with 1-3 proven buffers per LAB pair one register can
  not reach 3+ LABs (debug: always the t2 net violating). Restructure (logic/timing identical): work/pnr/lfsr32d.v =
  four t2 copies t2a..t2d (each its own always block with (* keep *); (* keep *) reg alone is merged by opt_merge,
  58 -> 61 DFFs with the always-block keep), one per 8-bit group. Still no placement: 14 candidates of --cols 37,39
  --rows 29,32 6-7 LABs failed (stopped; ~3 min each). Hand analysis: a ring (38,31) l0-7 -> I17 -> (38,30) l8-15 ->
  I15 -> (37,30) l16-23 -> I22 -> (37,31) l24-31 + x = l31^l21 -> I12/I29 -> (38,31) uses every proven buffer and still
  leaves no path to deliver s (or b5/eb) to both (37,30) and (37,31) for the enable copies. Next step would be
  combinational feed-through LEs (2-hop paths) in pnr; not done. Knight Rider: not rebuilt (kauto already PASS).
- 2026-12-03 board test: pnr_triauto_open.rbf PASS (LED0 6 Hz, LED1 3 Hz, LED2 1.5 Hz); auto-placed 80 LEs in 7 LABs over columns 37-39; 7-LAB tree L38x31_38x30_39x32_37x32_37x31_39x31_37x30 proven; hzB code at row 30 proven.

## Combinational feed-through LEs (2026-12-03) — pnr.py PNR_FEEDTHRU=K, auto.py --feedthru K
- pnr.py (backup scratchpad bak/pnr.py.bak_ft; also auto.py/simcheck2.py .bak_ft). PNR_FEEDTHRU=K (default 0 = old code
  path; FT branches only run when K > 0): a crossing net S -> T with no direct hop from its driver's buffers gets ONE comb
  feed-through LE (1-input LUT, out = in, mask FF00 on datad or F0F0 on datac; never on a carry chain) either as a
  "copy" in S on a slot whose buffer has the S -> T hop, or "via" an intermediate LAB M (driver buffer -> M, M slot buffer
  -> T). Hops = REACH + the column-38 direct vertical links I1/I30 (EREACH, FT mode only). Placer: +PNR_FT_COST (60) per
  feed-through; M -> T legs only count buffers whose LE slot is not user/pin fixed (LED slots). After annealing the
  feed-throughs are inserted (sinks in T renamed to <net>_ft<k>), then routed. Explicit in pnr.json ("feedthroughs",
  les[].ft) and pnr output lines.
- simcheck2: feed-through LEs are ordinary LEs of our netlist (their own mask + routed input); listed in its output.
  New SIMCHECK_RANDSTATE=K: K one-clock checks from random register states (same values in reference and our netlist,
  matched by Yosys cell name) comparing every register's next value -> exercises slow enables and feed-throughs that a
  plain run never reaches. Negative tests: ft mask corrupted -> 1984/4000 and 255/500 mismatches. Board designs
  triauto/lfauto/kauto: 1000 random states 0 mismatches.
- Regression: re-emit of r4duo duo kauto lfauto triauto hz37 hz39 r4_39b r4b r4c r4a hzC = byte-identical (scratchpad
  regress_ft.sh).
- Board isolation test work/pnr_ftv37d_open.rbf (work/pnr/ftv37d.v = board-PASS v37d minus its register r at (37,31)):
  d3 (37,29) N22 -> I22 -> C4 X36 Y30 I8 -> (37,31) line 19 -> FEED-THROUGH le26 (37,31) N12, datad, mask FF00 ->
  LE_BUFFER I12 -> (38,31) line 20 -> LED reg. Same hops, tree (L37x31_37x30_37x29_38x31, proven) and place pins as v37d.
  PNR_FEEDTHRU=1 PNR_HORIZ=1 PNR_HORIZ_ONLY=37,38,12,20 PNR_VALIDATED_ONLY=1 PNR_COLV_ONLY=22,8,19 PNR_NO_IO_RESERVE=1,
  place work/pnr/place/pnr_ftv37d.txt. spine 0, datac on arith 0, simcheck2 6000 cycles 0 + 2000 random states 0 (fast
  variant ftv37d_s 4000 cycles 0), rbf.py OK. qcheck2: Quartus KEEPS the feed-through LUT (FF00, datad, same slot) and
  routes the identical 3 hops; 10 diff bits = 9 clock-spine (1836/1837 row 31) + (1841,98) = (38,31) clock-line select
  (-17,33): a strict subset of board-PASS v37d's 13. New vs board-proven: comb -> LE_BUFFER I12 select for an inter-LAB
  hop (no earlier board design drove a hop from a comb output), line 19 -> N12.datad LIM code (v37d used dataa), LAB
  (37,31) clocked by the tree but without FFs. Expected: LED0 off, then steady ~6 Hz (as v37d).
- Placer refinements (FT mode only): host-LAB free-slot capacity in the cost; if the exact hop slot is taken at insertion,
  "relaxed" insertion (any free slot of the host LAB) + pass 2 = place(init=..., noft=True): stage 2 in-LAB moves,
  repair, polish only, every crossing must then have a direct hop. Re-running pnr with FT off reproduces pnr_r4a and
  pnr_hzC design dirs byte for byte; the 12 board files re-emit identical. (A rerun of ftv37d with the final placer
  code anneals differently; the shipped work/pnr_ftv37d is the checked first build.)
- LFSR-32 in the 7-LAB proven tri set does not place even with feed-throughs: column 39 reaches (38,31) by ONE buffer
  (I24), 37,32/39,32 are source-only, and (38,31)'s 38->37 buffer I15 is the fixed LED6 slot N14.
- LFSR-32 PLACED: work/pnr_lfsr32dft6_open.rbf sha256 f25799f244f28237a9756408db18759ab46e730b9598517e5c0b50bc0dfea947,
  work/pnr/lfsr32d.v, pins knight.pins, bundle out31, LABs 38,32 38,31 38,30 37,32 37,31 37,30 (NEW tree
  fuzz/clock_tree_L38x32_38x31_38x30_37x32_37x31_37x30.json, Quartus clk_rows lset, all I5, + tree_gap 6; NOT board-proven).
  PNR_FEEDTHRU=8 PNR_ATTEMPTS=8 PNR_ITERS=80000 PNR_HORIZ=1 PNR_PROVEN_ONLY=1 PNR_VALIDATED_ONLY=1 PNR_CHAIN_SHUFFLE=1,
  absorb=False seed 1 (relaxed insertion + pass 2): 66 LUTs/69 DFFs -> 73 LEs incl. 8 inserted LED output registers
  (+1 cycle) and 2 feed-throughs. (lfsr32.v with one t2: no placement in 8+8 seeds.)
  Feed-throughs: le71 (38,31) N30 "via": l[15] from (38,32) N14 -> chain A C4 X38 Y28 I16 -> (38,31) line 10 -> datac,
  F0F0 -> I30 down link -> (38,30) line 15; le72 (37,30) N28 "copy": s = b[5]&~eb (comb, (37,30) N22) -> own line 25 ->
  datad, FF00 -> I29 -> (38,30) line 28 (feeds the t2 copies placed in 38,30).
  All 15 inter-LAB hops are board-PASS table entries (chain A, chC, chD, v37d C4 I8 line 19 [now at dest row 32],
  hzA I12->20 [rows 30, 32], hzB I29->28 / I15->7 [row 30], col-38 I1/I30 links).
  Checks: spine 0, datac on arith 0, simcheck2 20000 cycles 0 + 3000 random states x 61 registers 0, rbf.py OK.
  qcheck2: Quartus keeps both feed-through LUTs (le71 on datad on its own routing) and routes the same hops except chain A
  (C4 I17 -> line 8, as in kauto/chA31). 72 CRAM diff bits, by position (scratchpad qclass2.py, work/logs/qclass_lfsr32dft6.txt):
  0 in (38,30)/(37,30)/(37,32) (all feed-through output hop and LIM positions); (38,31) 27 = LAB clock control/(11,b)
  clock-pair bits (frames -12/-11/-9/1/11..14, db 5..37) + out31 bundle -18/-17 rows 8/12/13 + frames 16/18 LED pin-route
  bits; (38,32) 2 = chain A C4 driver (I16 vs I17); (37,31) 4 LAB clock control; 12 spine; 14 + 12 far columns 40-50 /
  outside LAB windows = LED3-7 bundle routes (known out31 class).
  Extra delay per feed-through (Quartus STA, ftv37d): LUT 0.12 + LE_BUFFER 0.09 + one LAB line 0.29 ns ~ 0.5 ns.
  Expected: LEDs all off at start; LED0..7 = l[7:0] (one clock later), stepping every 2^23 clocks (~6 steps/s): LED0 shows
  the new XNOR bit, the pattern shifts LED0 -> LED7 each step, irregular (period 2^32-1). FAIL -> suspect the new tree
  first, then the comb -> hop buffer (I29 at 37,30 / I30 at 38,31); test pnr_ftv37d first.
- 2026-12-03 board test: pnr_ftv37d_open.rbf PASS (feed-through LE output drives inter-LAB hop); pnr_lfsr32dft6_open.rbf PASS (LFSR-32 auto-placed, 73 LEs incl. 2 feed-throughs, 6 LABs; pattern shifts LED0->LED7 ~6 steps/s); 6-LAB tree proven.

## Item 1 (2026-12-03): all six inputs in one board test — pnr_inp6
- Input pins were already handled by the open flow (section "Open P&R: input pins", 2026-11-26): per-pin fixed slot in LAB
  (38,30), input buffer + IO->LAB route from the Quartus-measured bundle fuzz/io_paths_all.json (io_all specimen), and
  board-proven by sw_led (KEY0, SW0-3) and key_toggle (README/examples). Not yet board-run: KEY1 (E1, clock-capable pin used
  as data, line 3) and LED5 (F3) from the "all" bundle.
- Lesson: pnr/emit WITHOUT PNR_VALIDATED_ONLY may pick unvalidated col_vert entries; one at (38,31) (LE_BUFFER(0,-1) I2 ->
  C4 I0 -> line 12) even has bit offsets outside the row (negative bit -> blinky_gen crash). Always build with
  PNR_VALIDATED_ONLY=1. With it, (38,30) -> (38,31) has exactly one hop (N0 I1 -> line 29), and with the 13 reserved pin
  slots (38,30) has only N0/N28/N30 free -> PNR_FEEDTHRU needed for any design that sends an input to LED0.
- work/pnr/inp6.v + inp6.pins: LED0..3 = SW0..3 (pin register + s), KEY0 press toggles LED4 (k0a & ~key edge, k0a powers
  up 0), LED5 = ~KEY1 (pin register only). PNR_FEEDTHRU=4 PNR_HORIZ=1 PNR_VALIDATED_ONLY=1 PNR_ITERS=60000 PNR_ATTEMPTS=6:
  9 LUTs/13 DFFs -> 15 LEs, LABs (38,30),(38,31), 1 feed-through le14 (38,30) N0 "copy" of io_M1_q (SW0 pin register) ->
  I1 -> (38,31) line 29 -> LED0 reg. Emit: clock_tree3.json (rows 30/31, board-proven by sw_led), 284 bundle bits.
- work/pnr_inp6_open.rbf sha256 ad2e721e5650607a6d2c389d072051a7051f6afcdfc6cf4eb91677619115a628.
  Checks: tree_gap 0 (vs work/bl3_full), spine 0, datac on arith 0, simcheck2 6000 cycles 0 + 2000 random states 0,
  rbf.py OK. qcheck2: Quartus accepts placement/pins, LUTs 3/3 equal, 12 absorbed; 126 CRAM + 32 periphery diff bits
  (work/logs/qclass_inp6.txt). 107 of them are in the board-PASS sw_led qcheck2 diff too (same pin bundle). The 19 others
  all in (38,30): (11,b) register/LE_BUFFER bits of the pin-slot LEs (ours = sw_led ours = sw_led Quartus = 1, Quartus
  0 here because its build of this netlist feeds the LEDs differently), (-12,32)(-11,32)(1,30) LAB clock-control mux
  (known class in board-PASS designs) and (-18,35)(-17,35)(-8,30)(-2,31) line selects of Quartus's own routes.
  Expected: power-up LEDs 4-7 off; LED0..3 lit exactly when SW0..3 are ON (follow within microseconds); every KEY0 press
  toggles LED4 (one toggle per press, nothing on release); LED5 lit only while KEY1 is held; LED6/7 always off.
  FAIL split: LED0 wrong only -> feed-through copy from a pin register; LED5 -> E1 bundle path; LED4 -> edge logic.
- 2026-12-03 board test: pnr_inp6_open.rbf PASS (LED0-3 = SW0-3, KEY0 toggles LED4, LED5 while KEY1 held; KEY1/E1 path, LED5/F3 and feed-through from a pin register proven). First check was misread against the sw_led mapping.

## Item 2 (2026-12-03): direct hops into columns 36/40, R4 3-4 columns into 37/39
- Sweeps (row_horiz.py, default fitter, J=1, SNS=0,4,..,28): direct 35->36, 37->36, 39->40, 41->40 at dest rows 29..32
  (128, work/logs/rh_3640_direct.log); R4 34->37, 41->37, 35->39, 43->39 at dest rows 26..31 (192, work/logs/rh_3739_r4far.log).
- fuzz/row_horiz_36.json (new): 12 direct entries (35 I8/I12/I21/I25/I29, 37 I1/I9/I13/I16/I20/I24/I28), codes = the
  column-independent direct-link codes. fuzz/row_horiz_40.json (new): first 0 accepted, all 16 chains hit the artefact
  guard: (13,-3)(15,-4) are set in ALL 64 builds into column 40 (both sides, every slot). tools/row_horiz_accept.py now
  treats them as artefact for XD=40 only (backup scratchpad bak/row_horiz_accept.py.bak_art40) -> 15 entries, again
  the column-independent codes. Confirmed: in hz40's qcheck2 Quartus does not set them at (40,31) either.
- 37/39 MERGED, not replaced (backups scratchpad bak/row_horiz_3{7,9}_before_r4far.json): old entries + only the new
  far-source R4 entries. 37 +8 (34 I20 -> R4 X34 I9 -> line 9, phases 1/3 validated; 34 I13 -> R4 I5 -> line 19 phases
  1/2 single-select suspect; 41 I1 -> R4 X37 I20 -> line 2 phases 1/3 validated; 41 I5 -> R4 I19 -> line 2 unvalidated).
  39 +3 (35 I12 -> R4 X36 I5 -> line 19, phases 0/1/3). 43 -> 39: nothing accepted (chains vary).
  (A blind recompute would have dropped 3 of 39's 24 entries.)
- Regression (14 board files) byte-identical after the new tables.
- Board files (auto.py --labs .. --validated --place work/pnr/place/<N>.txt --qcheck, PNR_COLV_ONLY=99, SIMN=6000;
  script scratchpad auto4.sh, log work/logs/auto4.log). Same counter design as hz37 (LED0 ~6 Hz). Each: spine 0, datac on
  arith 0, simcheck2 6000 cycles + 1000 random states 0, rbf.py OK, Quartus routes the SAME hops; qcheck2 diff by position
  (work/logs/qclass_<N>.txt): 0 bits at any hop/LIM position; only clock spine (1836/1837), (1841,96) dest clock-line
  select, and the 6 source-LAB clock-control bits (-12,32)(-11,32)(-8,30)(-2,31)(1,30)(13,35) = the r4a/r4b class.
  * work/pnr_hz36_open.rbf sha256 0eb5e8b8db0fbcb6be426788493077af2d8c1d71f581e7409d5768cacea968d4: NEW direct
    (35,31) I12 -> (36,31) line 20 -> t N10 -> proven R4 I10 -> R4 X37 I3 -> (38,31) line 3. NEW tree L35x32_35x31_36x31_38x31.
  * work/pnr_hz40_open.rbf sha256 56e3e521d0060f33ae4238915580e4823f24e7b30cddb4deb870f9191bb5ca75: NEW direct
    (41,31) I20 -> (40,31) line 10 -> t N24 -> proven I24 -> (39,31) line 12 -> u N24 -> proven I24 -> (38,31) line 12.
    NEW tree L41x32_41x31_40x31_39x31_38x31 ((41,32) on I3).
  * work/pnr_r4f37_open.rbf sha256 baa6f440e12247884b2653e1657dcad3580932c66ab30f9325d700b507a527ed: NEW R4
    (34,31) I20 -> R4 X34 Y31 I9 -> (37,31) line 9 (phase 3) -> t N12 -> proven I12 -> (38,31) line 20. NEW tree L34x32_34x31_37x31_38x31.
  * work/pnr_r4f39_open.rbf sha256 5c073b6207c3f2ceae76af5c725756de4ff11fb4c4e81d91ae338842882c12ec: NEW R4
    (35,31) I12 -> R4 X36 Y31 I5 -> (39,31) line 19 (phase 3) -> t N24 -> proven I24 -> (38,31) line 12. NEW tree L35x32_35x31_39x31_38x31.
  Expected each: LED0 off at start, then steady ~6 Hz (toggle every 2^22 clk = 84 ms); LED1-7 off. FAIL -> new tree
  first (column 35 never run on the board; 34/36/40/41 were), then the new hop.
- 2026-12-04 board test: pnr_hz36, pnr_hz40, pnr_r4f37, pnr_r4f39 all PASS (LED0 ~6 Hz). Marked board PASS in row_horiz_36/40/37/39 (35 I12->36 line 20; 41 I20->40 line 10; 34 I20->R4 I9->37 line 9 ph3; 35 I12->R4 X36 I5->39 line 19 ph3); 4 trees added to proven_trees.json (backups scratchpad bak/pre_item2mark/). Column-40 artefact rule holds; columns 35/36 run.

## Item 3a (2026-12-04): M9K block RAM as ROM — tools/pnr/m9k_probe.py, bundle "m9k33"
- Scratchpad helpers moved to work/aux/ (regress_ft.sh now 19 board files incl. inp6/hz36/hz40/r4f37/r4f39, qclass2.py,
  auto4.sh, bak/ = backups of edited tools/tables).
- M9K columns are X22 and X33 (the +293-frame columns; column 33 = frames 1421..1713). Location assignment works per
  ram_block atom: set_location_assignment M9K_X33_Y31_N0 -to "altsyncram:rom|altsyncram_<hash>:auto_generated|ram_block1a<i>"
  (hash from db/altsyncram_*.tdf after a first compile; m9k_probe.build does both compiles).
- Interface measured like the pin bundle: specimen work/m9k_spec = altsyncram ROM 256x8 (address registered in the M9K,
  q unregistered) at M9K_X33_Y31, address bits from FFs at fixed slots MA0..7 = (38,32) N16..N30, data q[k] into LUTs
  at MQ0..6 = (38,31) N18..N30, MQ7 = (38,31) N0 (rings keep everything alive). Bundle fuzz/m9k_rom33.json = residual
  (models vs Quartus) 1131 CRAM bits (1061 in column 33, 68 = R4/C4 routes + 3 spine (1836,67/68/75) = the M9K's row
  clock) + the out31 LED bundle (no clashes) + MQ routes (lines 1,13,3,28,18,26,19,25 of (38,31), all into datad).
  pnr.py/simcheck2.py: new bundle name m9k33 (pseudo pins MA*/MQ* in the pins file); simcheck2 takes input ports of
  bundle-only pins from the bundle's routes (backups work/aux/bak/*.bak_m9k).
- Init map fuzz/m9k_init33.json: 11 designs (content bit j of index addr*8+bit) + all-0 + all-1 on the same fixed fit:
  all-0 vs all-1 differ in exactly 2048 CRAM bits (frames 1556..1683), each decodes to a unique (addr, bit): 2048/2048,
  no duplicates. emit.py (bundle m9k33) writes work/<name>/rom.hex (one hex word per line) through this map.
- tree_gap.py caveat: run on an rbf carrying the M9K bundle, it records the M9K's spine bits (1836,67/68/75) as tree
  gaps; removed by hand from clock_tree_L37x33_37x32_38x32_38x31.json (only (1836,137/207),(1837,171/241) kept).
- Carry-chain limit hit: a chain may not end at N30 (undecoded carry-out bits), so the address counter on MA0..7 (ending
  at N30) is LUT ripple logic (a[k] ^= t & a[0..k-1]).
- Board file work/pnr_rom8_open.rbf sha256 aa563daa8956d902cba4891d875f9d922705854e275564968d79701ac5f7cd93
  (work/pnr/rom8.v, rom8.pins, place t 37,32,28; work/pnr_rom8/rom.hex = gray code a ^ (a >> 1)).
  auto.py --pins work/pnr/rom8.pins --bundle m9k33 --labs 37,33:37,32:38,32:38,31 --proven: 42 LUTs/49 DFFs -> 51 LEs;
  prescaler p (23-bit chain) in (37,33)/(37,32), tick t (37,32) N28 -> proven hzB I29 -> (38,32) line 28 (only inter-LAB
  hop); NEW tree L37x33_37x32_38x32_38x31 (Quartus, all I5).
  Checks: datac on arith 0; spine vs tree build: exactly the 3 M9K clock bits (Quartus sets the same 3 in its own build of
  the M9K design); simcheck2 6000 cycles 0 + 500 random states x 41 registers 0 (MQ treated as random inputs); rbf.py OK.
  qcheck2 not applicable (MA/MQ are not real pins). Instead: Quartus build of the same ROM design with the gray contents
  (work/m9k_gray, its own fit with the fixed slots): column-33 frames 1421..1713 IDENTICAL to ours (0 bits; spec vs gray
  differ in 1022 there = init), and all 68 non-column-33 M9K bundle bits equal.
  Unproven: the new tree, the whole M9K bundle (mode, clock, address/data routes), the init map.
  Expected: LEDs show gray(a), a steps every 2^23 clocks (168 ms, ~6 steps/s), all off at start. EXACTLY ONE LED
  changes per step. LED0: off, on, on, off, off, on, on, off... (period 4 steps, 0.67 s); LED1 period 8 steps, LEDk
  period 2^(k+2) steps; LED7 first lights after 128 steps (~21 s) and stays on 128 steps; full cycle 256 steps (~43 s).
  FAIL split: all dark -> M9K clock / tree; LEDs on but more than one changing per step -> init map or data routes;
  pattern of a plain binary counter -> init map wrong but ROM works.
- 2026-12-04 board: pnr_rom8_open.rbf (aa563daa) FAIL: all 8 LEDs steady on.
  Diagnosis: the bundle was a residual against the models of the spec, and the models DID decode some M9K-route bits
  from the spec's pips (MQ line -> LUT datad LIM selects in (38,31), one R4 -> line select pair (1840,117)(1841,116)).
  The open design has no pips for M9K nets (pnr routes pins only to the slot port, like the io bundle where the models
  decode nothing of the pin routes), so those bits were never written: all 8 MQ LUTs had datad unconnected -> read 1
  -> l = 0xFF -> all LEDs on. (Same mechanism worked for io_all because there the models decode none of the route.)
  Fix (m9k_probe.spec, v1 backup work/aux/bak/m9k_probe.py.v1 + m9k_rom33.v1.json): residual against the models of a
  copy work/m9k_specf whose pips lack every M9K route pip (R4/C4/M4K/M9K nodes, LE_BUFFERs feeding them, MQ line ->
  LUT ports) -> bundle 1145 CRAM bits: +15 ((1840,117)(1841,116) line select, 13 LIM bits frames 1850..1856 row 31),
  -1 ((1839,112)=0). MA LE_BUFFER selects already matched Quartus (frame +8 of (38,32) identical to m9k_gray).
  Lesson: a bundle must be the residual against a model that knows NOTHING of the bundled nets' routes.
  Note: work/pnr_rom8_open.rbf was re-emitted with the fixed bundle (now = rom8b); the failed file is gone (sha above).
- Retry files (same placement, tree, design; only the bundle fix):
  * work/pnr_rom8b_open.rbf sha256 6cb4ecf91575e90bad97e10737db5e1745a8f4f0cb7c1f1a2b5084e6864cefe1 (gray contents).
    Expected as for rom8: all off, then gray code ~6 steps/s, exactly one LED changes per step, LED0 period 4 steps.
  * work/pnr_rom8c_open.rbf sha256 92df3fd6191d8e91a62a5cff1e3b8218617e90f529258122b23e0bcca95e2abd: bisect, every word
    0x55 (address path irrelevant): LEDs 0,2,4,6 on and 1,3,5,7 off, steady (within ~1 us of start).
  Both: col-33 frames = Quartus m9k_gray / init map; spine = tree build + the 3 M9K clock bits; rbf.py OK; regression 19 SAME.
  Read: rom8c OK + rom8b steady/wrong -> address path or M9K clocking; rom8c all on again -> data path/LIM still wrong;
  rom8c all off -> M9K output/power-up or LED regs not loaded.
- 2026-12-04 board: pnr_rom8_open.rbf (aa563daa) FAIL: all 8 LEDs steady ON.
  Cause (found): the open flow has no pips for the bundle nets (pnr routes pseudo/real pins only to the slot LUT port, the
  IO/bundle supplies the rest), but the m9k residual was taken against a model of the spec that DID include Quartus's
  pips for those nets, so modelled bits were left out of the bundle: the (38,31) LIM select of each MQ LUT's datad
  (13 bits, frames 1850..1856) and one R4 -> line select ((1840,117)(1841,116)). Our MQ LUTs (mask = datad) therefore
  read an unconnected input = 1 -> l = FF -> all LEDs on. (The pin bundle io_all never had this: Quartus's IO pips are
  not modelled.)
  Fix (m9k_probe.py spec, v1 backups work/aux/bak/m9k_probe.py.v1, m9k_rom33.v1.json): the residual is taken against
  work/m9k_specf = the spec with every pip on R4/C4/M4K/M9K nodes, LE_BUFFERs feeding them and the lines they reach
  removed (91 pips) -> bundle 1145 CRAM bits; v2 - v1 = exactly those 15 bits (+ (1839,112) no longer forced 0).
  Re-emit of the old dir with the v1 bundle reproduces aa563daa byte for byte; rom8b differs from it in only these 15 bits.
  LE_BUFFER selects of the MA FFs are equal to Quartus's gray build (no change needed).
- Retry files (same pnr dir/placement/tree as pnr_rom8; only the bundle (and rom8c the contents) differ):
  * work/pnr_rom8b_open.rbf sha256 6cb4ecf91575e90bad97e10737db5e1745a8f4f0cb7c1f1a2b5084e6864cefe1: gray contents,
    expected as stated above for rom8 (one LED changes per step, ~6 steps/s, LED0 period 4 steps).
  * work/pnr_rom8c_open.rbf sha256 92df3fd6191d8e91a62a5cff1e3b8218617e90f529258122b23e0bcca95e2abd: bisect, contents
    0x55 at every address -> LED0/2/4/6 on, LED1/3/5/7 off, steady (independent of the address counter). Tests data
    path + init + M9K clock/read without the address path.
  Both: column 33 = Quartus gray build (rom8b; rom8c differs only in init), spine = tree build + the 3 M9K clock bits,
  rbf.py OK; simcheck2/random states as rom8 (logic unchanged). An "LEDs = address counter" bisect does not place
  ((38,32) -> (38,31) has one proven hop).
  Reading: rom8c right + rom8b wrong -> address path/clock (MA routes); rom8c all on again -> data path still open;
  rom8c all off -> M9K output 0 (clock/read enable).
- 2026-12-04 board: pnr_rom8c PASS (LED0/2/4/6 on, steady), pnr_rom8b PASS (gray code, one LED per step). M9K bundle v2 (1145 bits), init map fuzz/m9k_init33.json and tree L37x33_37x32_38x32_38x31 board-proven (marked in m9k_rom33.json / proven_trees.json).

## Item 3b (2026-12-04): embedded 9x9 multiplier — tools/pnr/mul_probe.py, bundle "mul42"
- Multiplier columns are X13 and X42 (the +25-frame columns; column 42 = frames 1998..2022). Atoms cycloneive_mac_mult +
  cycloneive_mac_out (instantiated directly), locations DSPMULT_X42_Y31_N0 / DSPOUT_X42_Y31_N2 (one block per LAB row).
- Spec work/mul_spec: unsigned 9x9, no input/output registers, p = {0,a} * {0,a}; a[k] from MA0..7 = (38,32) N16..N30
  (same slots as m9k33), p[7:0] into LUTs at MP0..7 = the MQ slots ((38,31) N18..N30, N0). Residual against a model
  WITHOUT the multiplier route pips (89 dropped, the M9K-v1 lesson): 112 own CRAM bits, only 4 in column 42; the rest =
  the block's input/output interconnect in column 41's right frames (1976..1997) + R4/C4 + (38,31)/(38,32) LIM/line
  selects; no clock (unregistered). MP routes: lines 16,34,33,27,2,19,21,32, ports datad/datac. + out31 LED bundle (no
  clash) -> fuzz/mul42.json. pnr.py/emit.py: bundle name mul42.
- Board file work/pnr_mul8_open.rbf sha256 2ac36dd7245ec15029d31e7df42ff6cac051e254a007bab06677d67d43667d6e
  (work/pnr/mul8.v = rom8.v with the ROM data replaced by the product, mul8.pins, place t 37,32,28; auto.py --bundle
  mul42 --labs 37,33:37,32:38,32:38,31 --proven: same placement/hop/tree as the board-PASS rom8b, tree proven).
  Checks: spine diffs 0, datac on arith 0, simcheck2 4000 cycles 0 + 500 random states 0, rbf.py OK; frames 1940..2049
  (columns 40-42) and every multiplier bundle bit equal to Quartus's spec build except out31 LED-route bits (proven).
  Unproven: the multiplier bundle (mode, input/output routing).
  Expected: all LEDs off at start, then a steps every 168 ms (~6/s) and LED0..7 = (a*a) mod 256. Signatures: LED0
  toggles every step (a odd), LED1 never lights (squares mod 4 are 0/1), LED2 on exactly at a = 2, 6, 10, 14, ...
  First steps (LED0..LED7): 0 00000000, 1 10000000, 2 00100000, 3 10010000, 4 00001000, 5 10011000, 6 00100100,
  7 10001100, 8 00000010, 9 10001010, 10 00100110, 11 10011110, 12 00001001, 13 10010101, 14 00100011, 15 10000111,
  16 00000000. FAIL split: all on -> MP LIM/route open (like rom8 v1); LED0 toggling but upper bits wrong -> input/
  product routing; frozen -> multiplier not driven.
- Regression: 19 board files + rom8b/rom8c byte-identical (work/aux/regress_ft.sh now has 21).
- 2026-12-04 board: pnr_mul8 PASS (LED0 toggles each step, LED1 never, LED2 every 4th step, upper bits = a*a mod 256). mul42 bundle board-proven (marked in fuzz/mul42.json).

## Item 4 (2026-12-04): a ROM-programmed design — LED sequencer with program loop (work/pnr/seq.v)
- Chosen over a UART/CPU because of current reach: (38,31) is completely taken by the 8 MQ slots + 8 LED slots, and the
  only proven links into/out of it from (38,32) are the column-38 N0/I1 up link and N30/I30 down link, so at most ONE
  ROM data bit can reach logic outside (38,31); a CPU needs the whole instruction word in its LAB. A UART needs a GPIO
  output pin bundle (not measured; DE0-Nano GPIO headers never probed) and a serial adapter to observe.
- Design: program counter a (LUT ripple, MA0..7) steps on tick t (2^23 clocks); ROM word bits 6..0 -> LED0..6, bit 7 ->
  LED7 and "last word": at the next tick a := 0. q[7] goes MQ7 (38,31) N0 -> I1 -> (38,32) line 29 into the PC logic
  (real control flow from ROM data). Program work/pnr_seq/rom.hex: 01 02 04 08 10 20 40 20 10 08 04 02 55 2A 55 2A 7F 00 80.
- auto.py --bundle m9k33 --labs 38,33:38,32:38,31:37,33:37,32 --proven --feedthru 4 (4-LAB set: 70 LEs > 64 slots):
  NO feed-through needed in the end; hops (37,32) I29 -> (38,32) line 28 (hzB, proven) and (38,31) I1 -> (38,32) line 29;
  tree = kauto's L38x33_38x32_38x31_37x33_37x32 (board-proven; clock lines (37,33)/(38,33) on I3 as measured).
- tools/tree_gap.py: optional 4th argument = block bundle; its positions are never written as tree gaps; auto.py passes
  it for m9k33/mul42 (the auto run had again added the M9K's (1836,67/68/75) to the kauto tree file: restored from git).
  Backups work/aux/bak/tree_gap.py.bak_m9k, auto.py.bak_m9k.
- work/pnr_seq_open.rbf sha256 ca4d19d1c5e69c2bf9f08d709b6ef2c77d59b6d3f04fe89d416d0969d7dd990e. Checks: spine = tree build +
  the 3 M9K clock bits, datac on arith 0, simcheck2 4000 cycles 0 + 1000 random states x 41 registers 0, rbf.py OK; column
  33 vs Quartus gray build differs only in init frames 1556..1683 (contents). Regression 22 files byte-identical.
  New vs proven: q7 from an MQ slot register through the up link into logic (link proven at row 30->31 before, here 31->32
  under PNR_PROVEN_ONLY), the PC's synchronous jump.
  Expected: LED0 lit right after configuration; one step every 168 ms (~6/s), 19-step loop (~3.2 s): dot LED0 -> LED6
  and back to LED1 (12 steps), LED0/2/4/6, LED1/3/5, LED0/2/4/6, LED1/3/5, LED0..6 all on, all off, LED7 alone, then
  LED0 again (repeats forever). FAIL: after "LED7 alone" ~40 s dark then restart -> jump (q7 path) broken.
- 2026-12-04 board: pnr_seq_open.rbf PASS — full 19-step loop, LED7 step goes straight back to LED0 (jump via ROM bit 7 works).
  Board-proven: column-38 up link (38,31) N0 I1 -> (38,32) line 29 at row 31->32 (before only 30->31), an MQ slot register
  feeding logic outside (38,31), ROM-driven control flow. Copied to examples/de0nano_seq_autoplaced.{rbf,v,pins,rom.hex}
  (sha256 in examples/openflow.sha256). Items 1-4 of the 2026-12-03 request complete.

## Item 5 (2026-12-04): GPIO_0 header outputs, UART TX from the M9K ROM, column-38 up/down links at rows 32/33
- DE0-Nano pin map from Terasic's public user manual v1.9 (Table 3-6, Fig 3-8). JP1 (GPIO_0) pin numbers: 2 = GPIO_00 D3, 4 = _01 C3,
  5 = _02 A2, 6 = _03 A3 ... 35 = GPIO_028 C11, 36 = _029 B11, 37 = _030 A12, 38 = _031 D11, 39 = _032 D12, 40 = _033 B12; 11 = VCC_SYS (5 V),
  29 = 3.3 V, 12 and 30 = GND. Pin -> I/O cell coordinates from a Quartus fit of all 34 GPIO_0 pins as outputs (work/gp_scan, fit.rpt
  "Output Pins"): top row Y34, C11 X38, B11 X40, A12 X43, B12 X43 (LED pins A15 X38, A11 X40, A13/B13 X49); the 4 chosen pins are the GPIO_0 ones nearest LAB column 38.
- Bundle (tools/pnr/gpio_probe.py): GPIO output slots in LAB (38,32): C11 N2, B11 N4, A12 N6, B12 N8 (FF = N+1). Specimen work/gpio_spec = toggle ring of the
  4 slot FFs, each driving its pin, LED0 (38,31) N2 self-toggling (so its decoded path is no residual). Residual taken against the models of work/gpio_specf =
  the spec with R4/C4/IO pips (and LE_BUFFERs feeding them) removed (M9K-v1 lesson), clock-model = clock_tree2 (RESID_TREE env in io_probe.residual).
  Spine frames 1836/1837 bits (6) dropped from the GPIO part: they are tree-gap bits of the 2-LAB model tree, not pin routes. Result fuzz/gpio32.json = 33 CRAM +
  42 periphery bits of the 4 pins (+ the out31 LED1..7 bits, no clash) = bundle "gpio32"; fuzz/gpio32n.json = the 75 GPIO bits only ("gpio32n", leaves (38,31)
  N4..N16 free). Quartus routes (top.rcf): C11 LE_BUFFER I2 -> C4 X38Y33 -> LOCAL_INTERCONNECT X39Y34 -> pin; B11 R4 X38Y32 -> C4 X40Y33; A12 R4 X39Y32,
  R4 X43Y32 -> C4 X42Y33; B12 R4 X38Y32 I16, R4 X42Y32 -> C4 X42Y33 (X43Y34 interconnect).
- Joint specimen (gpio_probe.py m9k -> work/m9kgpio_spec): the M9K ROM interface (MA0..7, MQ0..7) AND the 4 GPIO pins in ONE Quartus design ->
  fuzz/m9kgpio.json (bundle "m9kgpio"): identical to m9k33 + the 75 GPIO bits (0 value differences, 0 bits only in the old bundle, so Quartus chose the
  same routes for both; wires disjoint).
- tools/pnr: pnr.py BUNDLES gpio32/gpio32n/m9kgpio, emit.py same, auto.py passes m9kgpio.json to tree_gap.py, io_probe.py residual RESID_TREE env,
  uart_check.py (ROM readback through the init map + behavioural run + ideal UART receiver), uart_qcheck.py (Quartus build of our netlist + altsyncram + real pin).
  Backup scratchpad-style: work/aux/bak/pnr.py.bak_gpio.
- tree_gap.py pollutes shared tree files (it adds design-specific bits): after each auto run the shared tree was restored with git checkout; gp1 uses the copy
  fuzz/clock_tree_gp1_gap.json (= 6-LAB tree + gap bit (1837,292,1)=0; auto.json TREE points at it, re-emit reproduces the sha).
- Regression: 22 board files byte-identical (work/logs/regress_gpio.log) after the tool changes.

### 5a GPIO blink test (work/pnr/gp1.v, gp1.pins): bundle gpio32
- 25-bit prescaler p (carry chain, (37,32) N0 .. (37,31) N16) -> tick t (37,31) N28 -> hop I29 -> r toggles at the LED0 slot (38,31) N2 every 2^25 clocks (0.671 s)
  -> LED0 and (hop (38,31) I2 -> C4 -> (38,32) line 11) copies at the GPIO slots C11, B11, A12; B12 = s <= p[14] (1.526 kHz square wave) through hop I29 (37,32) -> (38,32) line 28.
  LAB set 38,32:38,31:38,30:37,32:37,31:37,30 = board-proven 6-LAB tree; hops all board-proven kinds.
  * work/pnr_gp1_open.rbf sha256 96357b9c5d63f5ed8dfa14ba1d0de62f9a82b466399d608d9aa2ab38a9997e58
  * work/pnr_gp1a_open.rbf sha256 610078aec38ce70645ae3f0c0b23d8506735b981c140bb8a80a2cc3748eae303 (fallback: no square wave, B12 = copy of r; 4-LAB seq tree L37x33_37x32_38x32_38x31)
  Checks: spine diffs 0, datac on arith 0, simcheck2 6000 cycles + 1500 random states 0, rbf.py OK. qcheck2 (Quartus compile of our placement + pins): periphery bits of the
  4 GPIO pins all equal Quartus's; CRAM: Quartus chose other R4 wires for B11/A12/B12 in that build (like the LED pins, known class), C11's route is identical to the bundle.
  Expected: LED0 off at start; LED0 and JP1 pins 35, 36, 37 (C11, B11, A12; GND = pin 30) toggle together every 0.67 s (0.75 Hz, 50 % duty) starting low;
  JP1 pin 40 (B12) = 1.526 kHz square wave (multimeter ~1.65 V, scope 3.3 V pk). gp1a: pin 40 slow as well.
  Note: the bundle drives all 4 GPIO pins and LED1..7 (low when unused): do not wire anything driving them.
  FAIL split: LED0 blinks but no pin -> pin bundle; pins 35-37 ok / 40 not -> hop (37,32) I29 -> (38,32) line 28 + chain tap.
- Fast-check of the GPIO bits' independence: in the m9kgpio build against Quartus's own build of the UART netlist (below) the 7 CRAM bits of C11 equal Quartus's; the other
  26 GPIO CRAM bits differ only because Quartus leaves the unused pins B11/A12/B12 at their default (Quartus value = model-only value for all 26).

### 5b UART TX 115200 / 9600 8N1, "DE0 open flow\r\n" (work/pnr/uart.v, uart9600.v, uart.pins), bundle m9kgpio
- The line level is stored in bit 7 of 256 M9K words, one word per bit time (idle 16 words, 15 chars x 10 bits, idle to 256; rom made by tools/pnr/uart_rom.py
  = work/pnr_uart*/rom.hex, 0x80 = line high). Baud tick: phase accumulator (14-bit acc += 38, msb rising edge: 115967 baud, +0.67 %; 9600 variant 20-bit acc += 201:
  9584 baud, -0.16 %) -> 8-bit address counter on MA0..7 -> M9K -> q[7] -> MQ7 reg (38,31) N0 -> up link I1 -> (38,32) line 29 -> TX register at the C11 slot (38,32) N2.
  (A first version used a 9-bit counter with synchronous reload + compare: it needs two LEs per bit and never placed; the accumulator is a pure carry chain.)
  auto.py --bundle m9kgpio --labs 37,33:37,32:38,32:38,31 --proven --feedthru 4 (feedthru only enables the column-38 vertical links); same tree/hops as board-PASS seq (hzB + column-38 up link).
  * work/pnr_uart_open.rbf sha256 c5885a8f59547e2960455cbed8d75b8670da5fd43670b4518aad67e6fc42939e (115200)
  * work/pnr_uart9600_open.rbf sha256 10e1478c5f4096331e2128e18bd691a9b0101d68ea7b87b9e39907732701c09c (9600)
  Checks: simcheck2 4000 cycles + 1000 random states 0 (both), rbf.py OK, spine diffs 3 = the M9K clock bits, uart_check.py: ROM read back from the .rbf, run 300000 clocks,
  ideal receiver at 115200 decodes "DE0 open flow\r\n" x3 (9600: 2+ copies in 60 ms). uart_qcheck.py pnr_uart (Quartus build of the same netlist + altsyncram + C11): M9K
  init frames 1556..1683 identical (all 8 data bits kept alive), column-33 non-init diffs 11 (= MQ0..6 routes that Quartus makes to a dummy LUT), C11's 7 CRAM bits and
  its periphery bits equal, remaining diffs = unused pins/LEDs and Quartus's own hop routes (same classes as before).
  Expected: JP1 pin 35 (GPIO_028 / C11, 3.3 V LVTTL, GND = pin 30) idles high (after ~60 ns low at configuration); the 150-bit frame train repeats every 256 bit times:
  115200: every 2.2 ms (continuous scroll ~450 lines/s), 9600: every 26.7 ms (~37 lines/s). 8N1, LSB first. 3.3 V USB-serial adapter RX <- pin 35, GND <- pin 30; do not connect its TX or 5 V.
  The 115200 variant is +0.67 % off nominal (fine for any UART). Pins 36/37/40 and LED1..7 are driven low.
  FAIL split: nothing -> check M9K (rom8b/seq proved it); garbage -> baud (try 9600 first); line stuck low/high -> TX slot route (gp1 tests the pin).

### 5c Column-38 vertical links at rows 32/33 (work/pnr/g2.v, g3.v), bundle gpio32n
- g2 (LAB set 38,33:38,32:38,31, tree L38x33_38x32_38x31 (existed, not board-proven), clock line I3 for (38,33)): 13-bit prescaler chain in (38,33) tick at N30 -> DOWN link 33 -> 32 (NEW:
  LE_BUFFER (38,33) I30 -> (38,32) line 15) -> 9-bit stage -> feed-through copy at (38,32) N30 -> DOWN link 32 -> 31 (I30, known) -> LED0 (38,31) N2; up link 31 -> 32 (I1, known).
  GPIO C11 = copy. * work/pnr_g2_open.rbf sha256 7831e850b9d6c44b8d2bdf2e6f9edbf7d8ca8f6799b99c9af432787f861a34c7. Expected: LED0 and JP1 pin 35 blink ~6 Hz (toggle every 2^22 clocks).
- g3 (LAB set 38,33:38,32 only, tree L38x33_38x32, built by auto in this item): stage A 10-bit chain in (38,32), tick at N0 -> UP link 32 -> 33 (NEW: LE_BUFFER (38,32) I1 -> (38,33) line 29) ->
  13-bit stage in (38,33), r toggles at N30 -> DOWN link 33 -> 32 (NEW, I30) -> C11 register. * work/pnr_g3_open.rbf sha256 f60862238d016bbcb53c50500e6e2879e35546145ed7423365f3835d3cea3972.
  Expected: JP1 pin 35 = 3 Hz square wave (toggle every 2^23 clocks, 168 ms); no LED activity (LED0 unused).
- Checks (both): simcheck2 4000 cycles 0, spine 0, datac 0, qcheck2: Quartus picks the same hops (LE_BUFFER I1 up / I30 down -> the same line codes); diffs vs Quartus = the 26 GPIO bits
  of the pins this design does not use, the known LAB clock-pair bit (1869,196,0) and, for g3, the LED0 path bits (LED0 absent in Quartus's build); 0 bits at any hop/LIM position.
- Unproven (board): everything in 5a-5c; the new trees L38x33_38x32_38x31 and L38x33_38x32; GPIO bundle (pins never driven on a board before).
- What still blocks a CPU: reach. A pair of LABs has 1-3 board-proven hop buffers (column 38: one up and one down link per LAB, i.e. ONE net each way), so a datapath
  wider than a few signals cannot cross LABs; no general router over R4/C4 for arbitrary nets; M9K data leaves (38,31) as one bit; no LUT-RAM; carry chains must not end at N30;
  logic sits in columns 34..41, rows 29..33 only; no PLL/second clock. A CPU needs a dozen-plus wide buses between LABs.

### 5d Review corrections (same day, before hand-off)
- Four bits of the GPIO part of the bundle, (1840,185,0) (1841,185,0) (1840,197,0) (1841,196,0), are the specimen's TOGGLE-RING legs (LE_BUFFER I4 -> line 1, I8 -> line 3
  of (38,32)), not pin routes: Quartus leaves them unset in its gp1a build although all four pins are used. None of the six designs uses lines 1 or 3 of (38,32)
  (grep of pips.json), but they were removed anyway: fuzz/gpio32.json 272 -> 268 bits, gpio32n 75 -> 71, m9kgpio 1415 -> 1411 (v1 backups work/aux/bak/*.v1.json,
  field ring_bits_removed). All six .rbf re-emitted: the sha256 values above are the post-fix ones; regression 22 byte-identical again.
- uart_check.py re-run after the fix: 115200 (400000 clocks) and 9600 (6000000 clocks, 4+ copies) decode "DE0 open flow\r\n" repeatedly: OK.
- uart_qcheck.py on pnr_uart AND pnr_uart9600 (Quartus build of our netlist + altsyncram + C11, our models + bundle on Quartus's routing): periphery 112 diffs =
  80 LED1..7 bundle bits + 30 bits of the unused GPIO pins B11/A12/B12 + 2 at (1190,5),(1191,7) (LED0/dummy pin A15 of the check design); the 12 periphery bits of C11 equal.
  CRAM: 22 of the 29 GPIO-only bits differ = the unused pins; the 7 C11 bits equal. M9K column 33: 11 diffs, none in the init frames 1556..1683, 7 at M9K bundle
  positions (q0..6 routes: Quartus routes them to its dummy LUT), 4 at (1685,110)(1689,108)(1694,66)(1694,102) = M9K port bits the models decode from Quartus's
  dummy-logic routes (not investigated further).
- gp1 itself was only classified through gp1a's qcheck (same bundle, same slots); gp1's own 172-bit diff is the same classes (unused LED1..7, Quartus's alternative R4 wires for B11/A12/B12).
- g2 qcheck diff additionally has six spine bits (1837,207/208/215/228/229/236) (LAB (38,33) clock-line class: our clock tree vs Quartus's LABCLK routing); periphery diffs of g2/g3 =
  LED1..7-free (gpio32n) so only the 3 unused GPIO pins (+ LED0 in g3).
- g2.v: the placement went DOWN only (33 -> 32 -> 31, plus the known up link 31 -> 32); the up link 32 -> 33 is tested by g3 (forced with a 2-LAB set). Test g2 first.
- 2026-12-04 board: pnr_g2_open.rbf PASS (LED0 blinks steadily ~6 Hz; pin 35 not probed): column-38 down link (38,33)->(38,32) board-proven.
- 2026-12-04 board: pnr_gp1_open.rbf LED part PASS (LED0 toggles ~0.67 s); GPIO pins not probed.
- 2026-12-04 board: UART PASS via FT232 adapter on JP1 pin 35 (GPIO_028, C11) / GND pin 30. pnr_uart9600_open.rbf: 2568 bytes in 5 s = 171 complete "DE0 open flow\r\n" lines, no errors (capture rate 514 B/s at 9600 and 6117 B/s at 115200: the ROM pass is 256 bit times with 150 data bits, so the expected rate is 15 B per 256 bit times = 562 / 6795 B/s; the capture got ~91 % of that over a short pyserial window, lines intact). pnr_uart_open.rbf: 18352 bytes in 3 s, 1223 complete lines, no errors at 115200. GPIO output bundle gpio32 (C11) and the M9K-ROM-driven UART TX are board-proven.
- 2026-12-04 board (pin 35 watched through the FT232 RX at 9600: each low phase gives a 0x00 break byte): pnr_g3_open.rbf PASS, pin 35 low every 0.35-0.41 s (~2.8 Hz, expected ~3 Hz): column-38 up link (38,32)->(38,33) board-proven. pnr_gp1_open.rbf: pin 35 low every 1.47 s (expected 1.34 s period from 0.67 s toggles; both runs read ~7-10 % slow, timing from host-side read timestamps over USB/IP), so pin 35 follows LED0. Pins 36/37/40 not probed.
- 2026-12-04 board, JP1 pin sweep (serial RX, board reloaded after each wire move: touching the header can reset it into the factory image): plain Quartus design (C11/B11/A12/B12 = c[25]/c[24]/c[23]/c[22], uncompressed rbf) toggles on pin 36 (B11, 0.72 s period) and pin 40 (B12, ~0.17 s), so the JP1 map is right. pnr_gp1_open.rbf: pins 35 (C11) and 37 (A12) PASS, pins 36 (B11) and 40 (B12) FAIL (silent). B11/B12 bits were never compared against a Quartus build that uses those pins. Under investigation. (An earlier "pin 36 silent" run used a compressed Quartus rbf, which JTAG rejects; the board then reboots its factory image.)

### 5e (2026-12-04, later): B11 / B12 silent on the board -> GPIO bundle fix, pnr_gp1/gp1a rebuilt, new pnr_gp4_open.rbf
- Board facts (JP1 through a serial adapter's RX): a plain Quartus 13.1 design (uncompressed rbf, ON_CHIP_BITSTREAM_DECOMPRESSION OFF; a compressed rbf fails JTAG config silently and the
  board reboots its factory image; counter c, C11 = c[25], B11 = c[24], A12 = c[23], B12 = c[22], 3.3-V LVTTL) toggles on pin 36 (B11) and pin 40 (B12): the pin map is right.
  Open flow pnr_gp1_open.rbf (old sha 96357b9c...): LED0 toggles, pin 35 (C11) and 37 (A12) toggle with LED0 = PASS; pin 36 (B11) and pin 40 (B12, the 1.5 kHz wave) SILENT = FAIL.
  g3/uart on C11 pass. Until now only C11's bits had been compared against a Quartus build that uses the pin.
- Root cause: bundle specimen artefact. gpio_spec was a toggle RING (slot k fed by slot k+1). For the slots N4 / N8 (B11 / B12) Quartus then sends the FF through LE_BUFFER I4 / I8 to a local
  line (ring leg) and drives the pin from I5 / I9, whereas C11 / A12 (N2 / N6) use a direct LOCAL_LINE for the ring and I2 / I6 for the pin. The bit models know the ring pips
  (FF -> LE_BUFFER I4 / I8), so the model absorbed bits that a pin-only slot needs: the residual (Quartus minus pin-blind model) lacked the 4 CRAM bits (1874,185,0) (1874,193,0)
  (1876,185,0) (1876,193,0) (the FF -> LE_BUFFER I4 / I8 source selects of LAB (38,32)); gp1 has no ring, so they were never set and Quartus's own pin-only route (I4/I8 -> R4 X39Y32 ->
  C4) never existed. Exactly the two pins that failed. The 5d "ring legs removed" step was a symptom treatment; its statement that Quartus leaves those bits unset was only true for
  the other two bits (1840/1841) and is superseded. Diagnosis by data: Quartus build of gp1's own netlist (work/pnr_gp1_q, via qcheck2) picks I4 -> R4 X39Y32 I4 -> C4 X41Y33 I3 for B11 and
  I8 -> R4 X39Y32 I10 -> R4 X43Y32 I12 -> C4 X43Y33 I9 for B12 (old bundle: I5 / R4 X38Y32 I2 and I9 / R4 X38Y32 I16, C11 and A12 identical to the bundle: PASS); qcheck2 diff vs Quartus
  172 -> 133 CRAM bits (the 39 pin-path bits are gone), and all 78 bits of gpio32n equal Quartus's bits in the build of gp1 / gp1a.
- Changes: tools/pnr/gpio_probe.py: specimen is now ring-free (every slot self-toggles, ring=False), gpio32n (GPIO only, 78 bits) from it; gpio32 (GPIO + LED1..7, 264 bits) from a second
  ring-free specimen work/gpio_spec3 with LED1..7 used too (so LED3 = A11, which shares periphery bits with B11, is consistent in ONE Quartus run; the old merge took board-proven out31 LED
  bits next to GPIO bits of a run with unused LEDs); m9kgpio = old m9kgpio with ONLY its GPIO part replaced by gpio32n (M9K part and LED part unchanged, board-proven UART bits kept).
  Backups work/aux/bak/{gpio32,gpio32n,m9kgpio}.v2_ring.json, gpio_probe.py.bak_item5e, m9kgpio.v3_ringfree_joint.json (Quartus joint M9K+ring-free run, not used: other M9K route bits).
  Old specimen dirs work/gpio_spec_ring, m9kgpio_spec_ring. Regression: 22 files byte-identical (work/logs/regress_gp4fix.log). pnr_g2/g3/uart/uart9600 .rbf were NOT re-emitted (board-proven;
  a re-emit now differs in 87 bytes = B11/A12/B12 route bits that are only driven low there).
- Rebuilt (re-emit, same placement/tree as before): * work/pnr_gp1_open.rbf sha256 5b3fb300e17d02e1fa4b43b54fef11d55ce2f1fab72ddf8f52657fabfa9aa692
  * work/pnr_gp1a_open.rbf sha256 b4de9eefcc7bb070bc5e9d8ec2ec394aa69ee0f948f5aff5d0895e2758d982c8 (the 6e3a.../4fee... values of the intermediate GPIO-only fix are superseded).
  Expected unchanged: LED0 and pins 35/36/37 toggle every 0.67 s (period 1.34 s), pin 40 = 1.526 kHz square wave (gp1a: pin 40 = copy, 0.67 s).
- New test work/pnr/gp4.v (+gp4.pins), bundle gpio32, labs 37,33:37,32:38,32:38,31, tree fuzz/clock_tree_gp4_gap.json (= kauto 4-LAB tree + gap bits; the shared tree file was restored):
  22-bit prescaler (37,33)/(37,32) -> tick t (one pulse per 2^22 clocks = 83.9 ms) -> hop (37,32) I29 -> (38,32) line 28 (as gp1) -> 4-bit carry-chain counter whose FFs ARE the GPIO slot
  registers (38,32) N2/N4/N6/N8; t2 (t one clock later) -> down link (38,32) I30 -> (38,31) line 15 -> second counter in (38,31) N2/N4/N6/N8 = LED0..LED3 slot registers. LED4..7 not in the design.
  * work/pnr_gp4_open.rbf sha256 a6f489e13de5206b917557a66f24f429a3e44caee108df35864104a861ec5bce
  Checks: simcheck2 3000 cycles + 1500 random states 0 mismatches (gp1, gp1a, gp4), spine diffs 0, datac on arith 0, rbf.py OK; qcheck2 gp4: CRAM diff vs Quartus 89 bits (LED4..7 /
  unused cells + A11 route choice), periphery 56 (unused LED4..7 cells driven low here vs Quartus's, A11 alternative route). Not board-tested.
  Expected (50 MHz clock, all start low, first toggle after ~42 ms): pin 35 C11 / LED0 = k0 toggles every 83.9 ms (period 168 ms, 5.96 Hz); pin 36 B11 / LED1 = k1 period 336 ms (2.98 Hz);
  pin 37 A12 / LED2 = k2 period 671 ms (1.49 Hz); pin 40 B12 / LED3 = k3 period 1.342 s (0.75 Hz). (C11 is the FASTEST here: carry-chain order; qgpio had C11 slowest.)
  FAIL split: LEDs ok but pins silent -> pin bundle; LED0 only -> down link / (38,31) counter; nothing -> prescaler hop (37,32) I29.
- 2026-12-04 board: pnr_gp4_open.rbf (fixed GPIO bundle, 5e) pin 40 (B12) PASS: low every 1.17-1.63 s (mean 1.40 s, expected 1.342 s).
- 2026-12-04 board: pnr_gp4_open.rbf pin 36 (B11) PASS: low every 0.369 s mean (expected 0.336 s).
- 2026-12-04 board: pnr_gp4_open.rbf pin 35 (C11) PASS: low every 0.185 s mean (expected 0.168 s).
- 2026-12-04 board: pnr_gp4_open.rbf pin 37 (A12) PASS: low every 0.731 s mean (expected 0.671 s). gp4 ALL FOUR GPIO pins PASS (35/36/37/40 = C11/B11/A12/B12); fixed bundle (5e) board-proven. All periods read ~9-10 % long; the 50 MHz clock is right (the 115200/9600 UART decodes cleanly, which a 9 % clock error would not), so the offset is on the host side (a constant ratio, not a fixed latency: probably WSL timekeeping), not the board.

## Item 6 (2026-12-04): GPIO input pin D11 (JP1 pin 38), UART receive attempt — tools/pnr/gpioin_probe.py, uart_sim.py, bundle "gpioin"
- Pin choice: D11 (GPIO_031, JP1 pin 38, I/O cell X51 Y34, next to the proven outputs 35/36/37/40). From Quartus routes of one joint specimen (gpioin_probe.py PIN): D11 / D12 go
  IO_DATAIN -> C16 (X51Y29 / X50Y33) -> R24 (X28Y31 / X27Y33) -> C4 (X38Y32 / X37Y29) -> LAB (38,32) line 5 / 23; E10 / E11 (pins 34 / 33, X45) use C4 + two R4 -> line 26. D11 was taken (the choice);
  E10 (pin 34) is the fallback with a shorter route (fuzz/gpioin_E10.json exists, not used by any build).
- Bundle: slot LE (38,32) N10 (pin -> LUT -> FF N11), route = line 5, LUT port datab. Specimen = ring-free GPIO specimen (C11/B11/A12/B12 self-toggling, LED1..7 used) + input slot, in ONE Quartus run;
  the slot FF feeds a pass LE at (38,32) N30 which feeds LED0 over the known I30 down link, so nothing hides (a first specimen where LED0 was reached over a C4 X38Y28 route put LED0-path bits into the bundle: dropped).
  Residual against the pin-blind model as gpio_probe._resid. fuzz/gpioin.json = 279 bits (151 CRAM + 128 periphery); the four output routes of the specimen are identical to the board-proven gpio32 ones
  (rs_C11 I2 -> C4 X38Y33; B11 I4 -> R4 X39Y32 I4 -> C4 X41Y33; A12, B12 as 5e). D11-specific bits = difference to a control specimen with a self-toggling input slot (no pin): 21 bits (10 CRAM + 11 periphery),
  fuzz/gpioin_D11_pinbits.json. pnr.py/emit.py: BUNDLES "gpioin" added (nothing else changed).
- Step 1 (input proven by Quartus compare + simulation): work/pnr/inp1.v: rx (D11) -> pin register (38,32) N10 -> feed-through N14 (down link I14 -> C4 X38Y28 -> (38,31) line 10) -> LED0 register; C11 = the LED0 register through the
  (38,31) I2 up link (yosys merges the two identical registers). inp1b.v: C11 = pin register directly in LAB (38,32) (no hop), LED0 = NOT pin. Both: LABs 37,33:37,32:38,32:38,31 (tree clock_tree_inp1_gap.json = rom8b tree + gap bits; the shared tree file restored).
  * work/pnr_inp1_open.rbf  sha256 b8f4443ff122dfd55e10bbdb919c589d811cb518fbb54bbc7998cbc8ba7b4ba8
  * work/pnr_inp1b_open.rbf sha256 6f1f66f55b186a36cdf81f0fb4807b665b1ac432c91074f215c1bc537f8381c4
  Checks: simcheck2 4000-6000 cycles + 1500 random states 0, spine diffs 0, rbf.py OK, regression 22 files byte-identical (work/logs/regress_inp1b.log).
  qcheck2 (Quartus build of the same netlist + pins D11/C11/A15): Quartus uses exactly the bundle route for D11 (IO_DATAIN X51Y34 S2I0, C16 X51Y29, R24 X28Y31, C4 X38Y32 I11, line 5) and for C11
  (LE_BUFFER I2, C4 X38Y33 I1). Of the 21 D11-specific bundle bits 19 equal Quartus's; 2 differ, (1848,183,0) and (1856,183,0): Quartus feeds the register's ASDATA directly (route_port = ASDATA, no pass LUT in its netlist),
  our slot keeps the LUT (as the six DE0 input pins did on the board). The remaining qcheck2 diffs are the known classes (unused pins B11/A12/B12/LED1..7 at Quartus defaults, own hop routes, tree gap bits).
  uart_sim.py (stimulus simulation of the placed netlist + Yosys reference, real 8N1 frames on D11, ideal receiver on C11): inp1 and inp1b decode 0x55 A3 00 FF at 115200 and 0x55 at 9600, 0 reference mismatches.
  Expected on the board: LED0 lit while pin 38 is high (inp1b: lit while low); pin 35 follows pin 38 (2 clocks later, 4 for inp1). With the FT232: TX -> pin 38, RX <- pin 35, GND pin 30: every byte sent comes back unchanged at ANY baud (level mirror).
  Unused pins B11/A12/B12/LED1..7 are driven low. Not board-tested.
- Step 2 (UART echo with byte decode): NOT built. RTL work/pnr/echo.v (15x tick from a 14-bit accumulator, LFSR phase/bit counters, 9-bit shift register on LED0..7, echo = rotate-out; K = 47 for 9600, 566 for 115200)
  is verified behaviourally with iverilog (tb in the session scratchpad, 9600 and 115200: 0x55 A3 00 FF 31 echoed, LEDs restored) and costs ~55 LEs (37 FF + 18 LUT-only, 15 of them the tick chain);
  rxled.v (receiver only, no echo) ~40 LEs. pnr.py does not find a routable placement in any proven LAB set (5-LAB kauto set, 6-LAB lfsr32dft6 set, 4-LAB ring; PNR_ITERS 60000, 8-10 seeds, feed-through 8, with/without LEDs):
  echo 7-10 unresolved crossings, rxled 1-2. Cause = reach, as in 5c: pairs of LABs have 1-3 source slots per direction ((38,32)->(38,31) only I14, (38,31)->(38,32) only I2 = the LED0 LE, (38,31)->(38,30) I14/I17 = the LED6/LED7
  LEs, (37,3x)<->(38,3x) 1-2), the pin slots pin the RX FF and the TX FF into (38,32) while the shift register (LED slots) sits in (38,31), and the control (tick gate tk, enables, phase/bit counters, ~20 LEs) does not fit one LAB.
  What would unblock it: more proven hops into/out of (38,31)/(38,32) (a measured second up/down link, or the input slot at (38,31)), or a smaller controller (<= 16 LEs).
- 2026-12-04 board: GPIO INPUT D11 (JP1 pin 38) PASS. FT232 TX -> pin 38, RX <- pin 35 (C11), GND pin 30; host sends bytes 0x00..0xFF + a text line (280 bytes): pnr_inp1_open.rbf and pnr_inp1b_open.rbf return all 280 bytes unchanged at 9600 and 115200. Reference: a plain Quartus D11->C11 build also loops back (2 extra bytes at 9600 from the configuration edge). (Earlier "0 bytes" runs were a loose adapter RX wire: the proven pnr_uart9600 also read 0 until it was reseated.)

## Item 6b (2026-12-07): UART echo placement study, row-32 strip, NOT routed yet (work/pnr/echo2.v, echo3.v, echo3.place)
- Result: no routable placement of the byte-decoding echo found; no new rbf built, no Quartus specimen run (nothing board-tested). Board-proven level mirror (pnr_inp1_open.rbf / pnr_inp1b_open.rbf, D11 -> C11) still echoes every byte at any baud.
- Mistake to avoid: PNR_NO_IO_RESERVE=1 together with --pins/--bundle lets the placer use the bundle's own slots ((38,32) N2..N10); do not set it with a bundle (auto.py sets it only without --pins).
- Hop-table facts (validated tables, PNR_HORIZ=1 PNR_VALIDATED_ONLY=1, row 32; the proven-only table has 1-2 hops per pair): 37<->38 11/13 sources, 38<->39 14/8 (38->39 = even buffers 2..31, 39->38 = 3,7,16,18,22,24,26,28), 37->36 7, 36->37 only [0,17], 36->38 [21] only, 40->39 [5,16,24,28], 39->40 8, 40->38 [31] only, 38->40 none, 37<->39 none (only [1,13,20] 37->39), 39->37 none. So row 32 is usable as 37-38-39-40 with 38 in the middle; all reach [] pairs are 39->37, 40->37, 37->40, 38->40, 36->39. Direct-link source parity: left-going links use odd buffers, right-going even.
- Capacity is the real limit: echo_nl = 56 LEs (15-bit acc chain fills one whole LAB; a carry chain cannot cross LABs horizontally), the gpioin bundle reserves (38,32) N2..N10, leaving 11 free slots there, so row 32 offers 11 + 3x16 = 59 slots for acc-LAB + ~42 LEs of control; 3 LABs (45 slots) do not fit at all. The tick tk (end of the acc chain, always N28/N30) fans out to ~20 LEs, which needs one copy per consuming LAB (buffer-slot specific), and abc merges identical copies and mixes LUT cones across any RTL partition.
- RTL work kept: echo2.v (shift enable/data registered: sh LAB sees only shen/din; iverilog tb 115200 and 9600: 0x55 A3 00 FF 31 0D echoed, 0 errors), echo3.v (13-bit acc, K=24 at 9600 = +1.7 %, 14-LE chain at N0..N26 in (40,32), tk copies tkb/tkc, registered boundary p6/p8/idq/nrst/ninc between the rc/n block and the FSM; tb at 9600 K=24 and 115200 K=283: 0 errors; 59 LEs). Floorplan pins in echo3.place. Best pnr outcome: placement cost 380 (3 crossings), then the in-LAB router fails in (38,32): a LUT (shen) with 3-4 inputs from other LABs finds no port/line assignment.
- What would unblock it (ordered by effort): (1) a pin bundle with only C11 + D11 (re-measured specimen, +3 slots in (38,32)) or moving the RX/TX slots; (2) a second row: needs measured vertical C4 hops into/out of (37,31)/(39,31) (specimens: col_vert.py natiso 37/39 at rows 31/32 exist partially, no board proof); (3) R4 hops 38->40 / 37->39 (row_horiz.py PAIRS=38:40,37:39 DROWS=24,28,32 SNS all, J=1, nice 19; ~64 Quartus fits per pair, then row_horiz_accept.py 40/39 after backing up fuzz/row_horiz_*.json); (4) a smaller controller (drop the LFSR counters: marker-bit receive register, <=30 LEs total).

## Item 6c (2026-12-07): UART echo ROUTED with the open flow — echo4 (37 DFF / 39 LEs), bundle "gpioin2", labs (38,32) (38,31) (37,32)
- Option 1 done: tools/pnr/gpioin2_probe.py = the ring-free gpioin specimen with ONLY C11 as output pin (one local Quartus run, LED1..7 used, input slot D11 at (38,32) N10 as before)
  -> fuzz/gpioin2.json (122 CRAM + 100 periphery bits vs 151 + 128; D11 route unchanged: line 5, port datab). pnr.py/emit.py BUNDLES "gpioin2" (--bundle gpioin2): (38,32) N4/N6/N8 are free again
  (reserved now only N2 = C11 and N10 = D11). Backups tools/pnr/*.bak_pre6c.
- Option 2 done: work/pnr/echo4.v (iverilog tb 9600 baud, bytes 55 A3 00 FF 31 0D 80 01: 0 errors, LEDs show the byte afterwards; tolerates host baud -2 %..+1 %). Design: free-running 14-bit accumulator K = 13
  (1260 clocks = one 4x tick, bit = 5040 clocks = 3.2 % fast, sample points stay inside the bit for the whole frame; the fast TX frame is still read correctly by a host at nominal baud),
  2-bit phase counter held at 0 while idle (3rd tick after the start edge = first event, then every 4th tick), 5-bit JOHNSON event counter (state 0 = start check, 1..8 = d0..d7, 9 = stop centre; "mid" =
  c3|c0 = states 1..8, "end" = c4&~c3, no extra decode LEs), ONE 8-bit register = LED0..7 = receive shifter AND transmit rotator, act/txm flags. The stop-bit centre (state 9) starts the echo on the same grid:
  start, d0..d7 (rotation, the LEDs show the byte again), stop, idle. Half duplex (send bytes >= 2 byte times apart). The flow's pin register of D11 is the synchroniser (no own rs register).
  Lessons: (a) `ph + 1` makes yosys build a 2-LE carry chain (ALUKEEP) with its own placement constraints: write the counter bits explicitly; (b) `reg t = 1` makes pnr use the power-up-high output
  inversion table, which only exists for the LED pins (emit KeyError 'C11'): the TX register powers up 0 and is 1 one clock later; (c) the pin register of D11 powers up 0, so `act` also requires t = 1
  (otherwise a spurious start at configuration makes one junk echo 2 ms after power-up); (d) with a carry chain the last LE (tk) lands on N28/N30 and only some buffers reach the next LAB:
  acc in (37,32) (tk FF = buffer 29, in the 37->38 table [..,25,29,31]) works, the same chain in (39,32) does not (39->38 has 28 but not 30/31).
- Hand placement (the annealer never found it: 3 LABs with 1-4 buffers per LAB pair; every net crossing a LAB pair needs its source on a table buffer): work/pnr/echo4.place:
  acc[0] 37,32,0 (chain N0..N28), sh (38,32) N14, txm (38,32) N24, din (38,31) N0, ph/ev/act/m/c0..c4 in (38,32); the 8 LED registers on their pin slots (38,31) N2..N16.
  Crossings: tk 37->38 (I29, board-proven 37->38 I29 entry), LED0 (38,31) I2 -> C4 X38Y32 -> (38,32) (board-proven up link), and three downs (38,32) I10 / I14 / I24 -> C4 X38Y28 I15 / I16 / X37Y28 I20 ->
  (38,31) lines 11 / 10 / 30 (I14 is the board-proven down link; I10 and I24 are validated col_vert_38 entries WITHOUT board proof). PNR_PROVEN_ONLY finds no routing, so the echo uses --validated.
  Command: python3 tools/pnr/auto.py work/pnr/echo4.v echo4 --labs 38,32:38,31:37,32 --pins work/pnr/echo.pins --bundle gpioin2 --place work/pnr/echo4.place --validated
  (auto.py -> tree fuzz/clock_tree_L38x32_38x31_37x32.json + tree_gap; the shared tree file was restored from work/bak6c/ and the gapped copy kept as fuzz/clock_tree_echo4_gap.json;
  re-emit: PNR_HORIZ=1 PNR_VALIDATED_ONLY=1 PNR_CLKLINE="37,32:3;38,32:3" TREE=clock_tree_echo4_gap.json python3 tools/pnr/emit.py echo4).
- Result: work/pnr_echo4_open.rbf (= work/echo4_open.rbf) sha256 a36f70c9b952bf7b1ec22520f2183f1e0ca59cf2afaeffc5100a72b0292306aa. Checks: simcheck2 6000 cycles + 1500 random states 0 mismatches;
  spine frames = tree build (0 diffs); no datac on arithmetic LEs; rbf.py OK; regression 22 files byte-identical (work/logs/regress_echo4.log); uart_sim.py on the placed netlist (9600 baud, real 8N1 frames
  55 A3 00 FF, gap 14 bits): echoed bytes == sent, LEDs show each byte, 0 mismatches vs the Yosys reference (work/logs/echo4_uartsim.log). qcheck2 (Quartus build of the same netlist/placement/pins):
  accepted, 38 differing CRAM bits only in clock frames 1836/1837 and pin/route frames (1839..1879), 0 periphery, none in LE frames; the "LUT functions equal 24/38" count is the 14 carry-chain LEs
  whose adder LUT Quartus encodes with other ports (QC_VERBOSE=1 lists them; same on earlier chain designs). Not board-tested.
- Load (JTAG SRAM only, never flash/EPCS): openFPGALoader -c usb-blaster work/pnr_echo4_open.rbf
  Wiring: FT232 /dev/ttyUSB0 TX -> JP1 pin 38 (D11), RX <- JP1 pin 35 (C11), GND pin 30, 9600 8N1. Expected: send a byte (>= 3 ms after configuration, >= 2 byte times after the last one): the same byte comes
  back, LED0..7 show it (LED0 = bit 0; LEDs flicker while a byte is received, steady afterwards). TX idles high. Typing text echoes it character by character as long as the characters are >= 2 byte times apart
  (a paste of a block drops characters). If a hop that is not board-proven (I10 / I24 down links) is wrong, expect partial LEDs / wrong bytes while the TX/RX timing still works: compare LED patterns with the echo.
- Option 3 (row_horiz.py PAIRS=38:40,37:39 DROWS=24,28,32, J=1, nice 19, one Quartus at a time) was started 2026-12-07 16:30 (96 designs, ~2.5 min each, log work/logs/rh6c.log; fuzz/row_horiz_*.json
  and col_vert_*.json backed up in work/bak6c/ BEFORE any accept). Then work/aux/chain6c.sh runs option 4 automatically: col_vert.py natiso 37 and 39, DROWS=31,32, NDY=-1,1 (new env in col_vert.py, backup
  col_vert.py.bak_pre6c) = vertical hops 32<->31 in columns 37/39 (work/logs/cv6c_37.log, cv6c_39.log; marker work/logs/cv6c_done.log). Accept steps are NOT automatic (the tables carry board notes):
  after the runs finish, back up fuzz again, then python3 tools/row_horiz_accept.py 40 / 39 and tools/natiso_accept.py 37 / 39 and MERGE (do not blindly overwrite row_horiz_39 / col_vert_37, see items 3-4 of 2026-12-03).
  Option 3 is not blocking the echo any more (the echo needs no 38->40 / 37->39 hop).
- Board test 2026-12-07: work/pnr_echo4_open.rbf (sha256 a36f70c9...) loaded by JTAG SRAM; FT232 TX->pin 38 (D11), RX<-pin 35 (C11), 9600 8N1.
  10 fixed bytes echoed exactly; 512 bytes (0..255 + 256 random) at 4 ms spacing: 0 errors. At 2.5 ms spacing 1 of 512 lost (half duplex,
  the next start bit arrives while the echo is still being sent). Validated-only down links I10/I24 (38,32)->(38,31) therefore board-proven.
  LEDs after sending 0xA5 show 10100101 (LED0,2,5,7 on): LED path confirmed by hand.

6d. Accept of the 6c campaigns (2026-12-07; backups work/bak6c_acc, work/bak6d, work/bak6d2; no script changes)
- row_horiz_accept 40: unchanged (15 validated). row_horiz_accept 39 on the 6c data would drop 6 direct chains (38->39 buffers 4/17/27, 40->39 buffers 5/16/28; the "7" = 6 chains + changed phase-0 rows). Cause is NOT the new 37->39 data: the same 6 are rejected by the current script on the pre-6c results too (the old table came from earlier merges, see 2026-12-03 "merge, do not rerun blindly"). Rule: "unexplained local residue": single-row bits shared by many chains, (-3,-2)/(-12,-2) row 31 10/48 = 21 %, (-9,-2) row 28 4/48, (-16,60)/(-13,60) row 29 9/48 (< 25 %). LOO and artefact guard pass. Script handles source columns correctly (absolute xs/xd, CB[xs]-CB[xd] offset).
- Re-measure: row_horiz.py PAIRS=38:39,40:39 DROWS=24..27 SNS=4,16,26,28 (log rh6d.log): the 6 are still rejected by the 25 % residue rule (same shared bits). Judged row-common design artefacts, not chain bits (core identical over all 8-9 rows incl. LOO/guard) -> kept validated in fuzz/row_horiz_39.json with a "note6d" field (suspect-by-script, no board proof; board PASS entries unaffected). Merged file: 27 entries / 27 validated (was 27/27); R4 37->39 phase-0 rows extended to [24,28,32]; the recompute would have set board-PASS 37 I13->R4 I5->line 19 unvalidated (one line-select bit) -> old validated entries kept.
- col_vert: the cv6c run was fully cached (dest rows 25-33 already existed since 2026-11-30); C4 chains repeat every 4 rows, so 31/32 hops need rows 23/24. Measured col_vert.py natiso 37 and 39 DROWS=23,24 NDY=-1,1 (work/aux/chain6d.sh, cv6d_*.log). natiso_accept 37: 46/26 -> 69/41 validated (+15 phase 0/3 C4 hops, 0 lost). natiso_accept 39: 26/11 -> 39/11 (13 new unvalidated, leave-one-out 56 rejects).
- Regression: regress_ft.sh 22/22 byte-identical (work/logs/regress_6d2.log); echo4 re-emit sha256 a36f70c9... unchanged.

6e. Board test of the column-39 direct hops + col_vert 39 row 19 (2026-12-08; backups work/bak6e; no script changes; work/aux/uart_test.py = board test)
- Setup: WSL had no USB devices: usbipd attach --wsl --busid 4-2 (USB-Blaster) and 4-4 (FT232) -> adapter showed up as /dev/ttyUSB0 (only one ttyUSB). Baseline echo4 PASS first; negative control (cnt24 loaded) = 16/16 bytes lost, so the test can fail.
- Test design = UART level mirror through the hop: D11 pin reg (38,32) N10 -> a (38,32) -> hop(s) -> tx pin reg C11 (38,32) N2; 9600 baud, 134 bytes (55 A3 00 FF 31 0D + 128 random) at >= 4 ms spacing, 0 lost / 0 wrong = PASS. bundle gpioin2, pins work/pnr/hop.pins, auto.py --validated --place, tree L38x32_39x32 / L38x32_39x32_40x32 (new, added to proven_trees.json).
  Note: LE slot for a buffer I(2k+1) is the REG of LE 2k (b in (m,m+1) in options()): a at N16 gives I17, at N26 gives I27; N17/N27 are not LE slots (my first attempt "unroutable even alone").
  * hopA (work/pnr/hopA.v, .place per hop; a -> 38->39 hop -> b (39,32) N24 -> board-proven 39->38 I24 -> tx): 38->39 I4 -> line 17 PASS (hopA4 b7588191), I17 -> line 34 PASS (hopA17), I27 -> line 27 PASS (hopA27).
  * hopB (work/pnr/hopB.v; a (38,32) N4 -> 38->39 I4 -> b (39,32) N0 -> 39->40 I0 -> line 15 -> c (40,32) slot K -> 40->39 hop K -> d (39,32) N24 -> 39->38 I24 -> tx): 40->39 I5 (c at N4) -> line 2 PASS, I16 -> line 8 PASS, I28 -> line 13 PASS. Side result: 39->40 I0 -> line 15 board PASS (row_horiz_40.json).
  All 6 hops: validated True, "board": PASS 2026-12-08 in fuzz/row_horiz_39.json (note6d kept). Rbf copies examples/de0nano_hop{A4,A17,A27,B4,B16,B28}_openflow.rbf (+ hopA/hopB .v).
- col_vert 39, row 19 (DROWS=19 NDY=1, 16 designs, cv6e_39.log): does NOT help. With row 19 the 13 phase-3 chains (rows 19,23,27,31) still fail leave-one-out; now row 19 itself is the outlier: the line-select bits (-16,10)/(-15,10) present at 23/27/31 are absent at 19 (so they are probably real chain bits whose position/encoding differs at row 19, not artefacts of 23-31), the core shrinks. natiso_accept 39 gave 26 entries / 11 validated (same as before; the 13 old unvalidated records would be dropped by the recompute) -> file restored from backup, nothing merged. col_vert_39.json stays 39 entries / 11 validated (13 phase-3 unvalidated).
- Regression: regress_ft.sh 22/22 SAME (work/logs/regress_6e.log); echo4 re-emit sha256 a36f70c9... unchanged.
- 6e retest (2026-12-08): work/aux/uart_test.py (per-byte read, 50 ms timeout) gives sporadic FAILs on every design incl. echo4 (e.g. "lost 1 wrong 252"): one echo arrives late over the WSL usbip link, then every later byte is compared one position off. Not a hop fault. New tools/uart_test2.py (copy of work/aux/uart_test2.py) compares the whole received stream (exit code 1 on FAIL): echo4 5x518 PASS; hopA4/A17/A27/B4/B16/B28 each 3x518 bytes PASS, 0 mismatched blocks (work/logs/hop_retest_6e.log). Use tools/uart_test2.py from now on.

6f. Board test of the 13 unvalidated column-39 phase-3 C4 chains (2026-12-08; backups work/bak6f (fuzz + col_vert_39.json); no tool changes; tools/uart_test2.py)
- The 13 entries (col_vert_39.json idx 6,7,12,13,22,23,24,25,31,32,35,36,37) are the 6d additions: all LE(0,+1,I) -> C4 -> line, rows 23/27/31 (phase 3); their bit sets carry (-16,10)(-15,10) that the row-19 run (6e) did not show. Distinct source buffers 20,2,22,27,0,25,18,8,4,6,17,29,14 -> one chain per source slot, so one design per entry.
- Design (work/aux/cv39_build.py IDX R|N|Z, work/aux/cv39_all.sh, board loop work/aux/cv39_board.sh; examples/de0nano_cv39_openflow.v + _<idx>_openflow.place): D11 pin reg -> a (38,32) N4 -> [38->39 I4 -> line 17, proven] b (39,32) slot N(buf, odd -> buf-1) -> [chain under test, dest (39,31)] c (39,31) N24 -> [39->38 I24 -> line 12, proven] d (38,31) N0 -> [38 up link I1] -> t C11 pin reg (38,32) N2. LAB set 38x32,39x32,39x31,38x31, new tree fuzz/clock_tree_L38x32_39x32_39x31_38x31.json (spine diffs 0). auto.py --validated with the one entry temporarily validated and PNR_COLV_ONLY=<its 3 indices> (fuzz file restored byte-identical after each build); simcheck2 20000 cycles 0 mismatches, rbf OK, datac-on-arith 0, the chosen C4/line = the entry's.
- Variants per entry: R = recorded bits (with (-16,10)(-15,10), the rows-23/27/31 encoding), N = same without those two (the row-19-style encoding; R/N rbf differ by 2 cram bits + CRC). Negative control cv39_32Z (chain bits omitted): 3x FAIL (0 of 518 received); echo4 baseline 3x PASS; cnt24 control FAIL.
- Result: all 26 designs (13 entries x R,N) PASS 3x518 bytes, 0 mismatched blocks (work/logs/cv39_board1.log). So at dest row 31 the select bits (-16,10)/(-15,10) are neither needed nor harmful; the chain code is the core bits. Rows 23/27 of these entries were not board-tested (dest row 31 only).
- col_vert_39.json: 39 entries, 11 -> 24 validated, all 13 with "board": PASS 2026-12-08 + note6f (recorded bits kept). Remaining 15 unvalidated entries untouched. rbfs: examples/de0nano_cv39_<idx>{R,N}_openflow.rbf and de0nano_cv39_negctl_openflow.rbf.
- Regression: regress_ft.sh 22/22 SAME (work/logs/regress_6f.log); echo4 re-emit sha256 a36f70c9... unchanged.

6g. Board test of the column-39 phase-3 chains at dest rows 23 and 27, and of the other 15 unvalidated entries (2026-12-08; backups work/bak6g (fuzz, col_vert_38/37.json); no tool changes; tools/uart_test2.py)
- Builder work/aux/cv39g_build.py NAME IDX R|N|Z ROW (generalised 6f design; env CFREE/ASLOT unused in the end), driver work/aux/cv39g_all.sh / cv39g_all2.sh (waits for the Quartus gate only when the LAB set has no tree), board loop work/aux/cv39g_board.sh. Dest row ROW, source row S = ROW + dy (dy = the entry's LE_BUFFER hop). Pin reg (38,32) N30 -> proven I30 down links (regs at N30, rows 31..S+1) -> a (38,S) N4 -> 38->39 I4 -> b (39,S) slot of the entry's source buffer -> chain under test -> c (39,ROW) N24 -> 39->38 I24 -> d (38,ROW) N0 -> proven I1 up links (regs N0, rows ROW+1..31) -> t = C11 pin reg (38,32). (S = 32: a is the pin reg; S = 33: pin reg N0 -> up link -> a (38,33).) New LAB sets with new Quartus trees (spine diffs 0, datac on arith 0, simcheck2 20000 cycles 0 mismatches for all 67 builds); the entry under test temporarily validated, PNR_COLV_ONLY = its 3 indices, fuzz restored byte-identical after each build (cmp vs work/bak6g).
- Part A (13 entries x R,N x rows 27 and 23 = 52 designs, examples/de0nano_cv39r27_<idx><R|N>_openflow.*, de0nano_cv39r23_...): all 52 PASS 3x518 bytes, 0 mismatched blocks (work/logs/cv39g_board_r27.log, cv39g_board_r23.log). Negative controls (entry 32, chain bits omitted) FAIL 3x (0 of 518) at rows 23, 27 (and 31); echo4 baseline 3x PASS before each batch. So the 13 chains hold at rows 23, 27, 31, and the select bits (-16,10)/(-15,10) are neither needed nor harmful at any of those rows (R and N pass everywhere). Side result: the column-38 I30/I1 links down to rows 24/23 and the 38->39 I4 / 39->38 I24 hops at rows 23..27 (below the measured 28..32 table range) also carry data on the board.
- Part B (the 15 other entries 10,11,14,15,16,19,20,21,26,27,28,29,30,33,34), R only (none carries the (-16,10)/(-15,10) pair so no N variant), rows by phase: ph0 dest 32 (10,26), ph1 dest 29 (11,14,19,27,33), ph2 dest 30 (15,20,28,29(dy -2),34), ph3 dest 31 (16,21,30(dy -2)). All 15 PASS 3x518 bytes, 0 mismatched blocks (cv39g_board_B1.log, cv39g_board_B2.log; examples/de0nano_cv39_<idx>R_openflow.*). Negative controls cv39_10Z (row 32), cv39_11Z (row 29), cv39_15Z (row 30), earlier cv39_32Z (row 31): FAIL 3x each. The old "dest 31 FAIL 2026-12-01" notes of 10/11/33/34 were at a phase never measured for them.
- Pitfall (entries 19, 20, 27): PNR_COLV_ONLY filters every col_vert_*.json, so a col_vert_38/37 entry with the same buffer/C4/line triple stays active and adds a column-38 hop that made the placement cost 690 (no routable placement). Fixed in the builder by temporarily masking same-triple entries of the other columns (restored, cmp ok). Same effect could in principle have touched other builds; every log was checked: source buffer (39,S) I<buf>, C4 and the entry's dest line at (39,ROW) are in the hop list.
- Board/adapter: ttyUSB0 vanished once mid-run (all 10 designs then read 0 bytes, no design fault); usbipd attach --busid 4-4 (3 tries) restored it, batch rerun with echo4 baseline.
- col_vert_39.json: 39 entries, 24 -> 39 validated (all); 13 old board PASS entries got note6g (rows 27/23), 15 new entries "board": PASS 2026-12-08 + note6g. Regression: regress_ft.sh 22/22 SAME (work/logs/regress_6g.log); echo4 re-emit sha256 a36f70c9... unchanged.
- 6g rebuild (2026-12-08): tools/cv39/ (build.py, all.sh, board.sh, jobs.txt = all 99 column-39 test designs of 6f/6g incl. Z controls, hop.pins). `tools/cv39/all.sh` rebuilds into work/NAME_open.rbf (pristine fuzz copies in work/cv39_bak, restored after each build); `tools/cv39/board.sh NAME...` loads and runs tools/uart_test2.py 3x. Checked: cv39r27_12R and cv39_6R rebuild byte-identical to the board-tested rbfs. The passing test rbfs are not kept (rebuild them); only the negative-control rbfs are in examples/.

6h. Board test of the 28 unvalidated column-37 vertical chains (2026-12-08; backups work/bak6h/fuzz; tools/cv37/ = build.py, all.sh, board.sh, jobs.txt, hop.pins; tools/uart_test2.py)
- Design: D11 pin reg (38,32) -> proven I30 down links (38,32..S+1) -> a (38,S) N14 -> 38->37 I15 (row_horiz_37 entry 10) -> b (37,S) -> chain under test -> c (37,ROW) N12 -> 37->38 I12 (entry 45) -> d (38,ROW) N0 -> proven I1 up links -> C11 pin reg (38,32) N2. build.py masks same-triple entries of other columns/entries (pitfall of 6g) and restores pristine fuzz copies from work/cv37_bak after each build. Entries 4, 25, 26, 1 use source rows below the measured hop range (extrapolated) and still PASS.
- Result: all 28 R designs (entries 0,1,4,5,6,11,12,13,14,17,18,19,22,25,26,27,37,38,39,40,41,42,43,45,46,50,58,61) PASS 3x518 bytes, 0 mismatched blocks, echo4 baseline PASS before and after (work/logs/cv37_board6h.log). Negative controls (chain bits omitted) for entries 38, 0, 6, 45 FAIL 3x (0 bytes received).
- col_vert_37.json: 69 entries, 41 -> 69 validated; "board" PASS entries 3 -> 31 (28 new with note6h). col_vert_38/39.json unchanged.
- Files: examples/de0nano_cv37_<idx>R_openflow.v/.place (28), de0nano_cv37_{0,6,38,45}Z_openflow.v/.place/.rbf. Passing rbfs not kept; tools/cv37/all.sh rebuilds. cv37_13R and cv37_45R rebuilt byte-identical (sha e7d398dd, 35d492bd).
- Regression: regress_ft.sh 22/22 SAME (work/logs/regress_6h.log); echo4 sha256 a36f70c9... unchanged.

6i. Board test of the 17 unvalidated row_horiz entries (row_horiz_37 idx 17-20, row_horiz_38 idx 12,13,37,38,39,52,53,54,55,58,59,78,79) (2026-12-08; backups work/bak6i/fuzz, work/rh_bak = pristine row_horiz/col_vert copies used by the builder; tools/rh/ = build.py, all.sh, board.sh, jobs.txt, hop.pins; tools/uart_test2.py)
- Problem: the sources of these hops (columns 34, 36, 41) have no board-proven path from D11 (proven hops: 38<->37, 38<->39, 39<->40, 41->40, 35->36 as drivers only; none INTO 34/36/41), so a D11 -> hop -> C11 data path is impossible. The old R4 tests (r4a/b/c) used a local counter in the source LAB; same idea here with a UART-compatible readout:
  s (xs,ROW) at the entry's buffer slot, s <= ~s (toggles every clock) -> hop under test -> c, rp <= c, xr <= c ^ rp in the dest LAB (= 1 only while the hop carries the toggle) -> (x = 37: xr at N12 -> proven 37->38 I12 -> d (38,ROW) N0) -> proven I1 up links (regs N0) -> t = C11 pin reg (38,32) N2, t <= p | ~xr (p = D11 pin reg). Hop works: t mirrors D11 (the host test sees the echo); hop broken: t stays 1, 0 bytes. Hence the verified property is "this chain carries a 25 MHz toggling signal into the dest LAB", not a data byte stream through the hop.
- build.py: the entry under test is temporarily validated (its "suspect" flag ignored), every other entry with the same buffer/R4/line triple in all row_horiz/col_vert files is masked (pitfall 6g), PNR_COLV_ONLY=-1, PNR_HORIZ_ONLY = this hop + 37->38 I12; fuzz restored from work/rh_bak after each build (cmp: fuzz == bak6i apart from the new clock-tree files). Dest rows by phase: ph0 row 32, ph1 29, ph2 30, ph3 31; all inside the entries' measured rows. 11 new LAB sets -> 11 new Quartus clock trees (fuzz/clock_tree_L38x32_*.json; spine diffs 0). Every build: simcheck2 20000 cycles 0 mismatches, rbf OK, datac-on-arith 0, source buffer / R4 / dest line = the entry's (checked in the hop list).
- Result: all 17 R designs PASS 3x518 bytes, 0 mismatched blocks (work/logs/rh6i_board1.log); echo4 baseline PASS before and after; Z controls (hop bits omitted) rh37_17Z, rh37_20Z, rh38_37Z, rh38_58Z FAIL 3x (0 bytes received). Per entry (design, row): 37:17 rh37_17R 29, 37:18 30, 37:19 29, 37:20 31, 38:12 32, 38:13 30, 38:37 32, 38:38 30, 38:39 31, 38:52 32, 38:53 30, 38:54 32, 38:55 30, 38:58 29, 38:59 31, 38:78 30, 38:79 29: all PASS. The unvalidated "one line-select bit" flag therefore did not matter at these rows.
- JSON: row_horiz_37.json 23 entries, 19 -> 23 validated, board PASS 3 -> 7; row_horiz_38.json 83 entries, 70 -> 83 validated, board PASS 6 -> 19 (new entries: "board": PASS 2026-12-08 <design> (<sha8>), "note6i", "suspect" removed and quoted in note6i). Final JSON written after the last rebuild check; work/rh_bak copies updated too (cmp same); indent=0 format kept.
- Files: examples/de0nano_rh<37|38>_<idx>{R,Z}_openflow.v/.place (21), .rbf only for the 4 Z controls. Passing rbfs not kept; tools/rh/all.sh rebuilds (work/NAME_open.rbf). rh37_20R and rh38_58R rebuilt byte-identical (sha 6d688f9b, 7edf5e25).
- Regression: regress_ft.sh 22/22 SAME (work/logs/regress_6i.log); echo4 re-emit sha256 a36f70c9... unchanged.

6j. Board test of the unvalidated col_vert_38 entries (2026-12-08; backups work/bak6j/fuzz (original fuzz, then also the final col_vert_38.json by request), work/cv38_bak (pristine copies used by the builder); tools/cv38/ = build.py, all.sh, board.sh, check.py, update_json.py, jobs.txt, freec.txt, hop.pins; tools/uart_test2.py; logs work/logs/cv38/)
- Triage: col_vert_38.json 250 entries, 58 validated (7 board PASS), 192 unvalidated; exact duplicates (chain+bits+phase) 0 (same triple with other phase/bits are separate tests, same-triple entries are masked in the builder). All chains are column 38 -> 38 (every hop dx = 0 for the LE_BUFFER; C4 dx -1 only passes the neighbour wire), so ONE method for all: byte-stream (D11 pin reg (38,32) -> proven I30 down links (regs N30; source row 33: N0 up link) -> b (38,S) at the entry's buffer slot -> chain under test -> c (38,ROW) -> d N0 (ROW 33: N30) -> proven I1 up links -> C11 pin reg N2), dest row ROW in the entry's measured rows (24..33, S = ROW+dy in 24..33, prefer rows near 32). tools/rh toggle method was not needed. Reachable 188 of 192; 4 have no path: 85, 204 (source slot N0 collides with the proven I1 up-link register of the return path), 202 (source slot N2/N10 in (38,32) = pin regs), 242.
- Pitfall (found in batch 3): with c unpinned the placer bypasses the chain with direct I1/I30 links when the source row is below the dest row (hop list had no chain node, board PASS would be meaningless). check.py verifies every chain node (source buffer, C4, dest line) is in the hop list of every R build; all.sh pins c (CSLOT 14, then 12 6 20 22 free nod) and rejects builds without the chain nodes. Designs built before the fix (c unpinned, chain verified present) are listed in tools/cv38/freec.txt (all.sh rebuilds those with c free; cv38_54R free-c rebuilt byte-identical fde4c17a; cv38_39R pinned f210adce identical).
- Every build: simcheck2 20000 cycles 0 mismatches, datac-on-arith 0, spine diffs 0, chain nodes in hop list. New Quartus clock trees for column-38 LAB sets 38x32..38x24 (+38x33 variants). 
- Result: 176 of the 188 reachable entries built and tested on the board (the other 12 never produced a routable build, listed below), plus 3 row-27 retry designs; 3x518 bytes via uart_test2.py, echo4 baseline PASS before/after every batch, Z controls (chain bits omitted) 20 built, all FAIL 3x (0 bytes), ~1 per 8 designs (examples/de0nano_cv38_*Z*.rbf). Per batch (PASS/FAIL): b1 19/3, b2 20/3, b3 24/0, b4 18/7, b5 22/3, b6 24/1, b7+b8 30/2; retries b9. 
- 157 entries PASS (validated True, "board": PASS 2026-12-08 <design> (<sha8>) 3x518 bytes, note6j incl. method/row; "suspect" removed and quoted in note6j). 19 FAIL (stay unvalidated, board FAIL note): 17,56p/25p (see below),80,87,91,97,111,113,181,188,198,207,211,216,228,229,234,236. Entries 25 and 56 (phase 3, rows 27/31, "row-parity bit dropped") FAIL at row 31 but PASS at row 27 (cv38_25R27, cv38_56R27): marked "PARTIAL", left unvalidated because the code is not good at both measured rows; 17 at row 27: model sim mismatch (10007), no rbf; 111 also FAIL at row 27. Pattern: most FAILs are single-row phase-3/1 entries (dest rows 29/31/32) and the dy=+2, source row 33 / dest row 31 group.
- 16 entries untested: 76, 83, 143, 187 (only row 32 + dest LI 5: no routable placement), 53, 68, 99 (dest LI 5), 84, 92, 103, 107, 108 (no routable placement with any c slot / no emit at the single measured row 25/27/28), 85, 202, 204, 242 (no path, see above).
- col_vert_38.json: 250 entries, 58 -> 215 validated; board PASS 7 -> 164 (157 new, 0 lost, chains/bits unchanged; git diff --stat fuzz/ shows only col_vert_38.json + new clock-tree files). Final JSON written after the last build to fuzz/, work/cv38_bak and work/bak6j/fuzz (cmp same).
- Files: examples/de0nano_cv38_<idx>R[row]_openflow.v/.place for every design, .rbf for the 20 Z controls only; passing rbfs not kept (tools/cv38/all.sh [jobs.txt] rebuilds into work/NAME_open.rbf, tools/cv38/board.sh NAME... loads and tests 3x). Jobs file tools/cv38/jobs.txt (rows as first chosen; retry rows in work/logs/cv38/cv38_batch9.txt).
- Regression: regress_ft.sh 22/22 SAME (work/logs/regress_6j.log); echo4 sha256 a36f70c9b952bf7b1ec22520f2183f1e0ca59cf2afaeffc5100a72b0292306aa unchanged.

6k. Retest of the 19 col_vert_38 FAILs at other rows; data-stream retest of the 17 row_horiz hops via new into-column hops (2026-12-09; backups work/bak6k/fuzz (full fuzz/ before and after; row_horiz_*/col_vert_38 final copies), pristine builder dirs work/cv38_bak (col_vert_*), work/rh_bak (row_horiz_*, col_vert_*; now also row_horiz_34/35/41); tools/rh/hops.py, hops_check.py, all6k.sh, jobs6k.txt, update6k.py, sweep6k.sh; tools/cv38/update6k.py, jobs6k.txt; logs work/logs/6k/)
- Step 1 (col_vert_38). Only 17, 25, 56, 111, 113 have more than one measured row; the other 14 FAILs (80, 87, 91, 97, 181, 188, 198, 207, 211, 216, 228, 229, 234, 236) have a single measured row, so no other row exists to retest ("status6k": FAIL: single measured row; rows_pass [], rows_fail [row]). 113 (rows 15..29, source dy +4, tested at 29): retested at rows 27 and 25 (cv38_113R27/R25): FAIL 3x each (0 bytes); entry has 0 bits ("empty core"), the Z control rbf is byte-identical to R (sha aa1e6914), i.e. nothing to test: the core bits are missing. 17 (rows 27/31): row 31 FAIL, row 27 not buildable (source slot N0 at row 29 collides with the I1 up-link register of the return path; simcheck 10007 mismatches), not tested. 111 already FAIL at 29 and 27. 25, 56: PASS at 27, FAIL at 31 (rows_pass [27], rows_fail [31], "status6k": PARTIAL; unvalidated). Fields added to the 19 entries: rows_pass, rows_fail, status6k, note6k (17, 111, 113). Bit-decode hypotheses ("hypothesis6k"): 207 vs sibling 186, 234 vs 218, 216 vs 89, 80 vs 142 (same C4/LI/phase, validated on the board): the failing entry's (19,.) bit is off by one from its sibling's ((19,-117) vs (19,-118); (19,124) vs (19,125); (19,198) vs (19,199); (19,129) vs (19,128)), probably the real bit is the sibling's pattern. Not tested. Counts unchanged: 250 entries, 215 validated, 164 board PASS, 19 FAIL/PARTIAL (all with status6k).
- Step 2a (routes into columns 34/36/41, none existed). New fuzz sweeps (row_horiz.py, default fitter, 48 builds: 40->41, 35->34, 36->35 direct, rows 29..32, source slots 0/4/8/12; logs work/logs/6k/sweep.log), tools/row_horiz_accept.py now treats (13,-3)(15,-4) as artefact for dest column 41 too (set in all 16 builds, exactly as for column 40; backup work/k/row_horiz_accept.py.bak6k): new fuzz/row_horiz_41.json (4 entries, 40->41), row_horiz_34.json (4, 35->34), row_horiz_35.json (7, 36->35); all direct links with the column-independent line-select codes. tools/rh/hops.py builds a byte-stream ladder D11 -> ... -> C11 from a list of table entries (file:idx), regs at each hop's buffer slot, same row; Z control = the into-hop's code replaced by another line's code (an empty code makes blinky_gen fall back to li_struct's code and the hop still works: first Z attempts hl41Z/36Z passed and were discarded; the Z results below are from the corrected builds, echo4 baseline PASS before/after).
  Ladders (3x518 bytes, 0 mismatched blocks, Z control FAIL 3x (0 bytes)): hl41R row 32 (38->39 I4, 39->40 I0, 40->41 I8 -> line 18 [NEW], 41->40 I20, 40->39 I5, 39->38 I24); hl36R row 31 (38->37 I15, 37->36 I20 -> line 10 [NEW board], 36->37 I17, 37->38 I12); hl35R (… 36->35 I9 -> line 4 [NEW], 35->36 I12 …); hl34R (… 35->34 I13 -> line 6 [NEW], then 34->37 R4 I20/I9/line 9, 37->38 I12). Route found in ~1.2 h (sweeps 50 min).
- Step 2b: the 17 row_horiz hops of 6i retested with a data byte stream through the hop (designs hk<file>_<idx>R, rows as in 6i; path = proven into hops (36: 38->37 I15 + 37->36 I20; 41: 38->39 I4, 39->40 I0, 40->41 I8; 34: 38->37, 37->36, 36->35 I9, 35->34 I13) -> source reg at the entry's buffer slot -> hop under test -> dest -> (37->38 I12) -> I1 up links -> C11): ALL 17 PASS 3x518, 0 mismatched blocks (work/logs/6k/board4.log). Z controls (hop bits omitted) hk37_17Z, hk37_20Z, hk38_12Z, hk38_37Z, hk38_58Z: FAIL 3x (0 bytes). Every build: simcheck2 20000 cycles 0 mismatches, spine diffs 0, datac-on-arith 0, every hop entry's chain nodes in the hop list (hops_check.py; R4 chains: from the R4 node). Entries: 37:17,18,19,20; 38:12,13,37,38,39,52,53,54,55,58,59,78,79 each got "board_data": PASS 2026-12-09 <design> (<sha8>) and note6k; the ladder entries too. Caveat: the into-hops were board-proven at rows 31/32 only; rows 29/30 reuse the column-independent direct codes (all builds passed at their rows).
- JSON counts (board PASS / board_data PASS): row_horiz_34 new 4 entries (1/1), 35 new 7 (1/1), 41 new 4 (1/1), 36: 12 entries board PASS 1 -> 2, 37: 7 / 7, 38: 19 / 15, 39: 10 board PASS (2 board_data), 40: 2/2. Same hop entries as 6i (chains/bits unchanged).
- Files: examples/de0nano_hl*/hk*/cv38_113*_openflow.v/.place (hl41/36/35/34 R,Z; hk 17 R + 5 Z; cv38_113R27, R25, Z27), .rbf for the 9 Z controls + cv38_113Z27 only. Passing rbfs not kept: tools/rh/all6k.sh [jobs] rebuilds into work/NAME_open.rbf (rebuilt hk38_52R 4a6f5ec3 and hl34R 0872c61f byte-identical to the board-tested rbfs), tools/cv38/board.sh NAME... tests (echo4: work/echo4_open.rbf = copy of examples/de0nano_echo4_handplaced.rbf).
- Pitfall: rh builders restore fuzz from work/rh_bak; a stale col_vert_38.json there overwrote the 6j/6k result in fuzz/ once (noticed in git diff --stat, restored from work/cv38_bak, rh_bak copy fixed).
- Regression: regress_ft.sh 22/22 SAME (work/logs/regress_6k.log); echo4 sha256 a36f70c9b952bf7b1ec22520f2183f1e0ca59cf2afaeffc5100a72b0292306aa unchanged.
- Cleanup: work/bak6i, work/bak6j removed (content = git HEAD / superseded by bak6k); work/rh_bak, cv37_bak, cv38_bak kept (used by builders). Quartus .rpt: removed top.map/flow/asm/eda.rpt and top.fit.rpt (except mul*/m9k* dirs, read by mul_probe/m9k_probe); kept paths.rpt (read by qcheck2/uart_qcheck/route tools).

6l. Resolving the col_vert_38 FAILs: row-specific codes (2026-12-09; backups work/bak6l/fuzz (before), work/bak6l/final (after); builder dirs work/cv38_bak, rh_bak, cv37_bak synced and cmp-identical; new tools tools/cv38/run6l.py (slot loop + chain-node check for bit variants), var6l.py (variants: swap / raw:<yd>:<sn> natiso code / cvi:<yd> forced code / json:), fz6l.py (Quartus forced_iso re-fuzz, gate), update6l.py (JSON update); build.py env CV_BITS + SIGTERM-safe restore; logs work/logs/6l_*.txt; USB dropped once at ~11:50 and came back)
- Mechanism found: the 6j FAIL entries failed because of their bits, but not the (19,.) bit. Step 1: corrected (19,.) variants 207C (19,-118), 234C (19,125), 216C (19,199) FAIL 3x; the "off by one" is the source-slot driver code (forced Quartus run of chain 80 at row 32 emits (19,129)(21,128) for slot 27 while sibling 142 slot 25 has (19,128)(21,128); natural data show (19,-117) at rows 25 and 29 for slot 14). The extra/merged bits of the 6j entries ((13,-159)(15,-160)(0,-150)(0,-360)(13,-368)(14,-367)(19,-282)(22,-282), taken from other rows/runs) were the problem: with the plain natiso code of the row (work/cvn_38_*), or for 80 its core, the same chains PASS (3x518, 0 mismatched blocks, echo4 baseline PASS before/after every batch). 25/56/17: the stored 4-bit core was the intersection of rows 27 and 31; row 31 needs its own code (adds (13,67)(15,67)(19,-63)(22,-64), as every passing dy=+2 row-31 entry).
- Therefore entries are now row-specific: optional "row" field in col_vert entries, honoured by tools/blinky_gen.py (COLV apply), tools/routing_model.py (wire_hop) and tools/pnr/pnr.py (CHAINS); entries without "row" behave as before (regress 22/22 SAME). Replaced entries keep the old bits as bits_before6l / board_6j.
- Results per entry (board PASS rows): 80: 28 (core (13,9)(14,8)(15,29)(19,129)(21,128)) + 32 (forced_iso code, design cv38_80F32); 97: 28 (97 at 24 forced code measured, build needs a 9-LAB Quartus clock tree: not built); 181, 188, 211: 31 and 27; 216: 32 and 28; 228, 234, 236: 31 (row 27: no routable build); 229: 29 and 33 (25: not built, 9-LAB tree); 25, 56: 27 and 31 (new row-31 entries, Z control cv38_25Z31 FAIL 3x); 17: 31 (row 27 not testable, row-27 entry unvalidated). Z controls (examples): cv38_80Z32, cv38_25Z31 FAIL 3x (0 bytes).
- Still FAIL: 87, 91 (LI 12), 207 (LI 8; 186 same chain slot 12 passes), all ph1 dy=+2 row 29: entry, raw code, corrected bit, c slots 14/6/20 all FAIL, 207 also at row 25; Quartus cannot force 87/91 at row 25 (route refused). 198 (C4 1 -> LI 5, dy -2): entry, raw rows 27/31, core-only (15,21)(19,143)(21,143) and +(15,9) all FAIL. 111/113: no change; forced codes of 113 (work/cvi_38_*_LE0430_C4m1023_LO0029) / 111 are not reproducible between same-phase rows, no bit common to all rows (hence empty core), only per-phase fragments ((13,5)(15,5)(19,-203)(22,-204) for 113 rows 21/29).
- Forced re-fuzz (fz6l, forced_iso at new rows; control 80:28 forced == natural): 80:32, 80:24, 97:24, 97:20 gave codes; 87:25, 87:21, 91:25, 91:21, 25:29, 25:32 returned None (Quartus refuses to route that chain at that row: the chain is hardware-limited to some rows, "phase" is a routing property).
- Counts: col_vert_38.json 250 -> 259 entries (9 new row entries), validated 215 -> 236, board PASS 164 -> 183, FAIL/PARTIAL 19 -> 7 (17 row-27 half, 87, 91, 111, 113, 198, 207). rbf rebuild check: cv38_256R31 (row entry built through the normal path, no CV_BITS) == cv38_25Q31 (32c00bb3); cv38_80R28b == 80R28c (1ced3e65, board PASS). Regression: regress_ft.sh 22/22 SAME (work/logs/regress_6l.log), echo4 sha256 a36f70c9b952bf7b1ec22520f2183f1e0ca59cf2afaeffc5100a72b0292306aa unchanged.
- Files: examples/de0nano_cv38_<idx><variant>_openflow.v/.place for every design above (suffix Q = natiso code of that row, F = forced code, E = core, C/D = corrected-bit, A/B = 198 variants, s6/s20 = c slot), .rbf for the Z controls; passing rbfs not kept (tools/cv38/run6l.py NAME IDX R ROW - rebuilds an entry's row).

6m. Row-specific code audit, 9-LAB-tree tests, remaining FAILs, new columns (2026-12-09; backups work/bak6m/fuzz (before), NOTES.md copy; builder dirs work/cv37_bak, cv38_bak, rh_bak synced from fuzz/ (cmp identical) before and after each step; new tool tools/audit6m.py (outputs work/audit6m.json, audit6m_tab.json, audit6m_rep.json); tools/routing_model.py now prefers row-specific COLV entries (backup work/routing_model.py.bak6m))
- Step A (audit, no board). 344 validated entries (col_vert_37 69, 38 259, 39 39 listed incl. unvalidated; validated: 37 / 38 / 39 as in the counts below) compared with the raw natiso data (work/cvn_37/38/39_*: every result of the same chain, cleaned with the same ART/TOP rule as natiso_accept, row-common (>= 25 % of results of that dest row) bits dropped, extras = bits present in ALL slot-results of a row but not in the entry; restricted to the entry's own phase rows). Classes: col 37: 66 clean, 3 with extras (frames -10/-11/-2 = base/periphery moves, not the local select region: no entry), col 38: 167 core-only multi-row, 44 single-row or no raw data (single measured row: 43 + 1; noraw 7: entries from forced/own builds), 12 with local-region (frame 12..22) extras; col 39: 37 clean, 1 single, 1 no raw (own Quartus build entry 38). Tested row of the board-PASS entries (jobs files): no entry has a local extra AT its tested row (the extras are all at rows that were not tested), so no board-PASS result is invalidated.
  Finding 1 (11 entries): 38:122,157,159,165,166,174,184,205,213,226,246 (ph1, board PASS at row 29 only, cv38_<idx>R) - at row 25 every natiso slot-result has the extra pair (19,78)(22,79) (rows 29 and 33 clean): the 6l situation (row-specific merged bits). New entries 259..269 (row 25, core + (19,78)(22,79), "validated": false, src6m = source entry, rows [25]) - queued for a row-25 board test (needs a 9-LAB clock tree; Step B).
  Finding 2: 38:110 (ph2, bits only (14,49), no board): rows 26 and 30 both have (19,135)(21,135) in every result -> new entry 270 (row 26, unvalidated, untested).
  Finding 3: the (13,44)/(13,45) and (15,44)/(15,45) differences in entries 1-3, 16, 24, 25, 49-52, 55, 56 are the known row-parity line-10 select bits; each entry's own phase rows are consistent (no action). Entries 25/56/17 are covered by 6l.
  row_horiz_34..41 (tools/audit6m_rh.py, work/audit6m_rh.json; raw work/rhn_*): 175 entries, 0 without raw data, all measured at >= 4 dest rows; 13 show extras at some row, all of them the same pairs for every entry of the dest column = row-wide design artefacts, not chain codes: dest 37 (xs 38) row 31 (-12,-2)(-3,-2); dest 39 from xs 38 rows 24/27/28/30-32 (-9,-2),(-2,-1),(-12,-2),(-3,-2); dest 39 from xs 40 (entries 0,6,7,12) row 29 only (-16,60)(-13,60) (the board tests were at rows 31/32 = unchanged). No row-specific row_horiz entry added; no board test queued (low-frame (-12..-2, -2/-1) bits are the known periphery moves; (-16,60)(-13,60) at row 29 only is the one unexplained item: entries 39:0/6/7/12 not tested at row 29).
  Counts: col_vert_38 259 -> 271 entries (12 new unvalidated), validated 236 (unchanged), board PASS 183 (unchanged).
- Steps B, C, D NOT RUN (2026-12-09): every one needs a Quartus build and the gate (`ps -eo args | grep -cE '[n]gspice -b|[q]uartus_|[n]extpnr|[k]layout|[o]penroad|[v]ivado'` < 2) stayed at 2-3 for the whole session (about 40 min of waiting): another project's openroad (async_cp8d flow metrics.tcl), ngspice (run_ast16_c1_44.sp) and klayout def2gds jobs. No Quartus build, no board load was started; no wait loop left. Open queue for the next session: row-25 board tests of entries 259..269 (needs a 9-LAB tree, same as 97@24 / 229@25), entry 270, Step C (87, 91, 207, 198 forced fuzz; 111/113 per-row codes), Step D (col_vert for column 36/41).
- Regression after the routing_model change: work/aux/regress_ft.sh 22/22 SAME (work/logs/regress_6m.log); echo4 sha256 a36f70c9... unchanged; builder dirs cmp-identical to fuzz/.

6m results (second session, 2026-12-09; backups work/bak6m/fuzz; builder dirs cmp-identical; new: tools/cv38/update6m.py, fz6m.py (forced_iso with another source buffer), run6l.py/fz6l.py gates now by process NAME; build.py allows source row >= 23)
- Step 1 (row-25 entries 259..269, 10-LAB tree 38x32..38x23 built by Quartus, dest 25 / source 23, c slot 14): all 11 PASS 3x518 bytes (cv38_<idx>R25; 261 had one flaky run with 2 mismatched blocks, 6 further streams PASS), Z control cv38_259Z25 FAIL 3x (0 bytes), echo4 baseline PASS (one 515-byte flake of a 3-stream batch, usbip). validated True, board PASS. 97@24 (forced code from cvi:24) and 229@25 (cleaned natiso raw:25:16): NO routable placement with any c slot (cv38_97F24, cv38_229Q25 not built), stay as they are.
- Step 2 (entry 270, row 26): the entry (core (14,49) + (19,135)(21,135)) FAILED 3x; variants (14,49) alone FAIL, (13,40)(14,40)(14,49) FAIL; core + (19,135)(21,135) + (13,40)(14,40) PASS 3x (cv38_270C26), Z control FAIL. Entry 270 bits replaced (old in bits_before6m). Entry 110 (same chain, single bit (14,49), validated by the Quartus method, never board-tested) FAILED at row 30 (cv38_110R30) and PASSES with the 270 bits (cv38_110C30): bits replaced, board PASS (rows 26/30; rows 10/14 not tested).
- Step 3: forced fuzz (fz6m.py, Quartus): 87:29 with source buffers 31, 25, 23, 21 and 91:29 buffer 25 -> None (Quartus refuses: chain C4 22 -> LI 12 only from buffers 27/29, i.e. unroutable otherwise, not a wrong-bit question); 207 at row 21 gives (13,57)(14,58)(15,37) + (19,-117)(21,-117); 198 at row 23 gives (15,9)(15,21)(19,143)(21,143). 207 variants at 29/25 with (15,37) instead of (15,36) (207A29, 207A25) and with (19,-118) (207B29): all FAIL 3x. 87, 91, 207, 198 stay FAIL. 111/113: per-row forced codes (cvi:ROW, cleaned) PASS 3x518 at 113: rows 29, 27, 25; 111: rows 29, 27 (Z controls 113Z29, 111Z29, 113Z27 FAIL 3x): 5 new row-specific entries 271..275 (validated True, board PASS, "row" field); the generic 111/113 entries stay FAIL.
- Counts col_vert_38.json: entries 271 -> 276, validated 236 -> 253, board PASS 183 -> 201, FAIL/PARTIAL 7 -> 6 (17 row-27 half, 87, 91, 198, 207, 111/113 generic).
- Not done: 198 forced at rows 27/31/19, 111 at 25/23 and Step 4 (column 36/41 col_vert fuzz): the Quartus gate (process names) stayed >= 2 (other projects' vivado/ngspice) for > 20 min.
- Rebuild check: cv38_261R25 (9f9b1d4f) and cv38_113F27 (41f54b51) rebuilt byte-identical. regress_ft.sh 22/22 SAME (work/logs/regress_6m2.log); echo4 sha256 a36f70c9b952bf7b1ec22520f2183f1e0ca59cf2afaeffc5100a72b0292306aa unchanged.

6n. Work-dir cleanup, column 36 vertical chains, 198/111 forced codes (2026-12-09, wrap-up 2026-12-11; backups work/bak6n/fuzz (start of 6n), work/bak6n/fuzz_wrapup (before the wrap-up edits); builder dirs work/cv36_bak, cv37_bak, cv38_bak, rh_bak synced from fuzz/ by tools/sync_bak.sh (cmp identical) after every edit; new tools: tools/cv36/nat36.py (natiso for column 36, gate by process name), build.py (byte-stream ladder test, dest row 29..32), collect6n.py / update6n.py (record board logs), tools/sync_bak.sh; tools/natiso_accept.py: for column 36 the base artefacts are measured (bits in >= 95 % of all results) instead of the column-38 constants; tools/cv38/fz6m.py gate wait 20 -> 60 min)
- Cleanup (manifest work/CLEANUP_6n.txt): work/ 9.35 GB -> 0.42 GB (du 685 MB). Raw Quartus dirs of the natiso/forced runs (cvn/rhn/cvi/cvp/cvf) keep only result.json/code.json and small text; other Quartus dirs lose db/, incremental_db/, .sof/.pof and keep rbf as xz; the 22 regress dirs, echo4, aux, logs, pnr, builder backup dirs untouched; bak6k/6l/6m deleted after every file was found in git or live. Two breakages found and repaired (unxz of bl_e*/bl*_full top.rbf read by blinky_gen/pnr; 339 vt_tree_*/auto_clk_* top.rbf read by pnr auto.py checks()). audit6m.py/audit6m_rh.py outputs byte-identical before/after.
- Column 36 (new fuzz/col_vert_36.json): natiso over dest rows 29..32 (160 designs per slot batch, 103 cvn_36_* result dirs kept), accepted entries 79 (77 distinct chains; 78 C4 chains, 1 direct LE_BUFFER->LI; source dy -1: 40, +1: 33, +2: 4, -2: 2; phases 0..3: 15/15/24/24 + 1 with phase None; dest rows 29: 15, 30: 25, 31: 24, 32: 15), one row per entry (single-row cleaned natiso code). Board test through the column-36 byte-stream ladder (D11 -> I30 down links -> 38->37 I15 -> 37->36 I20 -> chain -> 36->37 I17 -> 37->38 I12 -> I1 up links -> C11): ALL 79 R designs PASS 3x518 bytes, 0 mismatched blocks (cv36_<idx>R<row>; entries 77 and 78, built last in the cut-off session, were tested on 2026-12-11: cv36_77R31 cbecff73, cv36_78R32 32edfaf5, echo4 baseline PASS before). 12 Z controls (chain code removed; entries 0, 1, 4, 12, 20, 28, 36, 44, 52, 60, 68, 76, one per 8 entries, each at the entry's row) FAIL 3x (0 bytes). Entries carry "board" and "note6n_board" (design, sha8, row, Z control where one exists). Counts col_vert_36.json: 0 -> 79 entries, validated 0 -> 79, board PASS 0 -> 79, FAIL 0. Z control only exists for 12 of the 79; the others rest on the ladder test and the same-ladder Z results (hop and ladder bits are common to all).
- Column 38 changes: entries 276/277 (198 at rows 27/31, forced_iso codes, unvalidated) and 278 (111 at row 25, forced_iso code, validated, row 25 / phase 1). Board: 198F27 (bc4f4711) and 198F31 (7c9e602d) FAIL 3x (0 bytes); 111F25 (bc10e228) PASS 3x518, Z control 111Z25 FAIL 3x, echo4 PASS (retested 2026-12-11 with the same rbfs: identical results). Counts col_vert_38.json: 276 -> 279 entries, validated 253 -> 254, board PASS 201 -> 202, FAIL/PARTIAL 6 (198 has no passing row (generic entry at 31/27, forced 27 and 31 all FAIL); 87, 91, 207, 17 and the generic 111/113 unchanged).
- Forced fuzz (work/logs/6n_fz.txt, fz6m.py, Quartus): 198 at rows 27, 31, 19 gives 11/12/15 bits (row 27: raw bits include row-wide (19,-282)(22,-282) etc., cleaned entry 276 keeps (15,9)(15,21)(19,-282)(19,143)(21,143)(22,-282); row 31 = the old row-31 code again, no new information; row 19: (13,49)(14,48) + a 4-row (19,-843/-563/-283) bit family) and 111 at rows 25, 23 gives 13/18 bits. Only rows 27, 31 (198) and 25 (111) were turned into entries and built; 198 at 19 and 111 at 23 were NOT turned into entries, built or tested (not attempted; 111:23 has source row 26, within the build.py limit of source row >= 23). 198 still has no passing row.
- Files: fuzz/col_vert_36.json, col_vert_38.json, 10 new clock trees (fuzz/clock_tree_L38x32_*.json/.clk.json), tools/cv36/*, tools/sync_bak.sh, tools/natiso_accept.py, tools/cv38/fz6m.py, examples/de0nano_cv36_*_openflow.v/.place (91 R/Z designs + variants 0R29b, 4R29b), cv38_198F27/198F31/111F25/111Z25 .v/.place, .rbf for the 13 Z controls only (passing rbfs not kept: tools/cv36/build.py NAME IDX R ROW rebuilds into work/NAME_open.rbf; tools/cv38/board.sh NAME... tests, UART=<DE0 FT232 by-id path>).
- Checks: cv36_77R31 (cbecff73) and cv36_4R29 (32e3e16f) rebuilt byte-identical (full sha256 equal). regress_ft.sh 22/22 SAME (work/logs/regress_6n.log); echo4 sha256 a36f70c9b952bf7b1ec22520f2183f1e0ca59cf2afaeffc5100a72b0292306aa unchanged (work/echo4_open.rbf, echo4base_open.rbf, examples/de0nano_echo4_handplaced.rbf). Builder dirs cmp-identical to fuzz/; git diff --stat fuzz/ after the builds shows only the intended col_vert_38.json change.
- Left: 198 (no row passes), 87/91/207/17 and generic 111/113 FAILs; 111 row 23 and 198 row 19 forced codes unbuilt; row_horiz 39:0/6/7/12 at row 29; columns 41/34/35 vertical chains (col_vert fuzz for them not started); column-36 chains tested at rows 29..32 only (no other rows).
6o. Board tests of the validated-but-untested tables, column 36 at other rows, column 41 vertical table, column 35 start (2026-12-11; backups work/bak6o/fuzz (start of 6o), work/bak6o/col_vert_41.tested.json; builder dirs work/cv36_bak, cv37_bak, cv38_bak, cv39_bak, rh_bak synced from fuzz/ by tools/sync_bak.sh (now incl. cv39_bak; cmp identical) after every edit; new tools: tools/rh/jobs6o.py (ladder job list for every row_horiz entry without "board"), tools/update6o.py (records board logs into the tables), tools/cv41/build.py and tools/cv35/build.py (byte-stream ladders for columns 41 / 35), CV_ANYHOP=1 in tools/cv36/build.py; hops.py now refuses ladders with two registers on one slot (DUPSLOT) and has a SIGTERM restore like cv36/cv38; cv37/cv39 builders accept phase None and restore on SIGTERM; tools/cv38/build.py allows rows >= 19; tools/natiso_accept.py: measured base artefacts for columns 36 and 41; tools/cv36/nat36.py gate < 2; tools/pnr/pnr.py: PNR_MAXCOST (default behaviour unchanged); logs work/logs/6o_*.txt)
- Step 1. 111 at row 23 (forced code of 6n, cvi:23, 14 bits, source row 26): cv38_111F23 (cd10b4d0) PASS 3x518, Z cv38_111Z23 FAIL 3x (0 bytes), echo4 baseline PASS; new entry col_vert_38 #279 (row 23, phase 3). Row_horiz_39 entries 0, 6, 7, 12 at row 29 (ladder 39:8,40:1,39:X,38:36; hz39_<X>R29): PASS 3x518 for all four, Z hz39_0Z29 FAIL; the unexplained row-29-only pair (-16,60)(-13,60) is not needed (recorded as "board_row29_6o"). 198 at row 19: first attempt "no routable placement" was the placer cut-off (PNR_CHAIN_SHUFFLE rejects cost >= 300; the 17-LAB ladder costs exactly 300 = 28 vertical links x 10 + chain 20, no violation; pnr.py alone placed it with 93 hops); with the new env PNR_MAXCOST=301 (default behaviour unchanged, regress 22/22 SAME) cv38_198F19 (forced code, 11 bits, source row 17, 17-LAB tree) was built: board FAIL 3x (0 bytes), Z cv38_198Z19 FAIL as well; new entry col_vert_38 #280 (row 19, unvalidated, board FAIL); 198 still has no passing row
- Step 2 (board tests, byte-stream ladders, 3x518 bytes each, echo4 baseline before and after every batch): col_vert_37: 38 of 38 untested entries PASS (cv37_<i>R, rows 28..32 = the highest row of each entry <= 32), Z controls 9 FAIL (entries 2, 3, 8, 15, 16, 29, 34, 47, 52; entry 24 is a direct LE_BUFFER->LI hop: an empty code falls back to li_struct's code, Z identical to R, not a control). col_vert_39: 10 of 10 PASS (cv39_<i>R), Z 5 FAIL (entries 0, 1, 2, 3, 8). row_horiz_34..41: 131 of the 132 entries without board result PASS (ho<file>_<idx>R, ladder = proven into path + entry + proven return path, tools/rh/jobs6o.py; rows 29..32 by the entry's phase, else 31/32); the 132nd, row_horiz_39:24 (35->39 R4, phase 0), has no row in 29..32 (not tested). Z controls: 21 valid Z FAIL (ladder types 34:1, 36:1, 36:2, 37:15, 37:21, 38:0/1/4/8/14/15/22, 39:1/18/25, 40:0/3, 41:1, 35:6, 37:2, 37:5); 3 Z PASSED and are inconclusive (35:3, 35:4: the alternative line code reaches the same input, simcheck2 0 mismatches; 37:1: first ladder had a slot clash) and no valid Z exists for the direct hops 35:x and 37:7 (no alternative line). Pitfalls found: (a) two registers on one slot make the ladder invalid: ho36_10R first FAILED 3x (s1/s3 both at (37,31) N12: hop 36:10 and return 38:45 both source from slot 12), ho37_0R (slot 0 = the d register), ho37_12R (N10 = D11 pin slot), ho40_7R (39,31,24), ho41_3R (40,32,4), ho37_1R (N2 = C11) were rebuilt with another proven return hop or row (36:10 with 38:0, 40:7 with 38:14, 41:3 with 39:7, 37:0 at row 32, 37:12/37:1 at row 31) and then PASS; hops.py now stops with DUPSLOT; (b) two builders running at once (hops.py of one queue and cv38 of another) overwrote fuzz/ and the backup dirs once: restored from work/bak6o/fuzz, no result lost; builders now restore on SIGTERM.
- Step 3 (column 36 at other rows): 17 entries (every chain type/phase group: direct dy -1; C4 dy -1 phases 0/2/3, dy -2 phases 0/3, dy +1 phases 1/2/3, dy +2 phases 1/2; 1-3 entries per group) rebuilt with their own code at dest row = rows[0] - 4 (rows 25..28, same phase) and the same ladder (hops 37:10, 36:0, 37:14, 38:45 used outside their measured rows with CV_ANYHOP=1: row 36:0/37:14 were measured at 29..32 only; the ladder itself tests them): ALL 17 PASS 3x518 (cv36x_<i>R<row>), 7 Z controls (entries 0, 2, 5, 7, 10, 27, 36) FAIL 3x. So the column-36 codes are NOT row-specific (rows 29..32 vs 25..28), unlike col 38; no forced fuzz was needed. Recorded as "board_other_row6o" in col_vert_36.json (no table change).
- Step 4 (column 41): natiso (tools/cv36/nat36.py X=41, 80 designs, rows 29..32, dy -2..2, slots 0,4,..28; 45 usable results, base artefacts (13,-3)(15,-4)), natiso_accept 41 --with-unvalidated: new fuzz/col_vert_41.json 35 entries (1 natiso-core direct hop validated over 3 rows, 34 single-row cleaned codes; dy/phase: -2/0 x4, -2/3 x4, -1/0 x2, -1/2 x3, -1/3 x3, +1/1 x3, +1/2 x3, +1/3 x4, +2/1 x4, +2/2 x4). Board: ladder D11 -> 38->39 (39:8) -> 39->40 (40:1) -> 40->41 (41:0) -> chain -> 41->40 (40:14) -> 40->39 (39:6) -> 39->38 (38:36) -> C11 (tools/cv41/build.py): ALL 35 PASS 3x518 (cv41_<i>R<row>), 5 Z controls (entries 6, 12, 18, 24, 30) FAIL 3x. Entries carry "board", "note6o_board", "board_z". The first 32 entries were tested from work/cv36_bak (a builder restore had put the 32-entry accept back into fuzz/); entries 32..34 come from the second natiso batch and were tested afterwards.
- Column 35: natiso X=35 (40 designs, dest rows 29..32, dy -2..2, slots 0/8/16/24; Quartus refused most chains: 8 usable results) -> fuzz/col_vert_35.json 6 single-row entries (dy -2/phase 3, +1/phases 1,2,3, +2/phases 1,2; all C4 chains); ladder D11 -> 38->37 (37:10) -> 37->36 (36:0) -> 36->35 (35:0) -> chain -> 35->36 (36:4) -> 36->37 (37:14) -> 37->38 (38:45) -> C11 (tools/cv35/build.py): all 6 PASS 3x518 (cv35_<i>R<row>), Z cv35_0Z29 and cv35_3Z29 FAIL 3x; col_vert_35.json 0 -> 6/6/6. Slots 4/12/20/28 and column 34 not started
- Counts (entries / validated / board PASS): col_vert_36 79/79/79 (unchanged); col_vert_37 69/69/31 -> 69/69/69; col_vert_38 279/254/202 (11 board FAIL) -> 281/255/203 (12 board FAIL) (entry 279 = 111 row 23 PASS; entry 280 = 198 row 19 FAIL, unvalidated); col_vert_39 39/39/29 -> 39/39/39; col_vert_35 0 -> 6/6/6; col_vert_41 0 -> 35/35/35; row_horiz_34 4/4/1 -> 4/4/4, _35 7/7/1 -> 7/7/7, _36 12/12/2 -> 12/12/12, _37 23/23/7 -> 23/23/23, _38 83/83/19 -> 83/83/83, _39 27/27/10 -> 27/27/26, _40 15/15/2 -> 15/15/15, _41 4/4/1 -> 4/4/4 (row_horiz total 175 entries, board PASS 43 -> 174).
- Gate note: nat36.py originally allowed < 3 heavy jobs; the first column-41 batch (and part of the first column-35 batch) therefore ran while two foreign ngspice jobs were active; gate changed to < 2 afterwards (tools/cv36/nat36.py). Quartus builds were stalled for long periods by those foreign jobs; ladders whose clock tree existed were built without Quartus.
- Files: fuzz/col_vert_41.json, col_vert_35.json, updated col_vert_36/37/38/39.json and row_horiz_34..41.json, new clock trees, tools/ (above), examples/de0nano_<name>_openflow.v/.place for all 6o designs and .rbf for the Z controls only (passing rbfs not kept: rebuild with tools/rh/hops.py / tools/cv37|39|41|35/build.py; list in work/aux/jobs6o_*.txt is not committed, jobs6o.py regenerates the ladder list).
- Checks: cv41_28R31 (de2ffac3...) and ho38_32R (388e93c4...) rebuilt byte-identical (full sha256 equal); regress_ft.sh 22/22 SAME (work/logs/regress_6o.log); echo4 sha256 a36f70c9b952bf7b1ec22520f2183f1e0ca59cf2afaeffc5100a72b0292306aa unchanged. Extra board slot for main: rsuart_de0_top 3.3-V LVTTL rebuild (3 loads x 3 runs at 115200: run 1 byte 0 = 0xD5 every time, runs 2/3 PASS; echo4base PASS after), result in uart16450_s7/rtlskills_eval2/BOARD_DE0.md.
- Left: column 35 natiso slots 4/12/20/28 (only 6 entries so far) and column 34 vertical chains; column 41 and 35 tables are single-row codes (one row per entry, like 6n column 36), not natiso-core phase tables; 87/91/207/17 and generic 111/113 FAILs, 198 (no passing row); row_horiz_39:24 untested; no valid Z for the direct row_horiz_35/37 hops; col_vert_36 not retested below row 25 or at row 33; hop rows <29 only exercised inside the column-36 ladders.

6p. Z controls redone, column 36 at rows 22..24, column 35 completed, new column 34 (2026-12-11; backups work/bak6p/fuzz (start), work/bak6p/blinky_gen.py.bak, hops.py.bak, col_vert_35.pre_accept.json; builder dirs synced by tools/sync_bak.sh (cmp identical) after every edit; new tools: tools/update6p.py (records board logs), tools/cv34/build.py (column-34 byte-stream ladder, dest rows 29/31); PNR_ZSKIP in tools/blinky_gen.py (default unset = no change), ZNONE=Z|R and ALLOWROW=1 in tools/rh/hops.py; tools/natiso_accept.py measures the base artefacts for columns 34/35/36/41; work/aux/board6p.sh = board6o.sh with 3 load retries; logs work/logs/6p_*.txt)
- Step 1 (leftovers). row_horiz_39:24 (35->39 R4, phase 0, row 28 only): ladder 37:10,36:0,35:0,39:24,38:36 at row 28 (36:0 and 35:0 outside their measured rows 29..32, ALLOWROW=1): hz39_24R28 PASS 3x518, Z hz39_24Z28 FAIL 3x. Why the three "inconclusive" 6o Z controls (35:3, 35:4, 37:1) PASSED: wrong Z construction, not redundant code. blinky_gen applies li_struct's code for a direct link ("<line>|LE_BUFFER@dx,dy_Ibuf", e.g. line 0 / buf 1: (-16,2)(-15,3)(8,0)(13,0)(15,0)(15,17)) before the table code, and an empty table code falls back to it; the 6o Z (another line's bits) was therefore added to a complete line code. New Z = PNR_ZSKIP (suppress li_struct and table code for that one link; hops.py ZNONE=Z removes the entry bits too, ZNONE=R keeps them = "entry bits alone"). Results (3x518, echo4 baseline around the batches): Z FAIL for 35:0, 35:1, 35:2, 35:3, 35:4, 35:5, 37:1, 37:7 (the direct hops that had no valid Z: all now have one), entry-bits-alone R' PASS for 35:3, 35:4, 37:1, 37:7 (the entry's own bits are sufficient and necessary). Entries carry "board_z" (new text) and "board_entry_only6p".
- Step 2 (column 36 at rows 19..24, tools/cv36/build.py with CV_ANYHOP/CV_ANYROW, PNR_MAXCOST=400; cv36y_<i>R|Z<row>): 18 R + 14 Z built. PASS 3x518 where dest and source row are both >= 22: 11@24, 3@24 (direct), 27@24, 14@23, 6@23, 22@22, 32@22, 55@22 (dy -1 ph0, dy -1 direct, dy -2 ph0, dy -1 ph3, dy +1 ph3, dy +1 ph2 x2, dy +2 ph2). FAIL for every design whose dest or source row is <= 21 (12@22/16@22 source 21, 44@23 source 21, 9/17/69@21, 3@21, 13@20, 20/15@19) - but the ladder itself fails there: pure ladders without any chain under test, 37:10,36:0,37:7,38:45 at rows 23/22 PASS, at 21/20/19 FAIL (ho_lad23..19) and 37:10,38:45 at 21/20/19 FAIL (ho_lb21..19). So rows <= 21 are NOT a statement about column 36: the column-38 down/up links or the hops (proven only at rows >= 22/23..32) fail there; cause not isolated (could also be the clock tree for the long LAB sets). This also casts doubt on the 6o result "198 has no passing row" (198F19, its ladder is the same kind of ladder at row 19). All 14 Z FAIL. Conclusion: column 36 codes are row-independent over rows 22..32 for every chain type/phase group tested there (with 6o rows 25..28 and 6n rows 29..32); rows 19..21 are untestable until the low-row ladder works; row 33 is not testable with the table: it has phase 1 and the only phase-1 chains have dy +1/+2 (source row 34/35, outside the die), no phase-1 chain with dy <= 0 exists (needs a natiso with dest row 33). Results are in "board_other_row6p" (INCONCLUSIVE tag for the ladder-fail ones).
- Step 3 (column 35). The 6o "Quartus refused most of the 40 designs" was wrong: that natiso run was only cut off after the slot-0 pass (8 of 10 slot-0 designs gave results, the slot 8/16/24 dirs held only top.v/extra.qsf, never compiled); the design generator needs no change. natiso X=35 (tools/cv36/nat36.py, slots 4,12,20,28,8,16,24, dest rows 29..32, dy -2..2) finished 77 of 80 designs (3 last slot-24 designs never run; the DC-DC / other heavy jobs kept the gate shut for long stretches) -> natiso_accept 35 --with-unvalidated (measured base artefacts: none >= 95 %): 47 new single-row entries (phases/dy: -1/0 4, -1/2 5, -1/3 5, -2/0 6, -2/3 7 (incl. old), +1/1 5, +1/2 4, +1/3 7, +2/1 5, +2/2 5 incl. the old six). Board (tools/cv35/build.py ladders, rows 29..32): 45 of 47 PASS 3x518; entries 31 (row 30) and 44 (row 31) FAIL (0 bytes, twice, left "validated": false); 18 Z controls FAIL 3x. col_vert_35 6/6/6 -> 53/51/51.
- Step 4 (column 34): natiso X=34 (dest rows 29 and 31 only, because the return hop of the ladder is the R4 34->37 at rows 29 (37:15) / 31 (37:16); slots 0,4,..28, 40 designs, all gave chains) -> fuzz/col_vert_34.json 40 single-row entries (dy/phase: -1/3 8, -2/3 8, +1/1 8, +1/3 8, +2/1 8; all C4 chains). Ladder D11 -> 38->37 (37:10) -> 37->36 (36:0) -> 36->35 (35:0) -> 35->34 (34:0) -> chain -> R4 34->37 -> 37->38 (38:45) -> C11 (tools/cv34/build.py): ALL 40 PASS 3x518 (cv34_<i>R<row>), 14 Z controls FAIL 3x. col_vert_34 0 -> 40/40/40.
- Counts (entries / validated / board PASS), before -> after: col_vert_34 -> 40/40/40; col_vert_35 6/6/6 -> 53/51/51; col_vert_36 79/79/79 (no change; 17 more "board_other_row6p" retests recorded); col_vert_37 69/69/69; col_vert_38 281/255/203; col_vert_39 39/39/39; col_vert_41 35/35/35 (all unchanged); row_horiz_34 4/4/4, _35 7/7/7, _36 12/12/12, _37 23/23/23, _38 83/83/83, _40 15/15/15, _41 4/4/4 (unchanged), _39 27/27/26 -> 27/27/27. Z controls (board_z present): direct hops 35:0-5, 37:1, 37:7 new; 39:24 new.
- Incidents: the USB-Blaster dropped several times (Windows-side usbipd re-attaches when hand plugged the Shrike-Fi / Arty); the first aborted batch and a batch of column-36 results (cv36y_9R21 ff., recorded 0 bytes) were INVALID and the whole batch re-run (6p_board_3b); board6p.sh retries a load 3 times (one JTAG "bad IDCODE 0x2f2e2f2e" after a re-attach cleared on retry). The shared heavy-job gate was shut for hours by other jobs (ngspice, oss-cad-suite), so Quartus work was slow, no gate violation by this session; natiso/builder runs were stopped by PID (mine) twice and restarted from cached results.
- Checks: cv34_0R31 (d1d68d62...) and cv35_12R31 (3ce2c0eb...) rebuilt byte-identical (full sha256 equal); regress_ft.sh 22/22 SAME (work/logs/regress_6p.log before the step-2 queue and regress_6p_final.log at the end; PNR_ZSKIP unset = no change); echo4 sha256 a36f70c9b952bf7b1ec22520f2183f1e0ca59cf2afaeffc5100a72b0292306aa unchanged (work/echo4_open.rbf, echo4base_open.rbf, examples/de0nano_echo4_handplaced.rbf); all echo4 baselines PASS.
- Files: fuzz/col_vert_34.json, updated col_vert_35/36 and row_horiz_35/37/39 json, clock trees, tools/ (above), examples/de0nano_<name>_openflow.v/.place for the 6p designs and .rbf for the Z controls only (rebuild: tools/rh/hops.py, tools/cv34|35|36/build.py; work/aux/copyex6p.sh copies them).
- Left: low-row ladder (rows <= 21) fails even with no chain, cause open; col_vert_36 rows 19..21 and row 33 untested; column 35 entries 31/44 FAIL (unvalidated) and 3 slot-24 natiso designs not run; 87/91/207/17 and generic 111/113 FAILs, 198 (no passing row; row-19 ladder suspect); column 34 / 35 / 41 tables are single-row codes; direct col_vert hops (2-element chains, e.g. col_vert_37:24) still have no real Z (same li_struct fallback as the row_horiz one; PNR_ZSKIP would need a column-vertical variant).

6q. Column 35 slot 24 / entries 31+44 retest / low-row ladder bisect (2026-12-12; backups work/bak6q/fuzz; new tools: tools/rh/lad6q.py (hops.py with LOW=<row> links below the hop row, EXTRALAB="x,y;..." clock-tree-only LABs, "-" = no hops), tools/rh/lad6q2.py + spec6q.py (explicit register chain via SPEC, to mix column 37/38 links), tools/rh/patchq6q.py (patch Quartus-bitstream bits into the model rbf, CRCs fixed), tools/rh/ddmin6q.py (delta-debug driver); CV_ADDROW=1 / phase-assert bypass with CV_ANYROW in tools/cv35/build.py; logs work/logs/6q_*.txt)
- Step 1 (column 35). The 6p "3 slot-24 designs never run" was 1 design (ys 31, yd 32; the other slot-24 results were cached, 78 of the 80 generated designs have a result, 2 never produce a chain). natiso_accept 35 --with-unvalidated: no multi-row core (all chains < 3 rows), 1 new single-row entry (#53: dy -1, C4 idx 10 up/same row, LI 7, phase 0, row 32, 8 bits); existing 53 entries unchanged. cv35_53R32 (e1aaade9) PASS 3x518, Z cv35_53Z32 (b9e6de1c) FAIL 3x, echo4 baseline PASS before/after. col_vert_35 53/51/51 -> 54/52/52.
- Step 2 (entries 31 and 44). cv35_31R30 (6843ccde) and cv35_44R31 (ab8af3ca) FAIL a third time (0 bytes x3, baseline PASS); entries stay "validated": false. Cause not isolated. Checked: (a) bit overlap: both share only the constants (16,0)(18,0) and bits that other PASS entries also carry ((13,41)(14,41)(14,17) with 5/10/11/12/30/38..., (14,44) (-12,-2)(-3,-2)(15,21) with 2/4/16/25/...); the only bits unique to one entry are (19,73)(21,73) of 31 (the LE_BUFFER I4 -> C4 idx1 (0,0) selection, no other entry has C4 (0,0,1)); 44's (19,143)(21,143) are shared with PASS entry 24 (same dy -2, C4 (0,-1,1), LI 4). (b) dest row / ladder: both have source row 29 and the source register at slot 4 (b = (35,29) N4: the only two entries with slot 4 at source row 29; slot 4 at source row 30 (entry 24, 15) passes, source row 29 with other slots passes). Ladder hops identical to passing designs (same 36:0 slot 8 etc). (c) moved codes: entry 24 (PASS at row 32, source 30) rebuilt at row 31 (source 29, CV_ADDROW, phase-free): cv35_24R31 (32276191) FAIL; entries 44 at row 32 (cv35_44x32) and 31 at row 31 (cv35_31x31) FAIL. The codes are single-row, so (c) is only suggestive: the source-row-29 slot-4 position cannot be separated from row-specific code artefacts. Remaining suspect: register slot 4 at (35,29) (or the natiso artefact bits (14,17)/(13,41) of 31, (14,44)(15,21) of 44). Entries carry "note6q_board".
- Step 3 (low-row ladder, rows <= 21). Everything below uses the Quartus-free flow; board 3x518 each, echo4 baseline before/after.
  * Column-38 links only, no hops: lq_c21/c20/c19 (D11 -> down links to row R, d, up links) FAIL 3x. So hops are not the cause (hop rows were never the problem).
  * lq_h22l21 (hop at row 22, but links extended to row 21 and back: LOW=21) FAIL; lq_lb22 (plain ladder at 22, same hops) PASS. So the failure appears as soon as a register at row 21 is in the data path.
  * Clock tree: lq_x21 (row-22 ladder plus LAB (38,21) in the tree, no register there) PASS, lq_x19 (LABs 21,20,19 in the tree) PASS: the tree construction for these LABs is not what breaks (the tree is only needed there if an FF is clocked).
  * Mixed column 37/38 designs: lq_TA/lq_TB (hop at row 21, column 37 up or down link, other direction in column 38) FAIL; their controls at rows 22/23 (lq_TA2, lq_TB2) PASS, which also shows for the first time that the direct I30/I1 links work in column 37 (rows 22/23). Quartus/model mix is not isolated by these (both directions cross 22<->21).
  * Decisive: qcheck2 lq_c21 (Quartus compiles the same placement): Quartus's own bitstream lq_qc21 (work/lq_c21_q/top.rbf) PASSES, as does lq_qlb22. So the hardware is fine at row 21 and our model emits something wrong or missing. Model-on-Quartus-routing (lq_qo21) FAILS; patching ALL 153 CRAM diffs into it (CRCs fixed by Rbf.fix_crcs, an earlier un-fixed patch was a CRC FAIL and is invalid) PASSES (lq_pall21). Narrowing by board delta-debugging (about 14 rounds, some rounds INVALID: first echo4 of a batch glitched, 519/507 bytes, twice, and one batch was aborted for a board pause): the 43-bit set cur (frames 1763, 1837, 1841..1870, 1871 ...) passes; within it the groups bit lane 3 (row 20 region bytes 251..290 in frames 1837,1841,1846,1857,1858,1863,1868,1869), lane 0 (rows 31/33 bytes 180/183/281/295 in frames 1848..1870) and the frame-1837 spine bits (rows 21..28) are each NECESSARY (dropping any group FAILS) and k3 + k0 + 1837 together (39 bits, lq_h4) PASS. The first Quartus clock route for LAB (38,21) is GLOBAL_CLK_V_X37_Y17_I18 -> SCLK_TO_ROWCLK_BUF_X37_Y21_I56 -> LAB_CLK -> BLK_CLK_BUF I5: it needs row-20 (lane 3) bits that our vote-built tree does not contain. Adding the 21 missing of those 39 bits to the 12-LAB tree file (copy work/bak6q/tree21_plus39.json) and rebuilding our own design (lq_t21) still FAILS, so the tree bits are necessary but not sufficient; the remaining 313 differences between our emitted rbf and model-on-Quartus-routing (link LI codes at 1846/1852/1856..., unused-bit defaults) were not bisected. Finding: the row <= 21 failure is a model/clock-route gap at row 21 (not hardware, not hops, not tree membership); not fixed, so column 36 rows 19..21 and entry 198 (cv38_198F19) were NOT retested. Tree files in fuzz/ are unchanged (the 21-bit variant was restored).
- Counts (entries / validated / board PASS), before -> after: col_vert_35 53/51/51 -> 54/52/52; all other tables unchanged (col_vert_34 40/40/40, 36 79/79/79, 37 69/69/69, 38 281/255/203, 39 39/39/39, 41 35/35/35; row_horiz_* unchanged).
- Checks: regress_ft.sh 22/22 SAME (work/logs/regress_6q.log); echo4 baselines PASS (a36f70c9 start of every clean batch). Board pause for hand ~10:55-10:57, interrupted ddmin round INVALID.
- Files: fuzz/col_vert_35.json, tools/ (above), examples/de0nano_{cv35_53R32,cv35_53Z32,lq_*}_openflow.v/.place and the Z control .rbf cv35_53Z32.

6r. Low-row ladder fixed: row-21 clock bits + Quartus-style LUT ports at row <= 21 (2026-12-12; backups work/bak6r (fuzz_start = fuzz before the edits, row21_clk_extra.json, row20_19_gaps.json); new tool tools/rh/ddmin6r.py (board delta debugging towards a passing rbf, units frame | func | rest bit); PNR_CDROWS in tools/pnr/pnr.py (default 21, 0 = off); PROV_DUMP in tools/blinky_gen.py (bit provenance, debug only); logs work/logs/6r_*.txt)
- Bisect (base lq_t21 = our own row-21 ladder, FAIL; target lq_h4 = Quartus routing + the 39 bits, PASS; 278 differing CRAM bits, CRCs excluded; each candidate 3x518, echo4 baseline before/after every batch, all valid). Probe: the 22 bits of the lane-3 row-20 group + lane-0 bytes 180..183 group alone FAIL, the other 256 bits PASS (so the 6q groups k3/k0 are already satisfied by the tree21_plus39 tree), all 278 PASS. The 256 bits are per-LAB-row routing/LUT differences at EVERY row 20..31 (Quartus uses other LUT ports and LI lines than our router: it feeds LUT inputs datac/datad, we use dataa/datab); bits of rows < 22.5 alone (44 bits) PASS, rows >= 22.5 (212) FAIL. Bit-level ddmin (about 50 board rounds, 5 candidates per session) from 44 -> 9..12 bits, all LUT-mask (frames 1859..1862) and LUT-input-mux (LIM, frames 1846/1852/1855/1856) bits of the LEs of LAB (38,21) and (38,22), lane 2 (stopped at 10 bits [1846,95,2],[1846,96,2],[1849,21,2],[1855,20,2],[1859,91,2],[1859,96,2],[1860,21,2],[1860,26,2],[1860,96,2],[1861,20,2], not 1-minimal; work/logs/6r_cur.json, resume = RESUME=1 RND=60 tools/rh/ddmin6r.py lq_t21 lq_h4 rest). Interpretation: the LE at row 21 must use Quartus's port/route (LOCAL_LINE I7 -> datac, LI I15 -> datac, LI I29 -> datad) instead of our LE_BUFFER I15 -> LI I33 -> dataa.
- Model fix, two parts. (1) pnr.py: LABs of rows <= 21 (not arithmetic LEs) try datac, datad before dataa, datab (PNR_CDROWS, default 21; PNR_CDROWS=0 = old behaviour). The router then picks Quartus's own local-line route at row 21 (pips equal Quartus for the LE inputs). lq_p21c (CDROWS=21, row 22 stays dataa) PASS, so the row-22 bits in the ddmin set were not needed. (2) clock tree: the 21 bits that the vote-built 12-LAB tree lacks (row-20 region lane 3, lane-0 rows 31/33 bytes 170..183/295 and frames 1837..1870; work/bak6r/row21_clk_extra.json, = the 21 of the 39 not in the tree) are added as table "R8_row21_clk" to every fuzz/clock_tree_L*.json whose set contains LAB (38,21) (20 files); rows 20 and 19 need further Quartus-measured bits: qcheck2 lq_p20b / lq_p19b, bits of the model-on-Quartus-routing vs Quartus diff that are lane 3 or lane 0 byte >= 165 in frames 1837..1870 (34 / 36 bits, work/bak6r/row20_19_gaps.json) stored as "R8_row20_clk" (sets with 38x20) and "R8_row20_19_clk" (sets with 38x19). blinky_gen applies all tables of a tree file, so no generator change was needed beyond the files. Why the bits belong there: they are the ROWCLK/LAB_CLK structure of Quartus's route GLOBAL_CLK_V_X37_Y17 -> SCLK_TO_ROWCLK_BUF_X37_Y<row> -> LAB_CLK I5; the vote over R8/E1/J15 drops them because they depend on the pin, and rows near the vertical spine (Y17) have their own buffer bits that rows >= 22 do not need (rows >= 22 are unaffected: no tree file without 38x21 was touched, no LAB of row >= 22 uses PNR_CDROWS).
- Board (3x518, echo4 a36f70c9 before/after every session): lq_p21b (CDROWS=22, plus39 tree) PASS; lq_p21c / lq_r21 (final default flow) PASS; lq_p20c = lq_r20 PASS; lq_p19c = lq_r19 PASS (byte-identical rebuilds). Z controls: lq_z21 (PNR_CDROWS=0, same tree) FAIL; tree-Z lq_p21a (original tree, ports ok) FAIL, lq_p20b / lq_p19b (row-21 tree bits only, no row-20/19 bits) FAIL; lq_t21 (earlier, dataa ports) FAIL. Caveat: lq_z20 and lq_z19 (CDROWS=0, full trees) PASS, so the port rule is necessary only for the row-21 turn-around LE; it is kept for rows <= 21 because it is harmless there (lq_r20/r19 PASS).
- Column 36 retest: cv36y_13R20 (433ea4ac) PASS, Z cv36y_13Z20 FAIL; cv36y_20R19 (97a61ad6) PASS, Z cv36y_20Z19 FAIL (entries 13 and 20 now carry "board_other_row6r"; their rows 20/19 are real passes). cv36y_9R21 (dest row 21, columns 36/37 at row 21) FAIL, also with the lane-3/lane-0 diff bits of the Quartus build of that design added to its tree (cv36y_9R21b FAIL): the column-36/37 LABs of row 21 need clock/LAB bits that were not isolated (qcheck2 cv36y_9R21: 209 differing bits, 60 lane-3/lane-0 ones in frames 1766..1870, work/cv36y_9R21_q). Entry 198: cv38_198F19 could not be rebuilt in the current flow (auto: "FAILED slot nod"), the 6o result (FAIL, from the old rbf) stands, NOT retested.
- Counts (entries / validated / board PASS) unchanged: col_vert_34 40/40/40, 35 54/52/52, 36 79/79/79, 37 69/69/69, 38 281/255/203, 39 39/39/39, 41 35/35/35; row_horiz_* unchanged. New tree tables: 20 clock-tree files extended.
- Checks: regress_ft.sh 22/22 SAME (work/logs/regress_6r_final.log; note it re-emits from the stored pnr.json, so the port rule is checked separately: it only acts on LABs of row <= 21, none of the 22 designs uses one). Open: bit-minimal ddmin set, a generator rule for the row-21 clock bits instead of measured tables, column 36/37 row 21, entry 198.

6r ddmin result (2026-12-12). Bit-level ddmin of lq_t21 -> lq_h4 resumed from the 10-bit set (RESUME=1 RND=60, ~20 board rounds, echo4 before/after valid except where noted). Board-verified PASS sets: 8 bits, 7 bits, 6 bits (r6_76_4: lane 2 frames 1849/1855/1859/1860/1861) and finally 4 bits (r6_78_1): [1849,21,2], [1855,20,2], [1859,91,2], [1860,21,2] (all lane 2, 3x518 mismatched-blocks 0). The dropped bits are [1846,95],[1846,96],[1860,96],[1861,20]. 1-minimality of the 4 is NOT confirmed: the last session (rnd 79, the 4 single-removal candidates) was flagged INVALID by the script (log work/logs/6r_dd_79.txt is a doubled/overwritten log, all of its candidates FAILed, echo4 at start and end PASS), so the singles are probably needed but unverified. State: work/logs/6r_cur.json = the 4 bits; resume = RESUME=1 RND=80 tools/rh/ddmin6r.py lq_t21 lq_h4 rest (remove-one candidates only). Tool fix: the ddmin cache key now uses the bit contents (it used unit indices, which collide when RESUME shrinks the unit list; rounds 62..72 may have taken stale cache hits, but every PASS set listed above was run on the board).
6r ddmin CONFIRMATION (2026-12-14, valid sessions, fresh logs, echo4 3x518 PASS at start and end; board SRAM loads only). The 4-bit set was NOT minimal. Round 81 (work/logs/6r_dd_81.txt; 4-bit control r6_81_0 PASS): removing [1849,21,2] FAIL, [1855,20,2] FAIL, [1859,91,2] PASS, [1860,21,2] FAIL. So [1859,91,2] is not needed. Round 82 (work/logs/6r_dd_82.txt; 3-bit control r6_82_0 PASS): removing [1849,21,2] FAIL, [1855,20,2] FAIL, [1860,21,2] FAIL. FINAL 1-minimal passing set (3 bits, lane 2, 3x518 mismatched-blocks 0): [1849,21,2], [1855,20,2], [1860,21,2] applied to lq_t21. Each bit is needed (removal FAILs, received 0). work/logs/6r_cur.json = the 3 bits (4-bit set saved as 6r_cur_4bit.json). Rounds were run with a one-off script (candidate = lq_t21 + bits from lq_h4, same construction as ddmin6r.py) because the ddmin6r.py cache would have skipped the control.
Meaning (rows by lab_grid: LAB (38,21) = lane 2 high byte 21, LAB (38,22) = lane 2 high byte 91; relbyte db = hb - byte): [1849,21] row 21 db 0 and [1855,20] row 21 db 1 are LUT-input-mux (LIM) bits of an LE of LAB (38,21) (Quartus uses datac/datad ports: LOCAL_LINE I7 -> datac, LI I15 -> datac, LI I29 -> datad); [1860,21] row 21 db 0 is a LUT-mask bit of the same LAB (mask permuted for the datac/datad port); [1859,91] row 22 db 0 is a LUT-mask bit of an LE of LAB (38,22). The exact LE number per bit was not decoded.
Model coverage: lq_r21 (PNR_CDROWS=21) already has h4's value at [1849,21], [1855,20], [1860,21] (3 of 4). [1859,91] (row 22 mask) is 0 in lq_r21/lq_p21c although those PASS, so it is only needed in the lq_t21 context (row 22 mask/port interplay with our old row-21 route), not in the model; the minimal set is therefore not a strict subset of the model's emitted bits (3/4), but the model passes without the 4th.

6s. Entry 198 row 19 ("slot nod") fixed and retested (2026-12-14).
- Cause: "cv38_198F19 FAILED slot nod" is not a slot problem. tools/cv38/run6l.py tries the c slots 14 12 6 20 22 free nod and prints the last one tried when none produced an rbf. In every slot the placer (tools/pnr/pnr.py, PNR_CHAIN_SHUFFLE cut-off: cost >= 300 rejected) discarded all placements: the 16-LAB ladder (rows 17..32, 28 vertical links x 10 + chain 20) costs exactly 300 with no violation (6o already found this and built the old rbf with PNR_MAXCOST=301 by hand; run6l/build.py never set it, so every rebuild failed).
- Fix: tools/cv38/build.py sets PNR_MAXCOST = 20*(hi-lo)+1 when the ladder base cost 20*(hi-lo) is >= 300 and PNR_MAXCOST is not already set (violations add >= 300, so they are still rejected). pnr.py untouched; other builds unaffected (ladders < 300 keep the default). regress_ft.sh 22/22 SAME (work/logs/regress_6s.log).
- Rebuilt with the 6r flow: cv38_198F19 (7331496e, was 4f47e16f), Z cv38_198Z19 (6be0f5b5, was d723add9), slot 14, simcheck 0 mismatches.
- Board (valid: echo4 a36f70c9 3x518 before and after; fresh log work/logs/6s_198F19_board.txt): cv38_198F19 FAIL 3x0 bytes, cv38_198Z19 FAIL 3x0 bytes. Entry 280 stays unvalidated (fields board, board_6s, note6s). 198 still has no passing row, now also with the working low-row ladder (column-38 ladder at row 19 itself not separately proven by a pure-ladder test with these rbfs).

6t. Column 36 row 21 fixed: one extra byte at each lane boundary from lane 3 up (2026-12-16; old tools/rlabel.py in work/bak6t; new tool tools/rh/ddmin6t.py; logs work/logs/6t_*.txt).
- Board bisect of cv36y_9R21 (Quartus-routed passing version against our failing one): 209 -> 111 -> 100 bits, echo4 baseline around every round. The remaining bits paired up as "one byte off", all in the lower part of the row-21 LABs.
- Cause: relbyte() wrapped LAB-relative bytes with a fixed period of 295. In fuzz/lab_grid.json the row steps 21->20, 17->16, 13->12, 8->7 and 4->3 are 71 bytes (all others 70), so from lane 3 up the next lane starts one byte later. Bits of a LAB that cross such a boundary were emitted one byte off.
- Fix: gap(lane) in tools/rlabel.py (WRAPGAP=0 = old rule). Against Quartus's bitstream of the same placement the wrong bits go LUT 8 -> 0, LIM 5 -> 0, FFUSED 2 -> 0, LEUSED 2 -> 0, LABCLKSEL 3 -> 0; all differing bits 173 -> 131.
- Board (3x518 bytes, echo4 PASS before and after): new version (b05712ea) PASS, old version (741c6454) FAIL. regress_ft.sh 22/22 SAME.
- Entry 198 at row 19 rebuilt with the fix (cv38_198H19): still FAIL. 87, 91, 207 at row 29, where the fix has no effect: still FAIL. All with a passing baseline after each design.

6t part 2. Second fault: select bits of the old joint rules stayed set next to a measured chain code (2026-12-16; tools/update6t.py; old files in work/bak6t; logs work/logs/6t_quartus_board.txt, 6t_fix2_board.txt, regress_6t4.log).
- Lead: qcheck2 of cv38_87H29, 91H29, 207H29 and 198H19 shows that Quartus routes exactly the chain under test for our placement, and Quartus's own bitstreams PASS on the board (3x518). So the hardware path is good and our bits are wrong.
- Cause: tools/blinky_gen.py clears the li_joint select bits of a line that has a measured chain code, but only for rules of one line. Rules shared by two lines were skipped: (13,56) of lines 12+1 stayed set next to (14,56) (entries 87, 91), (13,20) of lines 4+5 next to (15,21) (198, 35:44), (13,16)(14,16) next to (14,17) (35:31). Now such a bit is cleared too, unless the source of the other line alone needs it. LICLR1=1 = old rule.
- Codes of 87, 91 and 198 (row 19, entry 280) reduced to the bits Quartus's passing bitstream has set (bits_before6t = old code). 87 also passes with its old code, so for 87 the rule fix alone is sufficient.
- Board (3x518 bytes, echo4 PASS before and after every design): 87 and 91 at row 29, 198 at row 19, 35:31 at row 30, 35:44 at row 31: all PASS, all FAILed in every earlier test.
- Entry 17 at row 27: the old test put two registers in cell (38,29) slot 0. tools/cv38/build.py now skips that row on the way up with chain 38:196. PASS, Z FAIL.
- Column 36 row 33: only the direct hop (entry 3) reaches it. tools/cv36/build.py handles row 33 (in by the up link, out by the down link). PASS. The plain Z build is byte-identical to R there (li_struct fallback), so it is not a control; PNR_ZSKIP now also covers direct vertical hops, real controls are being tested.
- Still FAIL: 207 (Quartus's version passes, so it is our bits; replacing the LAB bits of row 29, 30 or 31 alone does not fix it).
- Counts (entries / validated / board PASS): col_vert_35 54/52/52 -> 54/54/54, col_vert_38 281/255/203 -> 281/259/207, others unchanged. regress_ft.sh 22/22 SAME.
- Entry 198 at rows 27 (entry 276) and 31 (entry 277) with the same three core bits: PASS 3x518 each (cv38_198L27, cv38_198L31; work/logs/6t_198_board.txt). 198 now passes at rows 19, 27 and 31. col_vert_38 entries/validated/board PASS: 281/261/209. regress_ft.sh 22/22 SAME (regress_6t5.log).
- 207: other register slots (6, 20) and Quartus's bits of row 32 or of rows 31+32 do not fix it either (work/logs/6t_207_board.txt).
- Direct vertical hops, real controls (PNR_ZSKIP: no code at all for the hop under test; work/logs/6t_direct_board.txt): 34:15 row 31, 36:3 rows 31 and 33, 37:24 row 31, 41:0 row 32, 38:0 and 38:59 (row-29 ladder) all PASS with the code and FAIL without it.

6t part 3. Entry 207 fixed; entries that could not be built (2026-12-16; logs work/logs/6t_207_ddmin*.txt, 6t_207_bits.txt, 6t_207_board.txt, 6t_regress_part3.txt).
- 207: delta debugging between our failing and Quartus's passing bitstream ends at one bit, (1877,109,0) = (19,-118) seen from row 29. The pin table gpioin2 sets it: the table was measured with all LEDs routed and brings the route of an LED this design does not use. The bit selects source buffer 12 (entry 186) on C4 I16 next to our buffer 14, so two sources drive one wire.
- Rule: blinky_gen.py lists the select bits of the other sources of every wire chain in use (entries with the same wires and line, another buffer); emit.py leaves those out of the pin table (WIREOFF0=1: old behaviour).
- Board: 207 at row 29 PASS 3x518 with the three core bits (slots 14 and 6) and with its old 8 bits; Z control FAIL. The rebuilt file differs from the failing one in exactly that bit.
- "no routable placement found" for 18 untested column-38 entries was our placer, not the device: a chain code repeats every 4 rows, so the code under test also links another row pair of the test ladder, and the cost function then rejected the normal direct link there. pnr.py now accepts the direct link.
- Test layouts (tools/cv38/build.py): entries whose source register is in slot 0 of row 30 or 31 step over that row with chain 38:48 or 38:152. 76, 83, 143, 187 use line 5, which input pin D11 uses at row 32: build them at row 28. 202 needs the output pin's cell at row 32: build it at row 27.
- All 18 build now, with Z controls; board results not included here.
- col_vert_38 entries/validated/board PASS: 281/262/212. regress_ft.sh 22/22 SAME.

6t part 4. Board results for the column-38 entries that could not be built before (2026-12-16; tools/update6t.py; logs work/logs/6t_n38_board.txt, 6t_low_board.txt, 6t_regress_part4.txt).
- PASS 3x518 with a failing Z control, echo baseline PASS before and after each design: 53, 68, 76, 83, 84, 85, 92, 99, 103, 107, 108, 143, 187, 202, 204, 242 (16 of 16). 76, 83, 143, 187 were tested at row 28 and 202 at row 27, not at the row where the code was measured (same row phase).
- 111 and 113 hold no bits (the code differs per row), so they cannot pass; marked superseded. Their chains work with the row-specific entries: 111 at rows 23, 25, 27, 29; 113 at rows 25, 27, 29 and now 23 (new entry 281, forced_iso code, PASS, Z FAIL).
- Open: forced_iso codes of 111 at rows 21 and 19 and of 113 at rows 21 and 19 FAIL (0 bytes). Not added to the table.
- col_vert_38 entries/validated/board PASS: 282/279/229. Unvalidated: 111, 113, 198 (198 has row-specific entries too). regress_ft.sh 22/22 SAME.

6t part 5. 111 and 113: one code for all rows (2026-12-16; tools/cv38/qfix.py; logs work/logs/6t_low_bits2.txt, 6t_core_board.txt, 6t_regress_part5.txt).
- Quartus routes the failing row-21 and row-19 designs over exactly the same chain, but has several code bits one position away from ours: forced_iso converts positions to row-relative ones without the irregular gap between rows 20 and 21. That is also why 6l found "no common bit" between rows.
- qfix.py moves or drops code bits by comparing with Quartus's bitstream of the same placement. All four codes end at the same four bits per chain (plus one chance neighbour, (-17,-4), at row 21), and these four are in every row-specific code that passed:
  111: (-19,63)(-17,62)(-16,-147)(-15,-148); 113: (-18,67)(-17,67)(-16,-214)(-15,-214).
- Board: these four bits PASS 3x518 at rows 19, 21, 23, 25, 27 and 29 for both chains, Z controls at row 29 FAIL. Entries 111 and 113 carry the code for all rows; the eight row-specific entries (271-275, 278, 279, 281) are superseded (validated = false, board results kept).
- col_vert_38 entries/validated/board PASS: 282/273/231 (validated went down only because of the eight superseded entries). regress_ft.sh 22/22 SAME.
- To check: other codes measured across the gap between rows 20 and 21.

6t part 6. Off-by-one search, the 48 untested column-38 codes, code 31 (2026-12-16; logs work/logs/6t_part6_board.txt, 6t_31u_board.txt, 6t_31uz_board.txt, 6t_31_ddmin.txt, 6t_regress_part6.txt).
- Cause of the off-by-one: wire_harvest.LIN, the linear bit position used to make codes row-relative, left out the irregular gap between rows 20 and 21. Fixed: LIN = l*295 + (295-b) - max(0, l-2); checked on 34,849 positions (old rule wrong at 18,700, new at 0).
- Search of all 598 column codes: 110, 111, 113, 119 have a bit that crosses the gap (110 and 119 PASS on the board, 111 and 113 fixed in part 5); only 115 and 117 had lost bits. None of the 175 row_horiz codes crosses it.
- 115 and 117 lacked their two C4 driver bits. 115 = (13,4)(14,5)(19,212)(22,213): PASS at rows 23, 25, 29, 31, Z29 FAIL. 117 = (-18,62)(-17,62)(-16,-217)(-15,-218): PASS at rows 22, 26, Z26 FAIL. The old codes FAIL.
- 45 other codes that had never been on the board PASS 3x518 unchanged (one row each, see the table; no Z controls for these).
- 31 FAILed at row 27 although its bits are right. Bit search on the board against Quartus's bitstream of the same placement (275 differing bits) ends at one bit: frame 1878, byte 200, bit 1 = (20,-54), between the code's own (19,-54) and (22,-54). The gpioin2 pin table sets it for an unused pin's route. Same kind of fault as 207. New optional field "off" in a code: bits the pin tables must not set (blinky_gen.py -> wireoff -> emit.py). Set for 29, 30, 31 (same wires). 31 PASS at row 27, Z FAIL.
- Row 31: the first tests of 31 there FAILed, and so did Quartus's bitstream of the same placement. The test design was at fault: with the source in row 32 the input pin D11 went straight into the source register's slot. With D11 through its proven slot first (build.py PRE32=1) 31 PASSes at row 31, Z FAIL (6t_31n_board.txt).
- col_vert_38 entries/validated/board PASS: 282/273/281. 25 and 56 are for row 27 only (PASS); row 31 has its own codes, 256 and 257 (PASS 2026-12-09). regress_ft.sh 22/22 SAME.

6t part 7. A 99-LE design placed, routed and running without Quartus; core codes; SAT placement (2026-12-16; logs 6t_core_board2.txt, 6t_core_board3.txt, 6t_regress_part7.txt).
- Design: examples/de0nano_talker_openflow.v (sends "OPEN FLOW nn" at 9600 baud, 99 LEs, 8 LABs of column 38, rows 25..32). Board: 111 lines in 60 s, no wrong character, no gap in the count. Largest UART design before: echo4, 39 LEs, hand-placed.
- Command: PNR_SATPLACE=1 PNR_ROWS_ONLY=1 PNR_CORE=1 PNR_REPAIR=240 PNR_BADCHK=1 PNR_CHAIN_SHUFFLE=1 PNR_ITERS=60000 python3 tools/pnr/auto.py examples/de0nano_talker_openflow.v talker_open --labs 38,32:38,31:38,30:38,29:38,28:38,27:38,26:38,25:38,24 --pins tools/cv38/hop.pins --bundle gpioin2 --validated --seed 11
- Core codes (tools/cv38/core_codes.py, field "core"; option PNR_CORE). The long codes measured at one row also hold bits of the measuring design (its other wires at that row). Alone on the board they do no harm, in a real design they switch on other wires, also at their own row. The real code is 3-4 bits:
  driver pair = base(LE buffer, C4) + 70 positions per row between source and destination (fits all codes, 0 outliers) and line bits that depend on C4 and line, at about 4 positions per line. 175 cores; 9 long codes have none and are not used with PNR_CORE.
- Board: 15 of 16 cores PASS at rows where the chain was never measured. 101 FAILed: a real bit equal to a measuring-design bit had been removed. Rule corrected (every bit at the line's own position is real): 10 codes changed. The same fault in 114 gave a talker with bit 1 of every character stuck at 0.
- SAT placement (pnr.py sat_place_route, sat_repair; PNR_SATPLACE): the annealer only picks the LAB of each LE; slots, ports, buffers, lines and chains are solved together with yices-sat. Places echo4 automatically at the first try.
- The old limit "cost >= 300" rejected every placement with 15 or more legal LAB crossings (PNR_BADCHK judges by real violations).
- PNR_ROWS_ONLY: without it codes were used at rows where they do not apply (38:99 at row 29 gives positions outside the frame).
- Other columns (tools/cv38/universal.py, core_other.py): the driver pair of column 38 is found in the raw codes of columns 34, 35, 36, 39 and 41 in all 232 cases that can be compared (column 37: 4 frames further, 3 cases). The line bits sit at the same position, but which of the frames 13/14/15 carries them differs per column. 210 cores for these five columns. Board (6t_core_board4.txt): 22 of 22 PASS: column 36 at 11 rows never measured, columns 34 (6) and 35 (5) at their own rows with the short code.

### 6u. Codes for the whole chip from one finished Quartus design (2026-12-16)
- `quartus_cdb top --back_annotate=routing` writes the route of every net (top.rcf) of an already compiled design in 4 s. With top.rbf that gives thousands of (wire, source, bits) examples at once, in all columns and rows (tools/bulk_learn.py reads the route file incl. its labels/branch points, bulk_mux.py finds the multiplexer bits: bits that are 0 where the wire is unused).
- LOCAL_INTERCONNECT 0..37: 6 bits each at frames 13..15 (lines 0-14) or -19..-17 (15-29), 8 bits at frames -16..-13 (30-37), two neighbouring bit positions per line. C4 0..11: 8 bits at frames 19..22 of the LAB one row below the wire's coordinate; C4 12..23: same frames, LAB four rows above it.
- Learned from the 68020 design, predicted in the independent 68010 design (tools/bulk_predict.py, work/logs/bulk_predict1.txt): local lines 17,116 right / 50 wrong, C4 9,277 right / 182 wrong; not seen in training: 8,141 and 6,116. The codes depend on the column.
- Open: R4 multiplexers (bits found at two places per wire, position seems to change with the column), R24/C16, the wrong cases, and a board test of codes taken only from this table.
- **Solved the same evening (R4 and the periodicity), tools/bulk_predict.py, work/logs/bulk_predict5.txt:** R4 0..16: 6 bits at frames -19..-17 of the LAB at the wire's own coordinate; R4 17..33: frames 13..15 of the LAB three columns to the right. Which of the 17 positions belongs to which R4 number depends on (column + row) mod 4 (fuzz/r4_mux_slots.json). The C4 muxes are best counted from the LAB on the right (frames -16..-13), because columns 16 and 38 are 4 frames wider.
- The codes repeat: R4 and C4 with (column + row) mod 4, local lines with column mod 8 and row mod 4. With that, learning from the 68020 and microsparc designs and predicting the 68010 design gives: local lines 23,189 right / 5 wrong / 2,113 not seen; C4 16,475 / 43 / 578; R4 17,504 / 37 / 531. Together 57,168 right, 85 wrong.
- Still open: R24 and C16 muxes, the LAB control lines, the 85 wrong cases (many at the chip edges, row 0/1), board test of codes taken only from this table.

### 6v. Edge names, finer keys, more training, R24/C16 muxes and a board test of table-only codes (2026-12-17)
- **Wires cut by the chip edge or the JTAG block (columns 1-8, rows 18-21, no LABs) carry renumbered names.** tools/bulk_predict.py `canon()` maps them to the normal name: C4 at row 0, index i -> 12 + i//4, driver row from BOT[x%4][i%4]; C4 at x<=8 row 21 (i<24) and row 17 (12<=i<36) by H21/H17; R4 at x=0 with i>=68 -> 17 + (i-68)//4 by LEFT[y%4][i%4], same at x=9 rows 18-21 by LEFT9; R24 at x=0 and C16 at row 0 learned from the data (`learn_clip`). C4 whose driver lies inside the JTAG block (repeaters) are left out; their bits are not known. 0 mismatches for all of these in the training data.
- **Keys:** local lines (x%8, y%4); R4 (x%4, y%4) then (x+y)%4; C4 (x%8, y%4), (x%4, y%4), (x+y)%4. Long wires need the column itself (M9K/DSP columns break the period): (x, y%4), (x%16, y%4), (x%8, y%4), (x%2, y%2). `lookup()` takes the finest key that was seen.
- **R24 mux** (one driver per LAB, direction R if (x%2==0)==(y%4<2), else L; driver column x for R, x+24 for L): frame -23, one of 16 positions [-2,2,6,10,14,18,22,26,39,43,47,51,55,59,63,67], plus bit 30 of one of frames -22/-21/-20. **C16 mux:** index 0 is driven from row y-1, index 1 from row y+16; frame 12, one of 16 positions [1,5,9,...,29,36,40,...,64], plus bit 35 of one of frames 13-15. In the sparse register-chain designs no other bit in frames -30..+29 follows R24 use.
- **More training:** finished designs refitted with other seeds on copies (tools/bulk_refit.sh: copies db/qsf/sources, quartus_fit/asm, `quartus_cdb --back_annotate=routing`, deletes the db copy; originals untouched): microsparc ms_s2..s9, 68020 m20_s2..s7, plus msb (microsparc backup build) and fcz (fpgacapZero DE0 example). 20 training designs; m10 and m10b never in training.
- **Result on the 68010 design m10** (work/logs/6v_final.txt): before (6u) 57,168 right / 85 wrong / 3,222 not seen (local lines, C4, R4 only). Now 62,256 right / 21 wrong / 109 not seen with R24 and C16 added as destinations: local lines 25,255/0/52, C4 17,373/1/29, R4 18,294/0/20, R24 659/12/1, C16 675/8/7. Second test design m10b: 65,915 / 35 / 150.
- **What is still wrong** (work/logs/6v_final_wrong.txt): 12 R24 (mostly R4->R24 near column 38 and at x=0; the training codes there carry extra frame -23 bits 6/51/63 in some designs, so another mux still overlaps the R24 area there); 8 C16 at row 0 (renamed names seen only 1-2 times); 1 C4 at x=52 (right edge) where the training codes themselves conflict 29:4.
- **Board test (D20), tools/bulk_board.py:** Quartus places a 22-register chain (one register per far-apart LAB, rx -> chain -> tx at the 115200 echo pins); every hop is rerouted over wires the design does not use, with each mux code taken only from the table (finest key, one code only, seen >= 2 times), old muxes cleared (check: no 1-bit cleared outside the old paths, no new bit inside a mux still in use). SRAM config, DE0 + the DE0 FT232, echo baseline before and after each file (work/aux/retest_guard2.sh), logs work/logs/6v_board1..9.txt.
  - chain 1: 19 hops, 113 codes (R4 56, C4 38, local 19): PASS; Quartus original PASS; Z controls (first code of hop 2, 9, 15 dropped): 3/3 FAIL.
  - chain 2: full file FAIL; hops 10-20 (51 codes) PASS, hops 1-9 FAIL; one by one: hops 1,2,3,4,6,7,9 PASS, hop 8 FAIL. Hop 8 contained a code seen only twice (C4(25,23,8) <- C4(25,18,17), across the row 21/22 step); with codes seen >= 3 times it routes differently and PASSes. Which code of the old hop 8 is wrong is not pinned down.
  - Together 224 distinct table-only codes PASS on the board (R4 101, C4 81, local 39, C16 3); 217 of them in columns never board-tested before (all earlier board tests were in columns 34-41); rows 2-32.
  - **C16 PASS:** C16(15,15,0) from C4 alone PASS, same with the C16 code dropped FAIL; chain 3 hop 20 with C16(23,13,1) and C16(27,2,1) PASS.
  - **R24 FAIL:** every file with an R24 fails: chain 2 hop 11 alone (one R24, finest key), chain 3 hop 9 alone, chain 3 (17 hops, coarse keys allowed) and all four of its quarters. The R24 codes agree with Quartus (659/671 right), and nothing else in the bitstream follows R24 use, so what is still missing is in how an R24 is driven or tapped (the R4/C4/C16 codes that read an R24, or the R24 driver position). Not resolved after the D22 time box; R24 codes must not be used for routing yet.
- Tools: tools/bulk_predict.py (canon, key ladder, R24/C16 places; the 6u `key`/`group` stay for work/bulk/all.json and tools/bulk_vs_board.py), tools/bulk_board.py (new), tools/bulk_refit.sh (new), designs work/bulk_board/chain{,2,3}. regress_ft.sh: 22 SAME (work/logs/6v_regress.txt).

## 6w. R24 long wires: first hand-routed R24 hop board-PASS (2026-12-17, 15:55-16:35)

- 16:0x Driver side confirmed: in Quartus chain3, clearing only the 2 set bits of its R24(31,26,0) ((-23,59),(-20,30) at place (31,26)) -> FAIL; unmodified -> PASS (work/d24/zq.py, d24_q / d24_q0). The 6v R24 driver model (frame -23 x 16 positions + bit 30 of frame -22/-21/-20) is right.
- 16:10 Why the 6v R24 reroutes failed: not the R24 bits. Quartus itself is a legality oracle: write the new path into a copy of the project's top.rcf and run quartus_fit; "Error on line number N in Routing Constraints File" names the first illegal link (lines N-1 -> N). For the failing c3h9 route the illegal link was C16(19,7,0) -> R4(16,14,24); forcing all 17 b6v_c3 routes: every net had an illegal link (C16 taps, C4 -> R24, R24 -> C16/R4 taps, some C4/R4 links).
  Cause: the table keys fold x and y (x%8..16, y%4), but long-wire links (C16, R24 taps) are not periodic near the array edges and the hard columns (13, 22, 33, 42), so a key that is unique in training still maps to a link that does not exist at another position.
  (NB: in NAME_paths.json, entry[1] = Quartus path, entry[2] = new path with codes.)
- Direction rule check: 1050 R24 positions in the 16 training designs, majority direction from driver dx agrees with r24dir at all of them.
- 16:17 tools/bulk_board.py, two opt-in env flags (default behaviour unchanged): BAN=file (links "T,x,y,i T,x,y,i" to skip), EXACT=1 (R24/C16 links only as exact name pairs seen in training; too strict for chain3, finds no paths). work/d24/loop.sh NAME ROUNDS: route chain3 -> force all new routes into Quartus (work/d24/qforce_all.py) -> append illegal links to work/d24/ban_NAME.txt -> repeat. d24_c3b: round 1 banned C16(19,7,0)->R4(16,14,24), round 2 legal.
- 16:25 Board (UART = FT232R by-id; ttyUSB0 is now the ESP32-C3), 3 runs each:
  | design | content | result |
  |---|---|---|
  | t6_echo | baseline | PASS |
  | d24_c3b | chain3, r[9] rerouted: C4(44,11,9) R4(41,13,33) R24(19,13,0) C4(18,14,3) R4(15,16,20) C4(16,12,14) LI(17,14,33) | PASS |
  | d24_c3bZ | d24_c3b with R24(19,13,0) driver bits (-23,55),(-20,30) at place (43,13) cleared | FAIL (received 0) |
  | t6_echo | baseline | PASS |
  First table-coded R24 hop on the board; the Z-control shows the R24 carries the signal (L-type R24, driver column x+24 = 43).
- regress_ft.sh: 22 SAME (work/logs/6w_regress.txt).
- Open: the reader-side taps (C4/R4/C16 <- R24) still need a per-position model instead of folded keys; the Quartus check makes that safe to collect (bans = negative training data). Next: loop.sh on all chain3 hops with default LEVELS, board-test the legal set.
- Files: tools/bulk_board.py (BAN, EXACT), work/d24/{zq.py, probe.py, unexpl.py, r24dir.py, qforce.sh, qforce_all.py, loop.sh, ban_d24_c3b.txt}, rbf work/d24_c3b_open.rbf, work/d24_c3bZ_open.rbf.

## 6x. Full chain3 legal reroute board-PASS; second R24 mux block (2026-12-17, 16:34-18:25)

- 16:34-17:35 loop.sh (route -> Quartus forced-route check -> ban) on all chain3 hops, default LEVELS, MAXLEN 7: 15 rounds, 178 bans, converges about 1 net per round (only r[9] legal at the end). Ban breakdown: 103 on links INTO a long wire (R4->R24 40, C4->R24 24, R4->C16 25, C4->C16 14), 33 out of a long wire, 40 C4->R4, 2 C4->C4.
- 17:36 Per-position model, work/d24/linkmodel.py. A link touching R24/C16 is legal if its key (src type,idx, dst type,idx, dx, dy, dst x, dst y%4) occurs in a training route. Built from the 16 training designs only, with no bans:
  | key | banned long-wire links still accepted | held-out training links covered |
  |---|---|---|
  | rel (dx,dy only) | 136/136 | 94% |
  | rel + dst x | 22/136 | 78% |
  | rel + dst y%4 | 83/136 | 93% |
  | **rel + dst x + y%4** | **0/136** | 76% |
  | rel + dst x + y | 0/136 | 51% |
  So long-wire links depend on the absolute column (not periodic); the y%4 period holds. tools/bulk_board.py POSKEY=1 applies this key.
- 17:40 POSKEY + 179 bans + MAXLEN 10 (loop.sh ML=10): 19 nets rerouted, illegal 9 -> 5 -> 2 -> 1 -> 1 -> 1 over 6 rounds (remaining non-long bans: C4->R4 / C4->C4). r[13] still illegal (C4(43,4,3) -> C4(43,9,1)), left out. 17-net set d24_c3L: Quartus forced fit 0 illegal, routes kept verbatim.
- 18:05 Board d24_c3L: FAIL. Quartus's own assembly of the same forced routes (work/d24/q_c3T -> d24_c3T): PASS. work/d24/bitdiff.py: all bits inside the new paths' mux regions equal Quartus's; 22 bits differ elsewhere. Board bisection (copy Quartus's values for 6 frame groups; all-but-one, work/logs/6x_bisect.txt): only group 4 (frames 1831-1837 = column 38, rows 4 and 27) matters.
- Finding: the **R24 mux has a second block, frame -27 at the 16 R24P positions + bit 30 of frames -26/-25/-24**, for inputs from long wires:
  - old r[0] chained R24(14,4) -> R24(38,4); its code (-27,43),(-24,30) was outside the 6v region, so it was never cleared;
  - new C16(37,14) -> R24(14,27) (L-type, driver column 38) needs (-27,14),(-25,30) besides the 6v code;
  - a freed R24 gets (-22,30),(-21,30) from Quartus.
  bulk_predict.place: R24W=1 adds the block (env-gated; relearning with it changes table uniqueness and therefore the paths, so it is not yet the default).
- 18:21 Board (3 runs each, work/logs/6x_board2.txt): d24_c3G = d24_c3L + the 6 column-38 bits of the second R24 block.
  | design | change | result |
  |---|---|---|
  | t6_echo | baseline | PASS |
  | d24_c3G | 17 of 21 chain3 hops rerouted (16 use an R24, 11 a C16) | **PASS** |
  | d24_c3GZ1 | R24(23,6,0) code dropped (r[0]) | FAIL |
  | d24_c3GZ2 | C16(23,7,0) code dropped (r[6]) | FAIL |
  | d24_c3GZ3 | C4(45,6,16) code dropped (r[12]) | FAIL |
  | d24_c3GZ4 | R4(46,19,32) code dropped (r[19]) | FAIL |
  | t6_echo | baseline | PASS |
- Newly board-confirmed (new links of the 17 paths, not on the old Quartus routes): 145 links, 127 distinct codes: C4 42/39, R4 54/48, R24 20/16, C16 12/9, LOCAL_INTERCONNECT 17/15 (links/codes).
- regress_ft.sh: 22 SAME (work/logs/6x_regress.txt).
- Not done: chain2 (no time). Open: make R24W the default and refit the table (paths change); per-position key for C4->R4 (40 bans); r[13].
- Files: tools/bulk_board.py (POSKEY), tools/bulk_predict.py (R24W), work/d24/{linkmodel.py, bitdiff.py, loop.sh (LV, SRC, ML env), ban_d24_c3a.txt, ban_d24_c3m.txt}, rbf work/d24_c3{L,T,G}_open.rbf, work/d24_c3GZ{1..4}_open.rbf, work/d24_fx*_open.rbf.

## 6y. Short-link position model, r[13], wide R24 block default, chain2 (2026-12-18, 09:14-09:56)

- 09:14 C4->R4 per-position model (work/d24/linkmodel2.py, LINK="C4|R4"; 197 bans total in work/d24/ban_all.txt, 55 of them C4->R4). Trained on the 16 designs, held out by design:
  | key | C4->R4 bans accepted | held-out covered |
  |---|---|---|
  | rel | 55/55 | 99% |
  | rel + x | 10/55 | 86% |
  | rel + y%4 | 7/55 | 99% |
  | **rel + x%4 + y%4** | **0/55** | **99%** |
  | rel + x + y%4 | 0/55 | 83% |
  Long-wire links need the exact column (x%4 leaves 29/136 long bans accepted); short links only need x%4, y%4. All link types with the mixed key: 0/197 bans accepted. tools/bulk_board.py POSKEY=2 = exact-x key for R24/C16 links, (x%4, y%4) key for all others.
- 09:17 chain3, POSKEY=2, 197 bans, MAXLEN 10: 16 nets, **0 illegal in round 1**.
- 09:2x the DE0 FT232 stalled (USB -32 on every control request; t6_echo baseline also rc1). Replugged and re-attached by hand at 09:35 (now ttyUSB0 under the same by-id path).
- R24W default (bulk_predict): now on by default (R24W=0 disables), but frame -27 removed from the learning region. Training codes there are noisy, varying per design for the same link (other config in frame -27?). Learning region = 6v block + bit 30 of frames -26/-25/-24. R24W=27 adds frame -27 back. bulk_board also strips second-block bits from codes whose source is not R24/C16, and when an old R24 fed by R24/C16 is freed it clears the old R24's frame -27 bits at the 16 R24P positions (the 6x board case).
- r[13]: no path at MAXLEN 10; a path at MAXLEN 12 when routed alone. bulk_board FIRST=13 (route listed hops first) + MAXLEN 12 -> chain3 **19/21 hops** (r[2], r[7]: no path), round 1 **0 illegal**.
- chain2 loop (SRC=work/bulk_board/chain2): 21/21 nets, illegal 2 in round 1, 0 in round 2.
- Quartus forced-route assembly + work/d24/bitdiff.py: all bits inside the new paths' mux regions equal Quartus's for chain3 (d26f, 19 nets) and chain2 (d26c2, 21 nets). Outside the paths: 22 / 7 bits.
- Board (3 runs each; work/logs/6y_board_c2.txt, 6y_board_c3.txt, 6y_board_c3b.txt):
  | design | content | result |
  |---|---|---|
  | t6_echo (each batch, before + after) | baseline | PASS |
  | d26c2 | chain2, 21/21 hops ours | **PASS** |
  | d26c2T | Quartus assembly of the same routes | PASS |
  | d26c2Z1-Z4 | one code dropped: R24(20,28) / C16(15,15) / C4(43,29,2) / R4(16,28,0) | FAIL x4 |
  | d26f | chain3, 19/21 hops ours | FAIL |
  | d26eT | Quartus assembly of the same routes | PASS |
  | d26fA | d26f + (-27,14) at column 38 row 27 (C16(37,14) -> R24(14,27)) | **PASS** |
  | d26fI | d26f + freed-R24 idle pattern (-22,30),(-21,30) only | FAIL |
  | d26fG | d26f + both | **PASS** |
  | d26fGZ1-Z4 | one code dropped: R24(20,18) (r[13]) / C16(23,7) / C4(43,11,4) / R4(46,19,32) | FAIL x4 |
  So the idle pattern is not needed. The frame -27 bit IS part of the C16 -> R24 code, but training cannot learn it (noisy) -> open item for D28: model frame -27 for long-wire sources by position.
- regress_ft.sh: 22 SAME (work/logs/6y_regress.txt).
- Files: tools/bulk_board.py (POSKEY=2, FIRST, second-block strip / old-R24 clear), tools/bulk_predict.py (R24W default, R24W=27), work/d24/linkmodel2.py, loop.sh (ML), ban_all/ban_d26*.txt; rbf work/d26c2*, d26f*, d26eT, d26fA/I/G*.

## 6z. D28 per-position link models for all wire types; D27 whole-design route of echo4 (2026-12-18, 16:27-16:47)

- D28 (work/d24/d28_eval.py, log work/logs/6z_d28_eval.txt). Training: 22 large Quartus designs (work/d24/train_all.txt = the 16 of 6v + bulk/m20_s2..s7; the ~8900 other routing files are tiny probes, not used). For every (src type -> dst type) pair and key, recall = leave-one-design-out held-out links covered; bans = known Quartus-illegal links still accepted (work/d24/ban_all.txt, 197). Selected rows (recall % / bans accepted):
  | pair | n | bans | rel | rel+y4 | rel+x4y4 | rel+x8y4 | rel+x,y4 |
  |---|---|---|---|---|---|---|---|
  | C4->LI | 187413 | 0 | 99.8 | 99.7 | 99.4 | 99.2 | 94.6 |
  | R4->LI | 177233 | 0 | 99.9 | 99.6 | 99.2 | 99.1 | 95.0 |
  | R4->C4 | 107245 | 0 | 99.2 | 98.9 | 98.7 | 98.0 | 85.0 |
  | C4->R4 | 106652 | 55 | 99.2/55 | 99.1/8 | **99.0/0** | 98.6/0 | 89.9/0 |
  | LE_BUFFER->R4 / ->C4 / ->LI | 77614 / 72930 / 40045 | 0 | 99.7 / 99.7 / 100 | | 99.7 / 99.5 / 100 | | |
  | R4->R4 | 76389 | 0 | 99.7 | 99.7 | 99.6 | 99.6 | 96.3 |
  | C4->C4 | 47708 | 6 | 99.6/6 | **99.6/0** | 99.1/0 | 98.2/0 | 90.8/0 |
  | R24->C4 | 9610 | 14 | 97.6/14 | 96.5/13 | 96.4/3 | **96.4/0** | 89.4/0 |
  | C16->R4 | 7744 | 6 | 98.3/6 | 98.1/5 | 97.9/4 | **97.9/0** | 84.8/0 |
  | R24->R4 | 5706 | 2 | 96.8/2 | 96.4/1 | 96.3/1 | **96.3/0** | 84.6/0 |
  | R4->R24 | 5042 | 40 | 97.8/40 | 97.5/24 | 97.5/7 | **97.5/0** | 93.5/0 |
  | C16->C4 | 4560 | 7 | 96.5/7 | 96.4/7 | 96.0/5 | **95.9/0** | 74.7/0 |
  | R4->C16 | 3962 | 25 | 95.8/25 | 95.8/9 | 95.8/3 | **95.8/0** | 86.8/0 |
  | R24->C16 | 2264 | 4 | 91.1/4 | 90.6/4 | **90.5/0** | 90.3/0 | 78.7/0 |
  | C16->R24 | 1852 | 0 | 92.7 | 92.7 | 92.6 | 92.4 | 79.6 |
  | C4->R24 | 1667 | 24 | 96.0/24 | 95.7/12 | 95.7/4 | **95.6/0** | 92.0/0 |
  | C4->C16 | 1539 | 14 | 95.9/14 | 95.8/9 | 95.5/2 | **95.4/0** | 81.1/0 |
  | LI->LAB_CONTROL_MUX | 16334 | 0 | 100 | 100 | 100 | 99.5 | 69.9 |
  | LAB_CLK->BLK_CLK_BUF | 14609 | 0 | 100 | 99.7 | 98.9 | 98.9 | 98.8 |
  | SCLK_TO_ROWCLK_BUF->LAB_CLK | 2517 | 0 | 89.5 | 88.6 | 88.3 | 88.3 | 88.3 |
  | GLOBAL_CLK_V->SCLK_TO_ROWCLK_BUF | 1691 | 0 | 87.8 | 86.9 | 85.6 | 85.6 | 85.6 |
  | M4K_BUFFER->R4 / DSP_BUFFER->R4 | 2456 / 1383 | 0 | 96.8 / 95.3 | 91.4 / 82.1 | 90.8 / 79.5 | | |
  Result: the long-wire links repeat with period 8 in x (rel+x8y4 rejects all known bans, 90-97% recall; the exact-x key of 6x only reached 76%); short links repeat with period 4 (x4y4; C4->C4 only y4). Clock-tree links: 86-100% with any key (few samples, no bans). Choice per pair written to work/d24/d28_keys.json (ban-free key with highest recall; x4y4 for pairs without bans). tools/bulk_board.py POSKEY=3 uses it (training for the filter = the 22 designs). Not covered: the R24 frame -27 code bit for long-wire sources (6y open item; it is a code, not a link legality question).
- D27 (echo4 = the Quartus project work/echo4_q of the t6_echo design; Quartus placement, clock and I/O routing kept):
  - work/d24/rcf_conns.py: splits each rcf net into connections (fanout trees via label/branch_point) and writes them back as trees (shared prefixes once, branch_point + labels; reproduces Quartus's own blocks). A first version that listed the source again per connection was rejected by Quartus at each segment start.
  - tools/bulk_board.py CONNS=1: every connection LE_BUFFER -> {R4,C4,R24,C16} -> a LAB's LOCAL_INTERCONNECT is a routing task (echo4: 12 of 135 connections; the rest are 55 LOCAL_LINE, 38 clock, 9 to output pins via BLOCK_INPUT_MUX, 1 input pin, 16 empty/direct). Connections of one net that end on the same LI line share one route (Quartus: "multiple usages of a single routing resource" otherwise; this produced 8 bogus bans before the fix) -> 5 routes. Wires of kept connections are never cleared. work/d24/qforce_conns.py, work/d24/banlines.py (ban = previous node of the same segment; loop.sh uses it and stops if the router fails).
  - 16:45 loop (QF=qforce_conns CONNS=1 POSKEY=3 ML=12): round 1 **5/5 routes, 0 illegal**.
    r14#0 C4(37,28,23) R4(38,29,15) C4(38,30,11) LI(38,32,14); r19#0 R4(39,32,7) C4(40,28,17) R4(37,31,25) LI(38,31,8); r23#2 C4(38,27,12) R4(39,30,14) C4(38,31,10) LI(38,32,11); r36#0 R4(39,32,11) C4(41,28,19) R4(38,29,26) C4(40,30,7) R4(37,31,20) LI(38,31,2); r37#1 R4(35,32,23) C4(37,28,16) R4(34,31,33) R4(37,31,11) LI(38,31,11).
  - Quartus assembly of the same forced routes (work/d24/qa_d27 -> work/d27T_open.rbf) vs ours (work/d27_open.rbf): **3 differing bits, none in a path mux region** ((1210,3,7) also differs in every earlier design that passed; (2306/2309,295,0)).
  - Z-controls built (one code dropped each): d27Z1 C4(37,28,23) in r14, d27Z2 R4(37,31,25) in r19, d27Z3 LI(38,32,11) in r23, d27Z4 R4(34,31,33) in r37. No R24/C16 in this design (all in the 4-LAB corner around x37-41, y27-32).
  - 16:50-16:54 Board (3 runs each, work/logs/6z_board.txt): t6_echo PASS (before + after); d27Q (Quartus echo4) PASS; **d27 (all 12 inter-LAB connections routed and written by us) PASS**; d27T (Quartus assembly of our routes) PASS; d27Z1 (C4) FAIL (566 received, 11 bad blocks), d27Z2 (R4) FAIL, d27Z3 (LI) FAIL, d27Z4 (R4) FAIL (518 received, 2 bad blocks each: the echo runs but data bits are wrong). The batch log cut lines at 90 characters (only runs 1-2 visible), so d27 and d27Z2 were rerun untruncated at 16:55: d27 PASS 3/3, d27Z2 FAIL 3/3 (work/logs/6z_board_full.txt). Gate met.
- regress_ft.sh: 22 SAME (work/logs/6z_regress.txt).
- Files: tools/bulk_board.py (CONNS, POSKEY=3, R0), work/d24/{d28_eval.py, d28_keys.json, d28_eval.json, train_all.txt, rcf_conns.py, qforce_conns.py, banlines.py, loop.sh}, work/d27/q (echo4_q copy + rcf), rbf work/d27{,T,Q,Z1..Z4}_open.rbf.

## 6z2. D27b: whole design with R24/C16 long wires routed by us, board PASS (2026-12-18, 17:02-17:16)

- Design: echo4 with its 3 LABs moved far apart by location assignments (work/d27b/q, copy of work/echo4_q; top.qsf + extra.qsf: X37_Y32 -> X10_Y6, X38_Y31 -> X46_Y8, X38_Y32 -> X20_Y24; pins, clock and I/O as before; Quartus fit). Quartus routing then uses 16 R24, 16 C16, 39 R4, 35 C4; 16 LE_BUFFER -> LAB LI connections.
  - First try edited only extra.qsf: Quartus kept the old placement (the assignments are in top.qsf too), giving d27's routes again.
  - The re-appended ROUTING_BACK_ANNOTATION lines then ran into the last line (no trailing newline): Quartus could not open the project, and the loop counted "0 illegal" from a fit that never ran. Fixed the qsf, and loop.sh now stops unless the log says "Fitter was successful".
- 17:08 loop (QF=qforce_conns CONNS=1 POSKEY=3 ML=12): round 1 one illegal link, C4(44,2,14) -> C4(44,8,7); round 2 **5/5 routes legal** (16 connections, shared LI lines -> 5 routes):
  r14#0 C4(10,7,11) R4(11,10,11) R4(15,10,9) C4(15,11,7) R4(16,12,2) C16(19,13,0) C4(19,22,12) LI(20,24,33)
  r19#0 C4(20,20,17) R4(21,23,7) R24(25,23,0) C16(46,7,1) R4(43,10,18) C4(45,6,12) LI(46,8,33)
  r23#1 R4(42,8,17) R24(21,8,0) C4(23,9,11) C16(23,13,0) C4(23,22,14) R4(20,24,33) LI(20,24,25)
  r36#0 C4(20,25,9) R4(17,25,28) R24(20,25,0) C16(43,9,1) R4(44,12,6) C4(45,8,16) LI(46,8,20)
  r37#1 R4(21,24,1) R4(24,24,2) R4(28,24,0) C4(28,20,12) C16(28,4,1) R24(29,6,0) C4(45,7,6) LI(46,8,31)
  = 4 R24 and 6 C16 on our routes, including R4->R24, C4->R24, C16->R24, R24->C16, R24->C4, C16->C4, C16->R4.
- Quartus assembly of the same forced routes (work/d24/qa_d27b; routes kept verbatim) vs ours: **7 differing bits, none in a path mux region**, all "ours only" (old-route leftovers outside the modelled regions). No Quartus-only bit, so the C16(28,4,1) -> R24(29,6,0) link needed no frame -27 bit here.
- 17:10-17:14 Board (3 runs each, full lines in work/logs/6z2_board.txt):
  | design | content | result |
  |---|---|---|
  | t6_echo (before, after) | baseline | PASS 3/3 |
  | d27bQ | Quartus's own routing of the moved design | PASS 3/3 |
  | **d27b** | all LAB-to-LAB connections routed and written by us | **PASS 3/3** |
  | d27bT | Quartus assembly of our routes | PASS 3/3 |
  | d27bF | d27b with the 7 leftover bits taken from Quartus | PASS 3/3 (leftovers harmless) |
  | d27bZ1 | R24(25,23,0) code dropped (r19) | FAIL 3/3 (518 received, 2 bad blocks) |
  | d27bZ2 | C16(23,13,0) code dropped (r23) | FAIL 3/3 (518, 2 bad) |
  | d27bZ3 | R4(44,12,6) code dropped (r36) | FAIL 3/3 (518, 5 bad) |
  | d27bZ4 | C4(19,22,12) code dropped (r14) | FAIL 3/3 (256-261 received, 7-11 bad) |
- Files: work/d27b/q, work/d24/loop.sh (fit-success check), ban_d27b.txt; rbf work/d27b{,Q,T,F,Z1..Z4}_open.rbf.

## 6z3. nextpnr-routed echo4: Quartus check + board PASS (2026-12-18, 17:17-17:21)

- Source: ~/fpga-projects/cyc4re_mistral (read-only here) results/echo4_router1.pips, 31 pips over the same 5 echo4 connections D27 rerouted, from stock nextpnr-generic router1 (D31b). No RBF had been kept, so it was rebuilt as flow.sh does, into scratch: cyclone4-tool unroute work/d27/q/top.rbf (old Quartus paths of the 5 connections, from work/d27_paths.json) -> recomp with the 31 pips -> work/d27n_open.rbf (pips 31, not applied 0; legal by D28 keys 31).
- Pips -> paths (chains from each LE_BUFFER, matched to the d27 connection names by source and dest LI): r37#1 8 hops, r36#0 6, r23#2 2, r19#0 8, r14#0 7 (work/d27n_paths.json). These routes are long R4 detours: r37#1 LE(38,32,10) R4(35,32,20) R4(38,32,3) R4(41,32,4) R4(44,32,3) R4(41,32,20) R4(38,32,22) C4(38,28,15) LI(38,31,11).
- Quartus check (qforce_conns -> quartus_fit, fit successful): **0 illegal links**; Quartus kept all 5 routes verbatim (back-annotated rcf = forced).
- Bit diff vs Quartus assembly of the same routes (work/d27nT_open.rbf): **3 bits, none in a path region**, the same 3 as D27 ((1210,3,7), (2306/2309,295,0)).
- 17:18-17:21 Board (3 runs each, full lines in work/logs/6z3_board.txt):
  | design | result |
  |---|---|
  | t6_echo (before, after) | PASS 3/3 |
  | **d27n (nextpnr routes, cyclone4-tool bit writer)** | **PASS 3/3** |
  | d27nT (Quartus assembly of the nextpnr routes) | PASS 3/3 |
  | d27nZ1: R4(41,32,4) code dropped (r37) | FAIL 3/3 (518 received, 2 bad blocks) |
  | d27nZ2: C4(38,28,21) code dropped (r36) | FAIL 3/3 (518, 5 bad) |
- Files: work/d27n_paths.json, work/d24/qa_d27n, rbf work/d27n{,T,Z1,Z2}_open.rbf.

## 6z4. D27c: chain3 21/21 ours, R24 half-B rule learned, no hand-copied bits; board PASS (2026-12-18, 18:06-18:47)

- R24 mux = two halves (work/d24/f27.py over the 22 training designs, 6,715 links into R24; rows in work/d24/f27_rows.json):
  - half A: one frame -23 bit at R24P + bit 30 of one of -22/-21/-20 (as 6v);
  - half B: selector (-22,30)+(-21,30), then exactly one (-27,p) with p in R24P + bit 30 of one of -26/-25/-24 (260/262 links).
  Half B is used by R4 and C16 sources alike (not "long-wire sources" as assumed in 6x/6y). In half-A codes, frame -27 holds 0-5 unrelated bits (the "noise" of 6y).
  The half-B bits are a function of (src type, idx, dx, dy, dst y%4): 100% consistent, leave-one-design-out 231/231. tools/bulk_board.py table B27: a code with the selector gets its half-B bits from B27; links with an unknown key are not used; all other R24 codes have second-block bits stripped. A freed R24 whose old code used half B gets its predicted half-B bits cleared (replaces the 6y frame -27 clear). codebits places bits outside the learned region directly.
  Result: C16(37,14,0) -> R24(14,27,0) now gets (-22,30),(-21,30),(-27,14),(-25,30) from the table. That is the bit that was hand-copied in 6x/6y.
- r[2], r[7] (TRACE= diagnostic in bulk_board: per link of Quartus's own path, why it is not offered): both span 35-40 columns. r[7] needs wires at x < 10 (R24(2,26), R4(7,26), LI(10,26)), excluded by ok_node's fixed 10 <= x bound. r[2]'s Quartus path enters through R4(13,9,4) in the column-13 memory column (no column base, not writable). New XMIN env (default 10): with XMIN=1 both find paths at MAXLEN 12.
- chain3 with XMIN=1 FIRST=2,7,13 ML=12 POSKEY=3: **21/21 hops, 0 illegal** in round 1 (d27d). Board: d27d FAIL, Quartus assembly of the same routes PASS. Board bisection (work/logs/6z4_bisect.txt): two R24 codes were wrong, and both were needed: R24(14,25)->R24(38,25) (Quartus uses half B, training majority says half A (39,-20)) and C16(38,13,1)->R24(15,13,0) (frame -23 position). Fixing both PASSES; either alone FAILS; the 7 Quartus-only bits elsewhere alone FAIL. Training cannot predict these two (column-mod-8 key: 3 and 2 samples, both say the half-A code) -> open.
- Code oracle instead of copying: work/d24/codecheck.sh assembles Quartus's version of the forced routes and bans every link whose destination code differs from ours; work/d24/ccloop.sh repeats legality loop + code oracle until clean. Bans added: the two links above plus R4(15,25,1)->R24(16,25,0), R24(16,25,0)->R24(40,25,0) (same row-25 R24 chain pattern). d27f: **21/21 hops, 0 illegal, 0 code mismatches** in any path mux region; 28 bits differ elsewhere (21 ours-only leftovers, 7 Quartus-only: (545,12,5),(545,57,5),(545,294,6),(546,33,5),(547,33,5) and the freed-R24 idle pair (1836/1837,271,7)).
- 18:43-18:46 Board (3 runs each, full lines in work/logs/6z4_board2.txt):
  | design | content | result |
  |---|---|---|
  | t6_echo (before, after) | baseline | PASS 3/3 |
  | **d27f** | chain3 21/21 hops ours, no hand-copied bit | **PASS 3/3** |
  | d27fT | Quartus assembly of the same routes | PASS 3/3 |
  | d27fQ | d27f + the 7 Quartus-only bits (control only) | PASS 3/3 (not needed) |
  | d27fZ1 | only the learned (-27,14) bit of C16(37,14)->R24(14,27) dropped | FAIL 3/3 |
  | d27fZ2 | R24(37,10,0) code dropped (r[2]) | FAIL 3/3 |
  | d27fZ3 | R24(2,30,0) code dropped (r[7]) | FAIL 3/3 |
  | d27fZ4 | C16(45,10,1) code dropped (r[8]) | FAIL 3/3 |
- Open: predicting the R24 codes for R24->R24 / C16->R24 at row 25 / row 13 positions where training and Quartus disagree. Probably more than one valid mux input per link, with only Quartus's one working, or a position factor not in the key; needs targeted small Quartus designs. Until then the code oracle bans such links.
- regress_ft.sh: 22 SAME (work/logs/6z4_regress.txt).
- Files: tools/bulk_board.py (B27 half-B table, codebits, freed-R24 half-B clear, TRACE, XMIN), work/d24/{f27.py, f27_rows.json, codecheck.sh, ccloop.sh, ban_d27c..f.txt}; rbf work/d27d*, d27f{,T,Q,Z1..Z4}_open.rbf.

## 6z5. D27d: R24 codes Quartus picks differently (2026-12-18, from 19:01)
- 19:01 Training: 0 of 1,505 repeated exact links have more than one code, so the chain3 mismatches are links never seen in training.
- Key search (work/d24/r24key.py, 4,656 distinct links into R24): src type+idx+dx+dy + **exact dst column** + dst y%2 (equivalently src column + y%4) -> consistency 99.96 %, leave-one-out 99.93 % of 3,977 covered links. Column mod 2/4/8 keys reach only 99.0-99.4 %: the code depends on the exact column, not a column class.
- Neither chain3 mismatch link is covered by the 22 training designs under this key. Added the Quartus assemblies of the forced-route projects (work/d24/forced_dirs.txt: qa_d26c2, qa_d26e, qa_d27, qa_d27b, qa_d27d, qa_d27n, cc_d27e, cc_d27f) as training rows (work/d24/f27b.py -> f27_rows2.json, 6,715 -> 6,865 rows). Key still 99.93 % LOO. The two links are then known: R24(14,25)->R24(38,25) = B(39,-24); C16(38,13,1)->R24(15,13,0) = A(18,-21). Caveat: these come from Quartus oracle data (chain3's own forced assemblies), not from a generalisation.
- tools/bulk_board.py: R24C table (key above, full R24 code; unknown key -> link not used; R24C=0 restores the B27 path). DE0 held by D31e from ~19:20; board waits.
- 19:24-19:28 chain3 rebuilt as **d27g with no ban file** (XMIN=1 FIRST=2,7,13 ML=12 POSKEY=3, ccloop round 1): 21/21 hops, 0 illegal. Code oracle: 1 link still differs. R24(14,25)->R24(38,25) now gets the half-B code (39,-24) like Quartus, but Quartus also sets 3 extra bits (1835,238/250/295,2) that our model never sets.
- 19:29-19:31 Board (DE0 SRAM, work/logs/6z5_board.txt): **d27g PASS 3/3** (3 board.sh calls, 9/9 rc0), and d27gT (Quartus twin) PASS. So those 3 extra bits are not needed. **d27gZ1** (R24(38,25) code cleared: (-22,30),(-21,30),(-24,30)) **FAIL 3/3** (rc1, received 0).
- 19:32 regress_ft.sh 22 SAME (work/logs/6z5_regress.txt).
- 19:33-19:35 chain2 rebuilt as d27h without codecheck bans (2 legality bans in round 1, 0 illegal in round 2), 0 code mismatches in path mux regions, 7 bits differ elsewhere; board below.
- 19:36 **d27h PASS 3/3**. Open: the 3 Quartus-only frame-1835 bits on the half-B R24 code (they look harmless, since the board passes without them). The two former mismatch codes are known from Quartus assemblies of forced routes, not predicted from the 22 designs. Targeted designs across columns are still to do, to show the exact-column key generalises. Files: tools/bulk_board.py (R24C), work/d24/{r24key.py, f27b.py, forced_dirs.txt, f27_rows2.json}; rbf work/d27g{,T,Z1}_open.rbf, d27h_open.rbf.

## 6z6. D27e: R24C rule on unseen links + the 3 extra frame-1835 bits (2026-12-19, 09:16-09:30)
- 09:17 Extra bits: (1835,238/250/295,2) = column 38 frame -23 (CB[38]-23), row 25, db 63/51/6 = R24 mux half-A positions 6, 51, 63 (the "triple"). work/d24/x3.py, x3b.py, x3c.py: the triple is set at columns 16 and 38, rows 8, 9, 24 and 25, in **every** Quartus design, including t6_echo with no route there. It is static idle state, not part of a link code. The half-B selector pair (-22,30)+(-21,30) is likewise set at every row of columns 16/38 by default (1,428 tiles with no -27 bit). Our rewrite cleared it at (38,25) and (16,9) in d27g. work/d24/keep3.py restores it (post-process; off unless used) -> work/d27gK_open.rbf for a board check.
- 09:18-09:22 Held-out data: tools/bulk_refit.sh m10/m10b with seeds 11, 12 -> work/bulk/h_* (not in train_all or forced_dirs).
- 09:23 work/d24/heldout.py on the 4 held-out refits (h_m10{,b}_s11/s12), R24C built from f27_rows2 only: 1,514 links exactly seen; **669 links with an unseen exact pair but a known key -> 668 hits (99.85 %)**. By kind: long wire -> R24 half B 28/28, C16 -> R24 half A 134/135, others 506/506. The one miss: C16(8,8,1)->R24(9,10,0), Quartus A(39,-20) vs predicted A(10,-21). 138 links have an unknown key (73 C16 half A, 1 long half B, 64 other); for these the router skips the link, there is no prediction.
- 09:23-09:26 chain3 rebuilt as d27i with chain3's own Quartus data held out (work/d24/f27_rows3.json = rows2 minus qa_d27d, cc_d27e, cc_d27f; ccloop3.sh; no bans): 21/21 hops, 0 illegal. 7 R24 links with unseen exact pairs, e.g. R4(12,5,0)->R24(16,5), R24(16,5)->R24(40,5), R24(16,25)->R24(40,25), C4(46,12,0)->R24(23,13). **All 7 codes match Quartus.** The one codecheck "mismatch" is the idle triple at (16,25) (frame 545), not a code bit.
- 09:26-09:28 Board (work/logs/6z6_board.txt): **d27i PASS 3/3**; d27iK (triple restored) PASS 3/3; d27gK PASS 3/3; **d27iZ1** (code of unseen link R24(16,25)->R24(40,25) cleared: (-23,22),(-21,30)) **FAIL 3/3** (received 0). Restoring the triple makes no board difference; keep3.py stays opt-in (cosmetic: it matches Quartus bit for bit at those tiles).
- 09:29 regress_ft.sh 22 SAME.
- Open: codecheck.sh should ignore the triple; one C16 half-A miss; 138 unknown-key links (more refits would cover them).

## 6z7. D29: global clock and I/O from our own models (2026-12-19, from 09:32)
- 09:32-09:50 Inventory. t6_echo/echo4 today take from measured tables: fuzz/pins.json (R8 clk, A15 out), fuzz/clock.json "chain" (7 CRAM + 5 periphery bits, R8 -> CLKCTRL), fuzz/clock_tree*.json (11-13 bits for exactly the measured LAB set), and the pin bundle fuzz/gpioin2.json (122 CRAM + 100 periphery bits: C11 out, D11 in, LED1-7, IO->LAB routes). The per-LAB clock rules (LABCLK select, (-17/-18,30+i), (-21,64), (11,b)) are already models in blinky_gen.py.
- 09:50 Clock probes: tools/d29_clk.py (one FF at (x,y) N1, clk PIN_R8 forced to CLKCTRL_G<g>, d M1, q A15); work/d29/gate.sh = DAY heavy-job gate. Quartus's own choice for R8: CLKCTRL_G18. Sweep g = 0..19 at (38,31) running.
- 09:35-09:41 g sweep at (38,31) (work/logs/6z7_gsweep.txt): R8 can reach only **CLKCTRL_G15 and G18** (all other g: illegal for clk~input at IOIBUF_X27_Y0_N22). Quartus's own pick and the forced G18 differ in one bit, (1210,3,7) (1 when unforced).
- 09:45-09:58 Position sweep: 19 LABs x {G15, G18} (33,4 is not a LAB). work/d29/rdiff.py (CRC bytes 296/297 excluded), ckan.py: G18 vs G15 differ in exactly 4 + 4 bits at every position:
  - CLKCTRL select: (1212,2,7) and (1216,2,7) = 1 for G15; (1252,2,7) and (1256,2,7) = 1 for G18.
  - Quadrant: spine column S = 15 for LAB x <= 26, 37 for x >= 27; frame CB[S]+16; line RW[8] (y <= 16) or RW[24] (y >= 17); db 6 = G18, db 23 = G15. The 6z6 "triple" (db 6/51/63 at rows 8, 9, 24, 25 of columns 16/38) is this quadrant block in its idle state.
  - Row: frame CB[S]+17 for x <= S, CB[S]+18 for x > S; line RW[y]+56 = G18, +61 = G15 (left spine frame 17: +45/+50). Also, independent of g: idle bit +8 -> 0, +7 -> 1 when the row has a clocked LAB (unused rows keep +8 = 1).
- tools/clockmodel.py (entries(g, labs)): **38/38 probes match** at every model position; Quartus echo4 builds (work/echo4_q, work/d27/q) match at all 18 positions. They enable 3 rows (37-side row 32, 38-side rows 31 and 32), and the model gives the same 3.
- 10:00 echo4 re-emitted with the clock tree from the model (fuzz/clock_tree_model.json, TREE=clock_tree_model.json) -> work/d29e_open.rbf. Against the same tools with the measured tree (work/d29o_open.rbf): 3 bits differ, the row enable of (37,32) (1836,137/138/145), which Quartus also sets. (Dec-16 work/echo4_open.rbf differs from today's tools by 14 bits: tool drift since 6t.)
- 10:01 I/O probes (tools/d29_io.py): the first run used FF N10 (illegal; FFs are odd N); rerun with N11.
- 10:05 I/O probes (work/logs/6z7_io2.txt, tools/d29_io.py, D11 -> FF (38,32) N11 -> C11, R8 on G18): built base, out_cur4, in/out pull-up, in/out bus-hold, in/out fast register, in/out 2.5 V, out_tri (OE from M1), in_none. Refused by Quartus: 16 mA (not allowed for LVTTL here), SLEW_RATE 0/1 (not on this pin/standard). work/d29/iodiff.py: every pin setting is in the periphery block (no CRAM bits), except fast registers, which move the FF into the I/O cell (CRAM only). C11 owns bit 6 of logical bytes 949-968; D11 owns bit 6 of 1392-1396. Logical bytes 1190/1191 and 1488/1489 (and 594/595 near R8) change with every setting: they are **periphery block CRC words**. They are linear over GF(2) (combination probes = XOR of single deltas, 3/3), and Rbf.fix_crcs() recomputes them (writing them directly has no effect on the saved file). Input-buffer off (in_none): 1392, 1393, 1395 bit 6 -> 1 (1396 bit 6 -> 0). Pull-up: D11 1395.6 / C11 950.6; bus-hold: 1394.6 / 949.6; out 4 mA: 955/956/957/959/965/967 bit 6; out 2.5 V: 954/955/958/959/960/963/965/968 bit 6.
- work/d29/iomodel.py: writes the D11/C11 cell bits from the model (io_base = LVTTL defaults + XOR deltas per named setting). On t6_echo it changes 0 bits: the model reproduces the echo pins exactly. Quartus echo4 (work/echo4_q) has the same non-CRC bits.
- work/d29/applyclk.py: writes the clock-model bits (G18, LABs (37,32) (38,31) (38,32)) into t6_echo, after clearing the measured clock_tree2 positions -> d29c (6 bits changed: the (37,32) row enable that Quartus also sets); + iomodel -> d29cm (identical file).
- 10:10-10:16 Board (work/logs/6z7_board.txt): t6_echo PASS; **d29c PASS 3/3, d29cm PASS 3/3**; d29o / d29e (today's emit.py from work/echo4) FAIL (received 0): emit.py output drifted from the Dec-16 t6_echo by 14 bits (not clock/I/O; open). Z-controls: Z1c (G18 row selects of all 3 LABs dropped) FAIL; **Z1e (one bit: the G18 row select of (38,31)) FAIL** (518 received, 5 bad blocks); Z1d (row select (38,32) only) PASS, Z1f ((37,32) only) PASS; Z1/Z1b (CLKCTRL select (1256,2,7), or 1252+1256) PASS (not needed with 1212/1216 = 0). Z2/Z2b-d: D11 input cell set to in_none: all of 1392-1396 FAIL (received 0); 1392.6 alone PASS; CRC words alone = no file change.
- 10:17 regress_ft.sh 22 SAME. R8 pin chain (fuzz/clock.json chain): constant in all 38 clock probes apart from the periphery CRC word (594/595). The LED pin cells and the IO->LAB routes still come from the gpioin2 bundle (not modelled in D29).

## 6z8. D29b: emit drift fixed, R8 pin rule, LED cells, D11 input enable, echo4 from models (2026-12-19, from 10:25)
- 10:25-10:46 Drift: emit.py is unchanged in effect. echo4 was built (Dec 9, NOTES 6c) with the env PNR_HORIZ=1 PNR_VALIDATED_ONLY=1 PNR_CLKLINE="37,32:3;38,32:3" TREE=clock_tree_echo4_gap.json, recorded in work/echo4/auto.json "env" but not applied by a plain `emit.py echo4`. Bisect over commits 1167319 / 4b7b0f2 / aa81651 / 80f29e2 (scratch worktrees) gave the same 14 (plain) or 4 (TREE only) bits at every commit, so it is not a code change. With the recorded env, today's emit.py reproduces t6_echo bit-exactly (sha256 a36f70c9...). Fix: emit.py now takes auto.json "env" as defaults (the caller's env still wins). New regression check work/aux/regress_emit.sh -> "echo4 emit SAME a36f70c9b952bf7b". (d27/d27b are bulk_board builds from Quartus projects, not emit; not part of this check.)
- 10:46-10:49 D11 input enable, board bisect (work/logs/6z8_board.txt): any single bit of the in_none pattern (1392.6, 1393.6, 1395.6 set; 1396.6 cleared) PASS. **1392.6 + 1393.6 together FAIL** (received 0), the other pairs PASS. The input-buffer enable is a 2-bit field (1392/1393 bit 6; 00 = on, 11 = off), and a single flipped bit is still a working mode. There is no one-bit input-enable control; the 2-bit Z (d29cmZ2h) is the I/O control.
- 10:52 tools/clockmodel.py R8_PIN: the R8 clock-input rule (7 CRAM idle bits -> 0, periphery 325/326 = 0, 329 = 68), the same in all 38 clock probes. 594/595 = that block's CRC word.
- 10:50 LED probes (tools/d29_led.py: D11 -> FF -> LED pin) running.
- 10:51 LED probes (work/logs/6z8_led.txt) all 8 built. work/d29/ledcells.py: every LED output cell is one template, offsets (0,8,9,11,16,18,21,26,27,28) with values (1,0,0,0,1,1,1,1,1,1), on one bit lane of a periphery byte run. Pin locations (base byte, lane): A15 905/6, A11 1007/6, D1 1099/0, L3 1099/1, F3 1175/0 (offsets shifted +3 from 16 up around the 1190/1191 CRC word), B13 1282/6, B1 1292/0, A13 1316/6. The one extra bit per pin is in a CRC word. work/d29/ledmodel.py writes them: on echo4 0 bytes changed (= the bundle values).
- 10:53-10:57 echo4 through emit.py with TREE = model (fuzz/clock_tree_model.json = clockmodel G18 entries + R8_PIN + (1210,3,7)), then ledmodel (8 LEDs) + iomodel (C11, D11). First build FAIL: the model only knew LAB clock line I5, while echo4's pnr uses line I3 for (37,32) and (38,32) (PNR_CLKLINE). Board bisect: the row bits 158/159/166 decide (d29xmB PASS). clockmodel LINE table: I5 = (select 0, enable +7, idle +8), **I3 = (select -14, enable -21, idle -13)** (from the board-proven echo4 tree; mirrored pattern); entries(..., lines=). Rebuilt d29xm: **1 bit from t6_echo** ((1837,171,0) FEAT rule = 0, the old tree forced 1).
- 10:55-10:57 Board: **d29xm PASS 3/3**; **d29xmZ1** (one bit: G18 row select of (38,31)) **FAIL 3/3** (518, 5 bad blocks); **d29xmZ2** (D11 input-enable field 1392/1393 bit 6) **FAIL 3/3** (received 0). regress_ft.sh 22 SAME; regress_emit.sh SAME.
- Still from the measured bundle (fuzz/gpioin2.json): the 122 CRAM bits of the IO->LAB/LAB->IO routes (D11: IO_DATAIN X51Y34 -> C16 -> R24 -> C4 -> LI (38,32) I5, and the LED/C11 output paths). The training designs have almost no IO routes (2 IO_DATAIN edges in m10), so this needs IO route probes with back-annotated rcf; not done. Clock lines other than I3/I5 not measured.

## 6z9. D29c: IO-cell <-> LAB routing from a model (2026-12-19, from 11:05)
- 11:10 tools/d29_iop.py: D11 -> FF at (x,y) N<n> -> output pin, R8 on G18, routing back-annotated (quartus_cdb --back_annotate=routing -> top.rcf). Output path seen: LE_BUFFER -> C4 -> LOCAL_INTERCONNECT in the IO tile (X39Y34 I16) -> BLOCK_INPUT_MUX -> pin; input D11: IO_DATAIN X51Y34 I0 -> C16 X51Y29 I1 -> R24 -> C4 -> LI (= the gpioin2 route). Batch of 45 probes (the 9 echo4 slots: C11 (38,32) FF N3, LEDs (38,31) N3..N17; plus every output pin from (38,31) (37,32) (34,32) (38,28) N1) running, log work/logs/6z9_iop.txt.
- work/d29/iolearn.py: code(edge) = bits set in every probe with that IO edge minus bits set in any probe without it; leave-one-probe-out check.
- 11:10-11:25 45 probes built (work/logs/6z9_iop.txt, 45/45 ok). Quartus routes the LEDs D1, F3, B1, L3 to the left IO column (x = 0) over long R24/R4 wires, and A15/A13/B13/A11/C11 to the top IO row (y = 34): C4 -> IO-tile LOCAL_INTERCONNECT -> BLOCK_INPUT_MUX.
- iolearn.py (work/logs/6z9_iolearn.txt): 82 IO edges, most seen in one probe only (n = 1). The per-edge difference sets carry the whole path, so the IO-tile codes are cut to the IO-row window of the destination column (iotile.py -> work/d29/iotile.json, 43 keys, no conflicts). The C4 -> IO LI and IO LI -> BLOCK_INPUT_MUX codes of one probe cannot be separated (always together); both entries get the same bits, which is harmless for writing the path.
- IO_DATAIN (D11, X51Y34) -> C16 (51,29,1): one code bit (2326,284,0) (in exactly the 37 probes that use this C16; the other 9 use C16 (50,29,1)). (2306,295,0) and (2309,295,0) are set in all 46 probes and absent when D11 is unused: the D11 input path (pin model).
- work/d29/ioroute.py code(u, v): ordinary hops from the chip-wide table (bulk_predict, train.txt; finest level, never disagreed), R24 from R24C, IO hops from iotile.json. Check on the D11 route against io_base - io_in_none: C16->R24 (2315,84)(2318,101), R24->C4 (1877,66)(1880,67), C4->LI (1872,180): all match the Quartus probe bits.
- echo4 IO routes from the models (work/d29/echoio.py, routes = Quartus's in the exact-slot probes): all 9 slots -> 83 bits, 56 of the bundle's 114 one-bits; 16 hops unknown (left IO column x = 0 and its R24/R4 approach: no table). For the UART only C11 + D11 matter: 11 + 2 bits, 0 unknown hops.
- emit.py IOMODEL=<bits json> (default off): pin-table CRAM bits outside the design's LABs are not used; the model's route bits are written instead. LAB-internal input-mux bits of the D11 reader (LE N10 datab) stay from the table (they belong to the LAB input-mux model; flagged). regress_emit.sh still SAME.
- 11:44 d29ym = emit(IOMODEL=C11+D11 routes, TREE=clock model) + ledmodel + iomodel: 108 bits differ from t6_echo (work/logs/6z9_diff_t6.txt): LED routes left out (no LED path in IOMODEL mode) and the C11 route that Quartus chose in the probe (LE_BUFFER (38,32) 2 -> C4 (38,33) 1 -> IO LI (39,34) 9 -> BLOCK_INPUT_MUX (39,34) 0). Z-controls ready: Z1 = IO_DATAIN->C16 code (2326,284,0) dropped, Z2 = C4->IO LI code (1876,290,0) of the C11 path dropped. Waiting for the DE0 (D31g).
- 11:45-11:47 Board (work/logs/6z9_board.txt): t6_echo PASS; d29ym, Z1, Z2 FAIL (received 0). Bisect in t6_echo: d29t2 (D11 path from the model, the table's D11-area bits cleared) **PASS**; d29t1 (C11 path swap) FAIL.
- 11:49 Cause 1: iotile.py subtracted the bits of all probes without the edge, so it lost code bits that two routes share: (1875,291,0) of C4 (38,33) 1 -> IO LI (39,34) 9. iotile2.py: code = bits in every probe with the edge minus bits in every probe (baseline), in the IO-row window. d29t1d (t6 + the full model C11 path: C4->LI 9 (1875,291)(1876,290), LI 9 -> BLOCK_INPUT_MUX 0 (1894,291)) **PASS**; only one of the two hops swapped (t1e, t1f) FAIL.
- 11:53 Cause 2: skipping the table's CRAM bits outside the LABs also dropped its 0-entries. Each used output pin has one CRAM "output used" bit = 0 in its IO tile, found in the iop probes (exactly one per pin, 0 in that pin's probes and 1 in all others): C11 (1905,295,0), A11 (1975,295,0), B13 (2266,295,0), A13 (2280,295,0), F3 (9,40,1), L3 (9,80,5), B1 (9,198,1), D1 (9,283,2) (A15: in fuzz/pins.json). work/d29/outused.py.
- 11:54 **d29ym2** = emit(IOMODEL = C11 + D11 routes, TREE = clock model) + ledmodel + iomodel + outused: **PASS 3/3**. **d29ym2Z1** (IO_DATAIN->C16 code (2326,284,0) dropped) **FAIL 3/3**; **d29ym2Z2** (C4->IO LI code (1876,290,0) of the C11 path dropped) **FAIL 3/3**. regress_ft.sh 22 SAME, regress_emit.sh SAME (11:56).
- Remaining from the table in d29ym2: the LAB-internal input-mux bits of the D11 reader (LE N10 datab). Not routed: the 8 LED outputs (top-row LEDs A15/A13/B13/A11 have model codes; the left-column LEDs D1/F3/B1/L3 have no left-IO-column table). Other LAB clock lines: not in these probes (all I5).

## 6z10. D29d: all 8 LED routes, LAB input selects, more clock lines; echo4 with no pin table (2026-12-19, from 12:48)
- 12:48 Probe batch: every LED pin (D1 F3 B1 L3 A15 A13 B13 A11) from FFs at (30,25) (20,20) (10,28) (5,10) (25,5) (tools/d29_iop.py, 40 probes, log work/logs/6z10_iop.txt), through the heavy-job gate.
- 13:01 The LED probe batch finished: 40/40 iop probes at 5 LABs per LED pin (86 iop probes in total).
- 13:03 New `work/d29/probecodes.py` learns codes for the exact links the tables don't cover, from the probes that use them. It writes `probecodes.json`; `ioroute.code` uses that as the last resort, and also when `_code` returns an empty list. The 44-line window in iotile2 and probecodes missed the left-column bits, which sit at +47 to +65 lines from the row base and at frame 64. The window is widened to frames <= 80 and lines <= 70.
  - Limit: when a link is used by only one probe, its "code" is the whole chain's union. That is correct for that chain, but it is not separated per hop.
- 13:08 One hop is still unresolved: C16(32,26,0) -> R24(33,31,0) on the D1 path. As a guess I used the probe-unique candidates (1398,125,0) and (1400,101,0). They are not verified.
- 13:10 d29wm = d29z (the pip LI I5 -> N10.datab gives the D11 reader select bits from blinky's LIM rules), built with emit(IOMODEL_ALL=1, IOMODEL=echoio_8led.json, TREE=clock model) + ledmodel (8 LEDs) + iomodel + outused. No gpioin2 table at all. It differs from t6_echo in 145 bits (work/logs/6z10_diff_t6.txt), because the LED routes are the probe routes, not t6's.
- 13:11 Board results:
  - **d29wm PASS 3/3.**
  - **d29wmZS** (LAB select bit (1848,183,0) dropped): **FAIL 3/3**.
  - **d29wmZL** (F3 left-column route bit (18,29,1) dropped): echo PASS 3/3, as expected. Whether the LED changes needs someone to look at the board; board.sh only checks the echo.
- 13:13 regress_ft.sh 22 SAME, regress_emit.sh SAME.
- Clock lines (part 3): the cl_r32, cl_r20 and cl_r10 probes failed in the Quartus fit ("Cannot place logic cells assigned to one LAB"). The probe design asks for too many clocks per LAB. No new lines were learned; clockmodel LINE still has only I3 and I5.

### 6z10b LED visual check (visual, 19 Dec)
DE0 SRAM loads, visual check of LED0-7 (pins A15 A13 B13 A11 D1 F3 B1 L3):
- t6_echo (reference): all off.
- d29wm (all IO routes from models): LED4, LED6, LED7 ON (D1, B1, L3 wrong); LED0-3 and LED5 off (correct).
- d29wmZL (F3 route bit (18,29,1) dropped): LED4-7 ON -> LED5 turned on, so the model's F3 route is real and the Z-control works.
Conclusion: top-row LED routes and F3 correct; left-column D1/B1/L3 codes incomplete (single-probe whole-chain codes; D1 has the guessed C16->R24 hop). Lit = pin no longer driven low.
- 13:18 D29e probe batch: D1 B1 L3 from FFs near the echo slot (38,30 37,31 36,31 38,29 37,30 38,31 n19 36,30), 21 probes, log work/logs/6z11_iop.txt
- 13:22 21/21 probes ok. Quartus re-routes D1/B1/L3 differently from every LAB, so the echo-slot links are still seen in only 1 probe each; per-hop learning is not possible this way.
  - A check of the echo-slot probes: every model bit is set in the probe (no wrong bits). But some probe bits are missing from d29wm:
    - D1: (615,114,2) and (618,131,2)
    - B1: (306,165,1), (1398,177,1) and (1401,186,1)
    - L3: (1049,126,5) and (1051,127,5)
  - These come from the probe difference (probe ones minus the bits common to all probes minus the d29wm ones, leaving out the out-used bits and the LAB (38,31) internal bits). They are not learned per hop. Saved in work/d29/ledfix_d29e.json.
- 13:27 The clock-line retry with 2 clocks per LAB fits: ka, kb, kc, kd all ok (work/d29/cl_k*). Not analysed yet.
- 13:27 d29wm2 = d29wm + those 7 bits (echoio_8led2.json, IOMODEL_ALL=1). It differs from t6_echo in 152 bits. d29wm2ZD1 = d29wm2 with (615,114,2) set to 0.
- 13:28 d29wm2 echo PASS 3/3; d29wm2ZD1 echo PASS 3/3. d29wm2 is left loaded on the DE0 for the LED check. regress_ft 22 SAME, regress_emit SAME.

### 6z11b LED visual check (visual, 19 Dec)
d29wm2 loaded alone: seen: "L2, L1 on" = LED1 (A13) and LED2 (B13) ON, the rest off.
So D1/B1/L3 now off (fixed), but two top-row LEDs that were correct in d29wm went ON: the d29e fill-in bits (or the 8led2 route set) disturbed the A13/B13 routes. Needs a diff of d29wm vs d29wm2 bits on the A13/B13 paths.
### 6z11c D29e-2 (A13/B13 regression)
- 13:31 Cause: the single-pin probes for A13 and B13 both routed through the same wires (R24(41,31,0) -> C4(49,32,10) -> IO LI(50,34,11)). Putting both into one image gives R24(41,31,0) two drivers, R4(39,31,0) and R4(39,31,5), so the two pins fight over one wire. d29wm and d29wm2 differ only in the 7 fill-in bits, none of them in A13/B13 tiles, so whether those two LEDs came out off was luck, not a model bug.
- 13:33 Fix: new tools/d29_iopall.py makes one Quartus probe (work/d29/iop_JOINT) with all 9 outputs at the exact echo4 slots, so Quartus routes them together with no shared wires. In it B13 goes R4(39,31,3) -> R4(43,31,5) -> R4(47,31,8) -> C4(49,32,6) -> LI(50,34,14).
  - The routes are composed from the joint probe (SLOTS=JOINT -> echoio_joint.json), plus 11 bits the model lacks, taken from the joint probe's difference (work/d29/ledfix_joint.json):
    - B13's new IO LI/BIM: (2249,280,0), (2263,278,0), (2266,279,0)
    - B1: (376,153,1), (379,186,1)
    - D1: (615,114,2), (618,131,2), (1398,125,0), (1400,101,0). The D11d guess (1398,125,0)/(1400,101,0) is now seen set in the joint probe.
    - L3: (1049,126,5), (1051,127,5)
- 13:37 d29wm3 (IOMODEL_ALL=1, IOMODEL=echoio_j1.json) differs from t6_echo in 137 bits. d29wm3ZA13 = d29wm3 with the A13 hop R24(41,31)->C4(49,32,10) bit (2252,73,0) cleared.
- 13:38 d29wm3 echo PASS 3/3; d29wm3ZA13 echo PASS 3/3. d29wm3 is left loaded for the LED check. regress_ft 22 SAME, regress_emit SAME.

### 6z11d LED visual check (visual, 19 Dec)
d29wm3 loaded alone: seen: LED1 (A13) and LED2 (B13) still ON; others off. So the joint-probe fix did not fix A13/B13. d29wm (6z10b) had A13/B13 off, so take its A13/B13 path bits as the known-good reference.
### 6z11e D29e-3 (A13/B13 still on in d29wm3)
- 13:42 d29wm vs d29wm3: 44 bits differ. A13's own path (LE_BUFFER(38,31,4) -> R4(39,31,0) -> R24(41,31,0) -> C4(49,32,10) -> LI(50,34,11) -> BIM(50,34,0)) is identical in both. The A13/B13 output-used bits and pin cells are also identical. The D1/B1/L3 bits do not touch A13/B13's IO tile or wires (they sit in frames 17-1879, rows 10-28 and the LAB (38,31) outputs).
  - What changed is B13 only: d29wm has the old B13 path, R4(39,31,5) -> the same R24(41,31,0) -> LI(50,34,11) -> BIM(50,34,14). So in d29wm, A13's pin and B13's pin are both fed by one R24 wire with two drivers, and that is the image where the LEDs were off.
  - d29wm2 changed none of these bits, yet A13/B13 came on there. So the wire sharing does not explain it by itself. Open question: whether A13/B13 being off depends on luck, timing or the power-up state.
- 13:44 d29wm4 = d29wm3 with the 12 B13-path / IO-tile bits taken from d29wm (frames 1874-2264). Diff check: d29wm4 = d29wm + exactly the D1/B1/L3 changes of d29wm3 (32 bits), so it is also the requested d29wm4a. It keeps d29wm's two-driver R24(41,31,0); the "no two drivers" target cannot be met while using d29wm's A13/B13 paths.
  - The requested d29wm4b (d29wm3 + only A13's path from d29wm) would equal d29wm3, because A13's path is unchanged. Instead d29wm4b = d29wm3 + the old B13 driver R4(39,31,5)->R24(41,31,0) ((1874,119,0), (1876,119,0), (1940,113,0)), to test whether the second driver is what keeps A13 off.
- 13:46 d29wm4 echo PASS 3/3, d29wm4b echo PASS 3/3. d29wm4 is left loaded for the LED check.

### 6z11f LED visual check (visual, 19 Dec)
d29wm4 (= d29wm + only the d29wm3 D1/B1/L3 bits, 32 bits): LED1 (A13) + LED2 (B13) ON. d29wm alone had them off.
=> the D1/B1/L3 additions themselves turn A13/B13 on (also consistent with d29wm2). Next: bisect by pin (d29wm + D1 only / + B1 only / + L3 only).
### 6z11g D29e-4 (which D1/B1/L3 bits turn A13/B13 on)
- 13:47 The 32 bits d29wm -> d29wm4, sorted by tracing each joint-probe net from its LE_BUFFER (work/d29/d29e4_groups.json):
  - D1: (615,114,2), (618,131,2)
  - L3: (1049,126,5), (1051,127,5)
  - B1: the other 28 (new joint path set to 1, old single-probe path cleared to 0)
  Static check: none of the 32 bits is in an A13/B13 IO tile (frames 2240-2290), on R24(41,31,0), C4(49,32,*) or LI(50,34,*), or in the same CRAM byte as any of those. The periphery CRC words are recomputed by fix_crcs. Static analysis found no single culprit, so no d29wm5fix was built.
  Board history: d29wm2 = d29wm + D1 pair + L3 pair + a different B1 set, and A13/B13 were on. d29wm4 = d29wm + D1 pair + L3 pair + the joint B1 set, and A13/B13 were on. So the culprit is most likely in the D1 pair or the L3 pair.
- 13:48 d29wm5D, d29wm5L, d29wm5B (d29wm + only that group) all echo PASS 3/3. d29wm5D is left loaded.

### 6z11h LED visual check (visual, 19 Dec)
d29wm5D (= d29wm + only D1 pair (615,114,2),(618,131,2)): LED1, LED2, LED6, LED7 ON; LED4 off.
=> D1 fixed (LED4 off), B1/L3 unfixed as expected, and the D1 pair alone turns A13/B13 on: D1's 2 bits are the culprit.
### 6z11i D29e-5 (D1 pair (615,114,2)/(618,131,2))
- 13:49 Of all 107 iop probes, only iop_D1_38_31_n11 and iop_JOINT have these two bits set. Decoded: x=17, frame offsets 12 and 15, rows 22-23 (lanes -23/+30), which is a 2-bit driver-select pattern.
  - The old learner put them into one lumped code (iocodes R24:16,23,0|R24:0,23,21, a whole-chain code). D1's route runs C16(32,26,0) -> R24(33,31,0) -> C16(39,15,1) -> R24(16,23,0) -> R24(0,23,21). Row 31 is A13/B13's row: A13 and B13 both use R24(41,31,0).
  - Best guess: the pair is a second driver tap of R24(16,23,0), or a select on an R24 row-31 track that is shared with R24(41,31,0). Neither is proven.
  - The joint probe has the same two bits and its A13/B13 path is unchanged, yet d29wm3 (built from the joint probe) also had A13/B13 on. So the joint-probe bits alone don't fix it.
- 13:51 Split images, each = d29wm + B1 + L3 + one D1 bit: d29wm6a (only (615,114,2)) and d29wm6b (only (618,131,2)). Both echo PASS 3/3. d29wm6a is left loaded. Not built: a D1 route that avoids these wires (it needs a Quartus probe with the row-31 R24 wires blocked).

### 6z11j LED check (visual, 19 Dec)
d29wm6a (d29wm+B1+L3+ only (615,114,2)): LED1, LED2, LED4 ON. => (615,114,2) disturbs A13/B13 and alone does not fix D1.
### 6z11k LED check (visual, 19 Dec)
d29wm6b (d29wm+B1+L3+ only (618,131,2)): only LED4 ON (A13/B13 off, B1/L3 off). => D1 needs both bits; (615,114,2) conflicts with A13/B13. d29wm6b = best image so far, 7/8 LEDs correct.
### 6z11l D29e-6 (D1 reroute avoiding (615,114,2))
- 13:55 The joint probe recompiled with fitter seeds 2-7 (tools/d29_iopall.py SEED -> iop_JOINT_s*) gives exactly the same D1 route every time, including the detour C16(32,26,0) -> R24(33,31,0) -> C16(39,15,1) -> R24(16,23,0) -> R24(0,23,21), and both (615,114,2) and (618,131,2) are set. So seeds don't change it.
  - The pair is most likely the driver of the unknown hop C16(32,26,0) -> R24(33,31,0), on row 31, where the A13/B13 wire R24(41,31,0) also runs. Bench result: (615,114,2) alone turns A13/B13 on. Not proven further.
- 13:56 New route, built from model codes. A search from R4(29,25,19) (end of D1's head) over the chip-wide hop table, skipping every wire the joint probe uses, gives: R4(29,25,19) -> R4(25,25,19) -> R4(21,25,19) -> R4(17,25,19) -> R24(0,25,23) -> LI(0,25,41) -> BIM(0,25,13).
  - The last three hops are the proven tail from iop_D1_30_25. F3's out-used bit (9,40,1), which is lumped into that tail code, is left out.
- d29wm7 = d29wm6b with the old D1 tail cleared (15 bits: 1398/1400 pairs, 615/618, 1905/1907/1908, 33/36, 16/21/23) and the new tail set (10 bits). Saved in work/d29/d1route_d29e6.json.
  - None of the cleared or set bits are in any other LED route, and none of the new wires are used by the joint probe, so no wire has two drivers.
- 13:57 d29wm7 echo PASS 3/3, left loaded. regress_ft 22 SAME, regress_emit SAME.
### 6z11m LED check (visual, 19 Dec)
d29wm7 (d29wm6b, old D1 tail cleared (15 bits), new row-25 R4/R24 tail (10 bits)): LED1, LED2, LED4 ON. => new D1 tail does not drive D1, and clearing/setting these bits brings A13/B13 back on. A13/B13 depend on bits in the old D1 tail region (not only (615,114,2)). Best image remains d29wm6b (7/8 LEDs).
### 6z11n D29e-7 (Quartus joint image, full-CRAM LED set)
- 13:59 Baseline probe iop_JOINT_only_C11 (same design, C11 only; tools/d29_iopall.py ONLY=C11). Comparing joint with baseline over the whole CRAM: 154 bits set only in joint, and 9 cleared (the 8 out-used bits plus (1837,67,0)). Saved in work/d29/ledset_joint_full.json.
  - Of the 154, 39 are inside LAB (38,31): frames 1837-1870, about 3 per LED slot, lines 92-129.
- 14:01 Two images:
  - d29wm8x = d29wm + the joint routing set without the LAB-internal bits, with the stale model LED bits removed. Its hash, 73c45930, is identical to d29wm3, which hand already checked (LED1/LED2 on).
  - d29wm8 = d29wm8x + the 39 LAB-internal bits + (1837,67,0) cleared.
- 14:02 d29wm8x echo PASS 3/3. **d29wm8 echo FAIL 3/3** (received 518, 5 mismatched blocks). The LAB-internal bits are the probe's LE/FF configuration (an FF fed straight from local interconnect), and they break the echo core's LEs in LAB (38,31). Not usable.
- 14:03 d29q = Quartus's iop_JOINT image as-is (no echo: 9 FFs sample D11, so each LED shows the RX level). Loaded alone for the reference check. With RX idle high, expect all 8 LEDs ON.
- Finding: the LEDs in echo4 are real FFs (cells 23-30 at (38,31) N2..N16, led[0..7]). So what an LED shows is the FF's data, not only whether its route works.
### 6z11o LED check (visual, 19 Dec)
d29q (Quartus joint image as-is, each LED = RX idle high): ALL 8 ON. => every Quartus LED route + pin cell drives its pin. Remaining fault in our echo images is in what drives the routes (LE/FF source in LAB (38,31)), not routing/pin cells.
### 6z11p D29e-8 (source side)
- 14:04 LED source LEs: pnr.json "absorbed" maps A15..L3 to slice$72..79 = cells 23..30 at (38,31) N2..N16 (FF N3..N17). These are the same slots the probes use (A13 = N5, LE_BUFFER 4, and so on), so the hypothesis that the probes start from the wrong LE is wrong.
  - LAB (38,31) LE/LUT configuration: t6_echo, d29wm, d29wm6b and d29wm7 are identical. The probe-only LE bits (1847/1855/1869 per slot, (1866,100)) are set only in d29q.
- Full CRAM diff, t6_echo vs d29wm6b:
  - Our images (but not t6) set the probes' extra receive-line branch R24(28,31,0) -> R4(37,31,15) -> LI(38,31,37): (1800,71,0), (1842,70,0), (1845,70,0). This is a second fanout of the D11 signal into a LAB (38,31) local line that the echo design may use, a likely source-side disturbance.
  - t6's own D1 route also runs along row 25 through (1259,294,2)/(1261,295,2), the same wires d29wm7 uses.
- 14:05 d29wm9 = d29wm7 minus those 3 bits. d29wm9b = d29wm6b minus those 3 bits. Both echo PASS 3/3. d29wm9 is left loaded.
### 6z11q LED check (visual, 19 Dec)
d29wm9 (d29wm7 minus RX-branch bits): LED1, LED2, LED4 ON (same as d29wm7). The 3 RX-branch bits are not the cause.
### 6z11r D29e-9 (t6's own D1/A13/B13 bits)
- 14:07 IOE register question: the periphery diff of t6_echo vs d29wm6b shows only bit 6 of bytes 939/947/948/966 (C11/D11 cells) plus the CRC words 1190/1191. The LED pin cells (ledmodel) are identical to t6. So there is no IOE fast-output-register difference: "absorbed" doesn't mean IOE registers here.
- CRAM diff by class, t6 vs d29wm9 (row bit k=2 -> D1, frames >= 1800 k=0 -> A13/B13, 1870-1895 lines >= 285 -> C11):
  - A13/B13: t6 has the joint-probe B13 path ((1874,120), (1876,121), (2004,119), (2145,110), (2146,111), (2249,280), (2255,93), (2263,278)) **plus (1837,171,0)**. That bit is in no probe and no model, and it was missing from d29wm3 (joint B13 path, A13/B13 on). Ours had the old shared path ((1874,119), (1876,119), (1940,113), (2264,279)).
  - D1: t6 goes R4(29,25,19) -> (1258,295,2)/(1259,294,2)/(1260,271,2)/(1261,295,2) -> (169,238,2) -> (29,236,2)/(17,276,2)/(13,277,2). Ours (d29wm9) goes (721/723), (1119/1121) -> (13,276)/(20,276)/(21,236)/(23,237).
  - C11: different but board-proven route (unchanged).
- d29wmT = d29wm6b with every D1 and A13/B13-class bit set to t6's value (diagnostic). d29wm10 = d29wm9 (model D1 route) + t6's A13/B13 class: joint B13 path + (1837,171,0), old shared path cleared.
- 14:08 d29wmT echo PASS 3/3, d29wm10 echo PASS 3/3. d29wm10 is left loaded.
### 6z11s LED check (visual, 19 Dec)
d29wm10 (model D1 + t6 A13/B13 class incl. (1837,171,0)): LED1, LED2, LED4 ON. (1837,171,0) is not the answer. Loading d29wmT (all D1/A13/B13-class bits from t6).
### 6z11t LED check (visual, 19 Dec)
d29wmT (d29wm6b + all D1 and A13/B13-class bits from t6): ALL 8 OFF = correct. Since d29wm10 (t6 A13/B13 class + model D1 route) had LED1/2/4 on, the model D1 route both fails D1 and disturbs A13/B13; t6 D1 bits fix both. d29wmT = first 8/8 image (echo PASS).
### 6z11u D29e-10 (D1 from the model, t6 as training data)
- 14:10 t6_echo's D1 route split into hops with our tables. Everything already in the chip-wide table except the IO-tile tail:
  - LE_BUFFER(38,31,10) -> C4(38,27,15) -> C4(38,24,15) -> R4(35,25,18) -> R4(32,25,19) -> R4(29,25,19) -> R4(25,25,19) [(1259,294,2), (1261,295,2)] -> R24(5,25,0) [(1258,295,2), (1260,271,2)] -> R4(1,25,32) [(169,238,2)] -> LI(0,25,14) [(29,236,2)] -> BIM(0,25,13) [(13,277,2), (17,276,2)]
  - The tail split was learned from t6 and matches the LI select pattern of the probes (R4(1,25,31) -> LI14 = (28,237,2), so k+1 is the adjacent bit). Stored in work/d29/hopcodes_t6.json; ioroute.code prefers it over the lumped IO-tile codes. Route bits: work/d29/d1route_t6model.json.
- Two more model fixes:
  - (1837,171,0) is set in all 115 Quartus probes and in t6, and missing from every model build. Quartus sets it in every design; iotile2's subtraction of bits common to all probes removed it. Now added.
  - The probes' own receive-line branch into LAB (38,31) ((1800,71,0), (1842,70,0), (1845,70,0)) is not part of echo4 and is dropped.
- d29wm11 = d29wm6b with the old model D1 route cleared, the model D1 route above, the joint B13 path, (1837,171,0), and no receive-line branch.
  - Offline check against d29wmT (board 8/8 off): D1 and A13/B13 bits identical. The only difference is 2 bits, (1398,125,0)/(1400,101,0), which d29wmT still has: the leftover of the old guessed C16(32,26,0) -> R24(33,31,0) hop, which nothing drives now. It is left out of d29wm11.
- 14:13 d29wm11 echo PASS 3/3, left loaded. regress_ft 22 SAME, regress_emit SAME.
- Culprit:
  - The old model D1 route took Quartus's single-probe detour (C16(32,26,0) -> R24(33,31,0) -> C16(39,15,1) -> R24(16,23,0)). Its driver pair (615,114,2)/(618,131,2) disturbs A13/B13: (615,114,2) alone turned LED1/LED2 on (6z11j).
  - The later row-25 model route (d29wm7/9/10) had the right head but a wrong tail (R4(17,25,19) -> R24(0,25,23) -> LI41, copied from another probe). With it, D1 stayed on and A13/B13 still came on (d29wm10), probably because (1837,171,0) was missing. Not separated further.
  - The A13/B13 single-probe paths shared R24(41,31,0) (6z11c). t6 and the joint probe give B13 its own path.
- Still copied rather than modelled: B1/L3 fill-in bits from the joint probe difference (ledfix_joint.json, lumped per chain); the B13 joint path (taken from the joint probe, with hop codes from the tables); the D1 tail hop split, learned from t6 (one training design).
### 6z11v LED check (visual, 19 Dec)
d29wm11 (model; = d29wmT minus (1398,125,0),(1400,101,0)): LED1, LED2 ON. => those 2 bits are NOT dead leftovers; A13/B13 need them (likely a driver/select on their row-31 path). d29wm11 + the 2 bits = d29wmT (8/8 off).
### 6z11w D29e-11: the A13/B13 "fault" came from the last test byte
- 14:15 echo4's LEDs show the last received byte (6c: "LEDs show the byte afterwards"). tools/uart_test2.py uses a fixed seed (random.seed(7)), and the last byte of the 518-byte stream is **0x06 = 0b00000110**. So after every board.sh echo test, a correct image shows **LED1 + LED2 ON**, all others off. After a plain SRAM load with no traffic, it shows all 8 off.
  - Images loaded by board.sh (echo test last): d29wm2, d29wm3, d29wm4, d29wm5D, d29wm6a, d29wm7, d29wm9, d29wm10, d29wm11. Plain loads: t6_echo, d29wm, d29wm6b, d29wmT. d29q is not an echo design (LEDs = RX level).
  - Re-reading hand checks with this:
    - d29wm2, d29wm3, d29wm4: LED1+LED2 = correct, so all 8 LEDs were right already in d29wm2.
    - d29wm5D: LED6/LED7 on = B1/L3 not added in that image. d29wm6a: LED4 = D1 broken. d29wm6b (plain): LED4 = D1 broken.
    - d29wm7/9/10: LED4 on = wrong D1 tail.
    - d29wm11: LED1+LED2 with LED4 off = **all correct**. d29wmT (plain): all off = correct.
  - (1398,125,0)/(1400,101,0) are not needed (t6 doesn't have them). d29wm11 is final; no d29wm12 is needed.
  - The A13/B13 searches in D29e-2..-9 chased the 0x06 pattern. Their findings still hold as such (shared-wire A13/B13 single-probe routes, the (615,114,2) pair, (1837,171,0) as a baseline bit), but none of them was an A13/B13 fault.
- 14:16 d29wm11 reloaded with a plain SRAM load (no UART traffic) for a final optional look: expect all 8 off.
- How to check LEDs from now on: either a plain load, or after board.sh expect the pattern 0x06 (LED1, LED2).
### 6z11x LED check (visual, 19 Dec)
d29wm11 plain load (no UART traffic): ALL 8 OFF. Confirmed final: echo4 with clock, pin cells and all IO routes (C11, D11, 8 LEDs) from models, echo PASS.

## D34-1. Whole-chip training designs, first batch (2026-12-19, 20:05-20:50)
- Goal: Quartus training designs spread over the whole chip so that every (wire type, offset, position class) is seen in >= 2 designs. New data only in work/d34/; tables shipped by the writer are unchanged.
- Tools (new): work/d34/gen.py NAME SEED NFF NIN NOUT LOCAL makes a random LUT4/FF netlist. A ring keeps every FF alive, the other 3 inputs come from a +-LOCAL index window (LOCAL=0: anywhere), plus about 100 pins with no pin assignment so Quartus spreads them over the sides, and clk on R8. work/d34/run1.sh does gate, map/fit/asm/`cdb --back_annotate=routing` at nice 19, then logs to work/d34/runs.log. work/d34/cov.py measures link-key coverage, using the d28 key per pair, over train_all plus any new dirs (17 s).
- Baseline (the 22 train_all designs, work/d34/cov_before.txt): 47,837 link keys, **9,540 seen in only one design**, 38,297 in >= 2. Destination position classes (type, x, y%4): 1,452, of which 59 are single. Weakest by dst type (keys >= 2 / total): R24 819/1204, C16 770/1255, BLOCK_INPUT_MUX 61/131 (the I/O side), LAB_CLK 94/199, SCLK_TO_ROWCLK_BUF 210/454.
- 20:06 t0 = 4,000 FF, LOCAL=0 (fully random), 101 pins. Map about 1 min, placement 59 s, then the **router did not finish in 34 min**. Killed at 20:43 (own PID) under the 45-min task rule. No new data, so coverage after = baseline.
- Lesson: a fully random netlist is unroutable in reasonable time. The next batches need locality: LOCAL of about 20-200 with mostly short and some long links, or LogicLock regions per group with a few long crossing nets for R24/C16, about 3-6k LEs per design, and a cap on fitter effort (e.g. FITTER_EFFORT "FAST FIT"). Time one design with LOCAL=50 before queuing a batch.

## D34-1b. Local-connection designs with fast fit (2026-12-19, 20:44-21:20)
- gen.py now also writes FITTER_EFFORT "FAST FIT".
- l1 = 4,000 FF, LOCAL=50, seed 11, 101 pins (18 % of the LEs, 66 % of the pins). The full flow (map/fit/asm/cdb) took **45 s**, done 20:44:55, files in work/d34/l1.
- Coverage (cov.py, the 22 train_all designs + l1): link keys 47,837 -> 48,035 (+198 new). Keys seen in one design only 9,540 -> 9,696, keys seen in >= 2 designs 38,297 -> 38,339. Destination position classes 1,452 -> 1,490 (+38), single 59 -> 94. So l1 reaches new places, but each of them needs a second design to confirm it.
- Batch b1-b4 (8-12k FF, LOCAL 20/100/300/1000): it waited in the gate for M010's map/fit/sta from 20:47 to about 21:08. b1 (8,000 FF, LOCAL=20) was still in fast fit after 11 min at 21:20. I stopped my own queue and fitter by PID at the 45-min limit. b2-b4 never started.
- Next: stay at about 4k FF (fit time grows steeply with size), run several seeds and LOCAL values back to back while the heavy slot is free, and add LogicLock-region cross nets for R24/C16.

## D34-1c. 33 small designs back to back (2026-12-19, 22:12-22:47)
- run1.sh gate in night mode: never two Quartus; it may run next to one other heavy job if load < 3 and MemAvailable > 2 GB. gen.py: env XF = share of inputs taken from anywhere (cross-chip nets). Queue work/d34/q.sh (stops when work/d34/STOP exists).
- c101-c133: 4,000 FF, seed = name, LOCAL cycling 20/50/100/300, XF=0.02 on every third design, fast fit, 101 pins left unassigned. **33/33 ok, about 61 s each on average** (22:12-22:46, next to P5's OpenROAD). LogicLock regions are not done yet: XF cross nets were used instead.
- cov.py on train_all (22) + l1 + c101..c133, saved in work/d34/cov_1c.txt:
  - Link keys 47,837 -> **51,412** (+3,575). Seen in >= 2 designs 38,297 -> **40,552** (+2,255). Single 9,540 -> 10,860, because the new keys mostly have 1-2 probes.
  - Destination position classes 1,452 -> **1,551** (+99). Single 59 -> 58.
  - Keys seen in >= 2 designs per destination type: BLOCK_INPUT_MUX (I/O) 61 -> 462 (total keys 131 -> 804), R24 819 -> 1,174, C16 770 -> 1,227, LOCAL_INTERCONNECT 14,505 -> 14,862, C4 10,083 -> 10,363, R4 9,667 -> 9,900.
  - Clock links did not change (LAB_CLK, SCLK_TO_ROWCLK_BUF, BLK_CLK_*): all designs use the same single clock.
- Next: more seeds at XF 0.02-0.05, LogicLock regions, more clocks/PLL for clock-tree coverage, then D34-2 (rebuild the writer's tables from train_all + work/d34).

## D34-2a. Route-code table rebuild with confirmed/single status (2026-12-20, 16:13-16:35) — blocked on compressed rbfs
- work/d34/pack_d34.py OUT.tab learns the chip-wide table (bulk_predict.codes/keys, the same table ioroute.py and the writer's iocodes.tab are built from) and records, per key, the designs it was seen in and the codes seen. Status: C = one code in >= 2 designs, S = one design only, X = codes disagree. It writes cyc4re_mistral/models/routecodes_d34.tab (new file; longwire.tab, iocodes.tab and c4data are untouched; 1 min 40 s).
- **Blocker:** all 34 work/d34 designs (l1, c101-c133) have *compressed* top.rbf files (246 KB instead of 718,569 bytes): gen.py lacked ON_CHIP_BITSTREAM_DECOMPRESSION OFF, which the old designs set. Their rcf files are fine (D34-1c link coverage stands), but the code bits cannot be read. The .sof files were kept, but their data is not a plain copy of the rbf, so they cannot be converted without Quartus. Fixed: gen.py now writes the setting. work/d34/sof2rbf.sh DIR... runs `quartus_cpf -c -o bitstream_compression=off top.sof top.rbf` (seconds each, gated, keeps top_c.rbf). That is a Quartus step, so it is left for the next task. pack_d34.py skips designs without an uncompressed rbf, so this run used the 22 old designs only.
- Old table, finest-level keys (C / S / X): C16 1601/661/7, C4 14101/916/74, LOCAL_INTERCONNECT 16713/732/1, R24 1479/527/95, R4 7483/555/0. New = old until the rbfs are converted.
- The 44 hand-listed echo I/O bits (echo4_wm11.tab SET/CLEAR lines) are 38 distinct bits. **23 of them are already produced by a confirmed (C) chip-table code** of a hop in iocodes.tab (old data): the jB13 joint path, the D1 R24/C16 bits, and the LED R4 bits. The rest (the D11 input-used pair, IO-tile bits, the always-set bit) need IO-tile codes, which are not in this table. For R24 destinations the check used the chip table, not R24C.
- **D34-2a update (2026-12-20, 16:19-16:30): blocker cleared.** sof2rbf.sh converted all 34 designs (waited for M010's quartus_map, then about 1 s each). All 34 top.rbf files are 718,569 bytes. pack_d34.py rerun (1 min 50 s, log work/d34/pack_d34.log), table committed locally in cyc4re_mistral b07780c (tools/pack_d34.py, models/routecodes_d34.tab, 22 old + 34 new designs). Finest-level keys, confirmed / single / conflict, old -> new:
  - C16 1601/661/7 -> **2095**/723/20
  - C4 14101/916/74 -> **14259**/1023/74
  - LOCAL_INTERCONNECT 16713/732/1 -> 16738/731/1
  - R24 1479/527/95 -> **1931**/433/118
  - R4 7483/555/0 -> **7568**/627/0
  - Total confirmed 41,377 -> 42,591 (+1,214). Conflicts rose for R24 (+23) and C16 (+13): the long-wire codes the chip table cannot separate (the R24C/half-B code tables exist for these).
- Echo bits: 22 of 38 now come from a confirmed code (23 before). (376,153,1) was gained. (615,114,2) and (618,131,2), from R24(16,23,0)->R24(0,23,21), were lost because the new designs show a second code for that key. These are R24 destinations, which the writer takes from R24C anyway.

## D34-2b. Switching the C++ writer to the D34-trained tables: bit-identity check (2026-12-20, 17:01-17:13)
- The writer reads learned route codes from exactly two files: models/longwire.tab (R24C/B27/C16 index, built by bulk_board from the training list) and models/iocodes.tab (IO hop codes, ioroute.code over bulk_predict.learn). C4/R4/LOCAL codes come from the plan, not from a table. Both files can be swapped by env (C4LONGWIRE, C4IOCODES), so no code change was needed.
- Copies built in cyc4re_mistral (commit, local only): d34/longwire_pack_d34.py makes models/longwire_d34.tab (training = work/d34/train_d34.txt = train_all + 34 d34 designs; R24C/B27 rows still come from f27_rows*.json; 21 s). d34/ioroute_pack_d34.py makes models/iocodes_d34.tab (train.txt + 34 d34 designs; 29 s). The old pack reproduces the shipped iocodes.tab byte for byte. Differences from the shipped files: iocodes 3 of 712 hops (R24->C16 codes); longwire.tab about 6,100 diff lines (the C16 index grows).
- d34/switch_check.sh (2.5 s) emits every build with the shipped tables and with the copies, then compares bit by bit:
  - echo4, echo4_cm_io, echo6_npEs1, echo6_f6s4_cm, echo30_s1/s2/s3, cnt12u_c12s1, cnt12u_c12s2_cm, D31c_Zctrl_npEz1: **all identical, 0 bits**.
  - d29wm11 (recipe echo4_wm11): identical, and identical to the board-proven work/d29wm11_open.rbf.
  - Note: cnt12u_c12s2_cm (--clock-model) has the same sha as c12s1, as in cxx_emit_check. These builds use no R24/C16, so longwire is not exercised; the 3 changed IO hops are not in wm11's routes.
- Chain images (longwire-test on the 10 longwire_check plans d26c2..d27i, 23,548 bits): **all BIT lines identical**. The only difference is in d27i: the C16 code lookup for hop 144 is now found (old table "none", new table a code). This is a lookup report line, not an emitted bit; the bit comes from the plan in both cases.
- Switching the default would need: (1) move longwire_d34.tab/iocodes_d34.tab to longwire.tab/iocodes.tab, or point d31h/longwire_pack.py and ioroute_pack.py at train_d34.txt and regenerate; (2) refresh the Python references: cyc4re work/d29/ioroute.py reads work/bulk_board/train.txt and bulk_board.py reads train_all.txt, so longwire_check/ioroute_check/wm_check would report DIFFER until those lists include the d34 designs too; (3) make test plus the switch check; (4) a board test of a build that uses a changed C16/IO code (none of today's references do).

## D34-2c. D34-trained tables are now the writer's default; board check of a new C16 code (2026-12-20, 17:20-17:36)
- cyc4re_mistral: models/longwire.tab and models/iocodes.tab are now the D34-trained tables. The old ones are kept as *_pre_d34.tab. d31h/longwire_pack.py and longwire_dump.py read work/d34/train_d34.txt (train_all + 34 d34 designs). d31h/ioroute_pack.py, ioroute_dump.py and wm_check.sh set IOROUTE_TRAIN=work/d34/train_io_d34.txt (train.txt + 34 d34 designs). work/d29/ioroute.py reads that env (default unchanged: work/bulk_board/train.txt). Both packers regenerate the installed tables. The longwire line order needs PYTHONHASHSEED=0 (same set either way); longwire_d34.tab was synced to the default.
- `make test` (8 min 11 s): **all checks pass**, including longwire_check (23,548 bits + 300 lookups), ioroute_check (116 routes, 3,740 bits), wm_check, cxx_emit_check (10 + d29wm11, the latter identical to the board image) and emit_branch_check. d34/switch_check.sh: all identical.
- New code on the board: in the d27i chain image the hop R24(17,28,0)->C16(16,12,1) has code (12,48),(15,35) = absolute bits (580,168,1),(583,181,1). The pre-D34 table had no code for it ("none"); the D34 table gives exactly the bits the board-proven image carries.
  - A rebuild of chain3 with D34 training (work/d34c_open.rbf, 21/21 hops, Quartus legality not checked) chose only C16 codes that the old table already had, so it was not used as the test image.
- Board (SRAM load via openFPGALoader, DE0 + its FT232, t6_echo baseline before and after each image; log work/logs/d34_2c_board.txt, 17:34-17:36):
  - **d34t** (= d27i, bits equal to what the D34-table writer emits): **PASS 3/3** (received 518).
  - **d34z** (control: the two bits of that C16 code cleared): **FAIL 3/3** (received 0).
  - Baselines PASS throughout. The board was left on t6_echo, so the LEDs show the last UART byte 0x06 (LED1+LED2).

## D34-2d. Echo image: hand-listed I/O bits replaced by table hop codes (2026-12-20, 17:37-17:56)
- C++ writer (cyc4re_mistral libcyclone4/emit.cc): new recipe ops `HOPSET` / `HOPCLR ut ux uy ui vt vx vy vi` set or clear one hop's code from models/iocodes.tab (error if the hop has no code). d34/mk_wm11t.py rewrites the recipe: in each hand SET/CLEAR group, every iocodes hop whose whole code lies inside the group's bits replaces those bits.
- Result: **22 of the 44 hand lines** are now 12 hop ops:
  - jB13 joint path: 6 bits, 4 HOPSET (LE_BUFFER(38,31,6)->R4(39,31,3)->R4(43,31,5)->R4(47,31,8)->C4(49,32,6)).
  - jB13 guessed bits: 2 bits, 1 HOPCLR.
  - Old D1 route: 11 bits, 5 HOPCLR (R24/C16 hops).
  - RX branch: 3 bits, 2 HOPCLR.
  - The image is **bit-identical to work/d29wm11_open.rbf** (sha 4f81bedc4238).
- **22 remain hand-listed:** D11 "input used" 2, ledfix_joint 11, D1 old route 4, jB13 joint 2, jB13 guessed 2, baseline 1. Why they stay: no iocodes hop code lies inside these bits. The pin-model bits (D11, baseline) are not hop codes at all. ledfix_joint and the rest are IO-tile or partial bits: e.g. (376,153,1) has a confirmed chip-table code, but the iocodes hop code that contains it carries other bits too.
- Default: recipe echo4_wm11 is now the table version; the old one is kept as echo4_wm11_hand.{tab,hops}. `make test` (5 min 56 s): all pass, including cxx_emit_check "ALL 10 + d29wm11 IDENTICAL".
- Board (SRAM, DE0 FT232 checked first, t6_echo baseline before and after; log work/logs/d34_2d_board.txt):
  - **d34e** (table-built echo, = d29wm11 bits): **PASS 3/3**.
  - Control **d34f** (one table bit (1874,120,0) of hop LE_BUFFER(38,31,6)->R4(39,31,3) cleared): UART **PASS 3/3**, as expected. The table SET bits all lie on the B13/LED2 route; no table bit is on the UART path. So the control can only show on the LEDs: after its echo (last byte 0x06) LED2 should be off (correct image: LED1+LED2). d34f was left loaded for that visual check.

### D34-2d LED re-check (visual, 20 Dec ~17:55)
d34f (control) after the earlier echo test: all 8 LEDs on. Reloaded d34f + one 0x06 byte (echo returned 0x00): all 8 on. Reloaded d34e (correct, 4f81bedc) + one 0x06 byte (echo 0x00): all 8 on too. So a single byte right after load does not reproduce the board.sh state (LED1+LED2); the LED comparison is inconclusive. Redo with the full board.sh echo run for each image before reading LEDs.

### D34-2d LED redo (visual, 20 Dec ~17:58, full 9600-baud uart_test2 run before each reading)
Earlier quick check was invalid: single byte sent at 115200, test runs at 9600.
- d34e (correct, 4f81bedc): echo 518/518 PASS, last byte 0x06 -> LED1+LED2 on (method proven).
- d34f (control, table bit (1874,120,0) of LE_BUFFER(38,31,6)->R4(39,31,3) cleared): echo 518/518 PASS -> LED1+LED2 on, same as correct.
=> clearing that one bit has no visible effect on LED2: the bit is redundant for this route (or the LED path is driven another way). The control does not test the table bits. Next: a design that sends UART through those LED2-route hops (D34-2e), and/or clear the whole hop code instead of one bit.

## D34-2e. UART echo routed through the table hops of D34-2d: board PASS, whole-hop control FAIL (2026-12-20, 17:58-18:05)
- Design work/d34/loop: D11 (rx) -> FF r3 at (38,31) -> pad B13 through `cycloneive_io_obuf` (OE from a register) -> the same pad read back through `cycloneive_io_ibuf` -> FF r0 at (38,32) -> C11 (tx). With a plain inout, or with (* keep *), Quartus folds the pad loop into an internal net; the explicit IO buffer primitives keep it.
- The r3 -> pad net was forced via top.rcf onto the D34-2d hops LE_BUFFER(38,31,6) -> R4(39,31,3) -> R4(43,31,5) -> R4(47,31,8) -> C4(49,32,6) -> LI/BIM(50,34,14). Quartus fit legal, so the echo signal now passes through exactly these 4 table hops.
- Table code: libcyclone4 route_bits for the 4 hops (via ioroute-test ROUTE input, the same composer that the recipe op HOPSET calls) gives 6 bits: (1874,120,0) (1876,121,0) (2004,119,0) (2145,110,0) (2146,111,0) (2255,93,0). All 6 are 1 in Quartus's image.
- Images:
  - **d34l**: the Quartus image with those 6 bits cleared and then set from the table code. Byte-identical to Quartus's image (work/d34lq_open.rbf).
  - **d34lz** (control): the whole code of hop R4(43,31,5)->R4(47,31,8) cleared (2 bits).
- Board (SRAM, DE0 FT232 checked first, t6_echo baseline before and after, uart_test2.py at 9600 baud; log work/logs/d34_2e_board.txt, 18:03-18:05):
  - **d34l PASS 3/3** (received 518).
  - **d34lz FAIL 3/3** (received 0).
  - Baselines PASS. The board was left on t6_echo.
- Conclusion: the D34-2d table hop codes carry a live UART signal; a wrong (missing) code breaks the echo.

## D34-2f. Pin-model bits into the C++ I/O model; the remaining hand lines classified (2026-12-20, 18:08-18:20)
- libcyclone4/io.{h,cc}: `c4io::input_used(d, {"D11"})` sets the 2 input-used CRAM bits (2306,295,0) and (2309,295,0): present in all 46 probes that use D11, absent otherwise (NOTES 6z8). `c4io::io_baseline(d)` sets (1837,171,0), present in all 115 I/O probes. emit calls both with --io-model when a recipe is given (the same gate as out_used), so builds without a recipe are unchanged. The 3 SET lines are removed from the recipe.
- Redundant lines found by single-line and grouped removal (each emit 0.2 s, compared with d29wm11):
  - SET 615/618/1398/1400 "ledfix_joint" and the later CLEAR of the same 4 bits ("d1route old") cancel out.
  - SET 2249/2263 were listed twice (ledfix and jB13).
  - CLEAR 1940,113 and 2264,279 are no-ops: a recipe CLEAR only removes bits from the recipe set, and nothing in the set had them.
  - These 12 lines were removed.
- echo4_wm11 now has **7 hand lines** (from 44 at the start of D34-2d). Image **bit-identical to d29wm11** (sha 4f81bedc4238). `make test` passes (all checks; cxx_emit_check rerun after the trim: ALL 10 + d29wm11 IDENTICAL). Board (SRAM, FT232 checked, t6_echo baseline before/after, 9600 baud): **d34g PASS 3/3** (log work/logs/d34_2f_board.txt).
- What remains, for D34-2g:
  - SET (2249,280,0), (2263,278,0), (2266,279,0): **I/O-tile config / partial hop codes** at the B13 tile (column 50, IO rows, byte >= 270). (2263,278,0) is one bit of the iocodes hops C4(49,33,4)->LI(50,34,13) (4 bits) and LI(50,34,13)->BIM(50,34,14) (2 bits). (2266,279,0) is part of C4(49,31,2)->LI(50,34,11) and LI(50,34,11/17)->BIM(50,34,14). (2249,280,0) is in no hop code: likely a B13 output-cell config bit (the BIM select of the joint route).
  - SET (376,153,1), (379,186,1): **partial hop codes** (core rows). No iocodes hop contains them, but the D34 chip table has a confirmed code for R4(9,28,31)->R24(0,28,18) / R4(9,28,25)->R24(0,28,18) that does (D34-2a list). The LED route uses part of it.
  - SET (1049,126,5), (1051,127,5): **unexplained**. Core rows, in no iocodes hop and in no confirmed chip-table code. Next: look them up in routecodes_d34.tab by absolute position.

## D34-2g. The last 7 hand lines of echo4_wm11 explained (2026-12-20, 19:28-19:48; analysis only, no code change)
- Tool: work/d34/bitwho.py. For each bit it lists the 115 I/O probes (work/d29/iop_*) where the bit is 1, and the rcf edges present in all of them but in few others. Per-hop checks used ioroute internals (IOROUTE_TRAIN = D34 list).
- **(c) (376,153,1) + (379,186,1) = the full chip-table code of R4(9,28,31) -> R24(0,28,18)** (B1/LED route). The D34 table has key (R24,0,lvl0,(-13,0),R4,22,0,31) with one code ((-23,63),(-20,30)), seen 7 times; absbits gives exactly these 2 bits. It is not a partial code. iocodes.tab lacks it because ioroute._code sends every hop whose destination is at x = 0 to the left-IO-column table (iotile.json). That gives this hop, R24->LI and LI->BIM the same lumped code (17,192,1),(22,189,1),(23,189,1). Fix for 2h: in ioroute._code, for a destination R24 at x = 0 fed by a core wire, use the chip/R24 code first, then the IO-tile code. Then iop_JOINT's route yields both bits and the 2 SET lines go.
- **(d) (1049,126,5) + (1051,127,5) = the mux code of R4(23,10,19) -> R4(19,10,22)** (L3/LED route r8 along row 10). Evidence: on in 8/8 probes with that route, 0/107 without. R4 index >= 17 has its mux in frames 13..15 of the column three to the right, x = 22, which is the M9K column. bulk_mux.CB has no base for column 22 (CB[21] = 743, CB[23] = 1071), so place() raises KeyError(22) and ioroute falls back to the probe-difference code (work/d29/probecodes.json), which is wrong: (685,94,5),(687,115,5),(688,103,5). The chip table itself has a confirmed code ((0,1),(2,0)) for the key, seen 72 times. The 2 bits sit 22 and 20 frames before CB[23], i.e. the mux frames counted from the right edge of the M9K column. Fix for 2h: give place() the right-edge rule for R4 muxes in memory columns (the 6v C4 note already counts C4 muxes from the LAB on the right); then this hop gets its table code and the probe-code fallback goes.
- **(a)/(b) (2263,278,0), (2266,279,0), (2249,280,0) = B13 IO-tile bits of the joint route's entry C4(49,32,6) -> LI(50,34,14) -> BIM(50,34,14).** Both hops are "U" (no code) in iocodes.tab. All 3 bits are on in all 7 probes that use these hops.
  - 2249 is on in no other probe (0/108). So it is not a pin-model bit (other B13 probes do not set it); it belongs to this route's code.
  - 2263 and 2266 are also on in 2 and 5 other B13 probes. They are shared by several LI(50,34,*) -> BIM select codes, which is why they also appear as single bits of other iocodes hops.
  - Fix for 2h: learn the LI(50,34,14) mux + BIM select code from these 7 probes (iotile.py style) as one entry, {2249, 2263, 2266} if nothing else is common. Then the 3 SET lines become two HOP codes in the JOINT route.
- Result: all 7 remaining lines have a cause: 2 chip codes hidden by the x = 0 IO branch, 2 chip codes lost to the missing M9K column base, and 3 bits of an unlearned IO-tile hop. None is unexplained. No code was changed in 2g (each fix regenerates iocodes.tab and must keep d29wm11 identical, which is the D34-2h step), so the recipe, make test and d29wm11 are unchanged from 2f.

## D34-2h. The three D34-2g fixes applied; echo4_wm11 has no hand-listed bits (2026-12-20, 19:50-20:12)
- work/d29/ioroute.py:
  1. A core R4/C4 wire into an R24 at x = 0 now takes its mux code from the chip table first (finest canonical key, one code, seen >= 2 times), and only then the left-IO-column table. C16/R24 sources stay on the old path: in a first try with them included, C16(5,0,3)->R24(0,10,15) and R24(6,26,0)->R24(0,26,15) were not confirmed by their probes.
  2. absbits: an R4 mux of index >= 17 that falls into the M9K column x = 22 is placed from column 23's base (CB[23] - 35, i.e. counted from the right edge). It is limited to the index >= 17 frames 13..15: applying it to R4(22,28,2)'s own mux (index 2) gave a code that its probe does not show.
  3. IOT_D34H: LI(50,34,14) -> BIM(50,34,14) = {(2249,280,0), (2263,278,0), (2266,279,0)}. All 3 bits are on in all 7 iop probes that use the hop; (2249,280,0) in no other probe.
- iocodes.tab regenerated (d31h/ioroute_pack.py): **15 hops changed**: 13 from fix 1, 1 from fix 2 (R4(23,10,19)->R4(19,10,22): (685,94,5),(687,115,5),(688,103,5) -> (1049,126,5),(1051,127,5)), 1 from fix 3 (U -> H). 705 hop codes, 7 unknown. **Each changed code is fully set in every iop probe that uses the hop: 15/15 confirmed, 0 contradicted** (probe counts 1-12 per hop).
- The 7 SET lines are removed from echo4_wm11: **0 hand-listed SET/CLEAR lines left** (44 at the start of D34-2d). Image **bit-identical to d29wm11** (sha 4f81bedc4238). `make test`: all pass. d34/switch_check.sh: all identical, after refreshing iocodes_d34.tab to the new default; against the stale 2b copy, only d29wm11 differed (58 bits, the removed SETs).
- Board (SRAM, FT232 checked first, t6_echo baseline before/after, 9600 baud; log work/logs/d34_2h_board.txt): **d34h PASS 3/3**. The board was left on t6_echo.

## D34-2j. Second design: echo through 3 far-apart registers, built from our route tables (2026-12-20, 20:07-20:16)
- Design work/d34/far: D11 -> r1 at (12,5) -> r2 at (30,20) -> r3 at (45,8) -> r0 at (38,32) -> C11. The pins are the echo pins, but every wire is new: Quartus used R24, C16, long C4 runs and corner/edge wires. One Quartus fit, 26 s.
- work/d34/farbuild.py: for each of the 29 non-clock hops in Quartus's rcf, our code from ioroute.code (the iocodes.tab composer: chip table, R24 at x = 0, IO tile) is compared with Quartus's bits in the destination's mux block. Image: each core mux block is wiped and our code written; hops without a code keep Quartus's bits.
- Result:
  - **18 hops with a code**: 33 bits matched, 1 bit missing in Quartus, 0 extra. The missing bit is C4(38,33,1)->LI(39,34,10): our 4-bit IO-tile code has one bit Quartus does not set here.
  - **11 hops with no code**:
    - 2 are clock-enable/LAB control (BLK_CLK_BUF -> BLK_CLK_LIM -> LI -> LAB_CONTROL_MUX), not route-table hops.
    - 9 are long wires and edge cases that ioroute does not cover: R24->R24, R24->C16, C16->C16, C16->R4, R4->C16, R4(42,8,20)->R4(39,8,18), LE_BUFFER(12,5,6)->C4(12,1,50) (edge-renumbered C4 at row 1) and C4(12,1,50)->R24(13,3,0). The long-wire ones are in longwire.tab (R24C, C16 index, bulk_board), which iocodes/ioroute do not use.
  - Image vs Quartus: 4 bits differ (the 1 extra code bit + CRC).
- Board (SRAM, port free and no loader running before the start, t6_echo baseline before/after, 9600 baud; log work/logs/d34_2j_board.txt):
  - **d34j PASS 3/3**.
  - Control **d34jz** (whole code of hop LE_BUFFER(45,8,2)->R4(42,8,20) cleared): **FAIL 3/3** (received 0).
  - The board was left on t6_echo.
- So the table codes we have hold on a second, far-apart design, but the composer used for I/O routes does not yet cover long wires. Next (2k): let ioroute.code fall back to the longwire.tab lookups (R24C / C16 index) and the bulk_predict canon for edge-renumbered wires, rerun farbuild until there are 0 no-code route hops, then board-test again.

## D34-2k. Long-wire and memory-column hops in the route model; far echo from tables (2026-12-20, 20:15-20:28)
- work/d29/ioroute.py:
  - Fallback (IOROUTE_FALLBACK=0 disables): when no other rule gives a code, use the finest seen chip-table key (canonical names, any level) if it has exactly one code seen >= 2 times, without frame -27 bits. R24 destinations try R24C first, then this fallback.
  - absbits: a mux whose frames are >= 12 (the right-side muxes) and that falls in a column with no LAB base (M9K x = 22, and x = 42) is placed from the next column's base - 35. This generalises the 2h rule, and it now also covers absolute-frame codes (C16).
- Far design (farbuild.py, 29 non-clock hops): no-code hops 11 -> **7**. Bits **39 matched, 0 extra**, 1 bit in our code but not in Quartus's image. Newly coded and matching Quartus: C16(42,9,0)->C16(42,25,0), C16(42,25,0)->R4(39,32,33), R4(39,8,18)->C16(42,9,0), R4(42,8,20)->R4(39,8,18) (all at the x = 42 column).
- Still without a code:
  - Clock enable: BLK_CLK_BUF->BLK_CLK_LIM->LI(38,32,8)->LAB_CONTROL_MUX (3 hops). This is LAB control setting, not a route; the clock/LAB models do not cover it yet.
  - Edge/JTAG cases: LE_BUFFER(12,5,6)->C4(12,1,50) and C4(12,1,50)->R24(13,3,0) (edge-renumbered C4 at row 1; its finest key has conflicting codes); R24(27,21,0)->R24(9,21,14) and R24(9,21,14)->C16(11,5,1) (R24 index 14 at x = 9 inside the JTAG rows 18-21: place() gives no position).
- The bit in our code but not in Quartus's image: C4(38,33,1)->LI(39,34,10) has the 4-bit IO-tile code (1875,289,0),(1876,289,0),(1892,290,0),(1894,291,0), and Quartus does not set (1875,289,0) here. No iop probe uses this hop, so the code is a lumped IO-tile entry that cannot be checked yet; it needs a probe with this exact hop. It did not affect the board.
- iocodes.tab regenerated: **3 hops changed** (C4(24,13,1)->C16(24,0,4) and R4(13,30,17)->R4(10,30,20) went from no code to a code; R4(14,32,20)->R4(10,32,22) changed code). 707 codes, 5 unknown. **All 3 confirmed by the iop probes that use them** (0 contradicted). d29wm11 bit-identical. `make test` all pass; switch_check all identical (iocodes_d34.tab refreshed).
- Board (SRAM, FT232 checked, t6_echo baseline before/after, 9600 baud; log work/logs/d34_2k_board.txt):
  - **d34k PASS 3/3**.
  - Control **d34kz** (code of R4(42,8,20)->R4(39,8,18) cleared; this is one of the new x = 42 codes): **FAIL 3/3**.
  - The board was left on t6_echo.

## D34-2l. LAB clock-enable path learned; far design down to 5 hops without a code (2026-12-20, 20:54-21:08; no Quartus, no board)
- work/d34/labctl.py (20 s) learns, from the 56 training designs (train_d34), the mux bits of the LAB control nodes BLK_CLK_LIM i and LAB_CONTROL_MUX i, and of LI lines fed by BLK_CLK_LIM. Same rule as bulk_mux: a bit belongs to the node when it is 0 at every sampled LAB where the node is unused; the code of src -> node = the bits set at every LAB where the node is fed by that source. Output work/d34/labctl.json (relative frame/line in the LAB window).
  - Examples: LI(x,y,8)->LAB_CONTROL_MUX(x,y,1) = (-8,30),(-2,31), 257 uses in 48 designs. LI 30->LCM 1 = (-10,31),(-2,31), 323 uses in 52 designs.
  - BLK_CLK_BUF i -> BLK_CLK_LIM i has an empty code (fixed connection, nothing to set).
- work/d29/ioroute.py: LABCTL lookup for these hop types, used only for entries seen in >= 5 designs. The LI(38,32,8) <- BLK_CLK_LIM(38,32,5) entry, (11,35) seen in 3 designs, was not confirmed by the far design (Quartus has no bit in that LI mux block there), so it stays unused.
- Far design (farbuild.py): no-code hops 7 -> **5**. Bits **41 matched, 0 extra**, and the 1 bit of 2k that is in our code but not in Quartus's image (IO-tile C4(38,33,1)->LI(39,34,10)) remains. LI(38,32,8)->LAB_CONTROL_MUX(38,32,1) now matches Quartus (2/2); BLK_CLK_BUF->BLK_CLK_LIM is known to need no bits.
- Still without a code (5): BLK_CLK_LIM(38,32,5)->LI(38,32,8) (see above), the edge-renumbered C4(12,1,50) in and out (2), and the R24 index 14 hops inside the JTAG rows (2). The JTAG-row R24 position rule and the C4(12,1,50) code conflict were not reached in this step.
- iocodes.tab regenerated: **unchanged** (no iop probe uses a LAB clock enable). d29wm11 bit-identical. `make test` all pass; switch_check all identical.
- Board test of the new far image: **pending** (the DE0 is in use by M010).

## D34-2l-b. R24 wires renumbered inside the JTAG rows (2026-12-20, 21:07-21:22; no Quartus, no board)
- Inside the JTAG rows 18-21, Quartus names R24 wires (9, y, i) with i > 0. Their mux does not sit at x = 9. work/d34/nodebits.py and work/d34/jtagr24.py (14 s) take, per (node, source) seen in >= 2 training designs, the bits common to those designs and absent wherever the node is undriven, restricted to an R24 mux block (frames CB[X]-23..-20).
- Every such node gives a clean 2-bit half-A code (-23,p),(-21 or -20,30) at a single column X. The mux column follows a fixed pattern: X = 2i + c with c = -3 (rows 20/21), -2 (row 19), 0 (row 18, i >= 14; 18,12 -> 24). Examples: 21,14 -> 27; 20,15 -> 29; 19,16 -> 32; 18,16 -> 32.
  - 20 (y,i) entries, no column conflicts, work/d34/jtagr24.json.
  - Example codes for R24(9,21,14): from R24 dx = 18 -> (-23,14),(-21,30) (3 designs); from R4(dx 17, idx 32) -> (-23,67),(-20,30) (5); from R4 idx 0 -> (-23,-2),(-21,30) (4).
- work/d29/ioroute.py: a JTAG-row R24 destination takes its code from JR24 (per source type, dx, dy, index).
- Far design: **R24(27,21,0) -> R24(9,21,14) now matches Quartus 2/2**. No-code hops 5 -> **4**. Bits **43 matched, 0 extra**, and the 1 IO-tile bit of 2k that is in our code but not in Quartus's image remains.
- Still open:
  - R24(9,21,14) as a source into C16(11,5,1): the chip table has no key for it, under either name tried (start x = 9 index 0, or the mux column). It needs the source side of the same renumbering learned from the training routes.
  - C4(12,1,50) (edge-renumbered C4 at row 1; finest key conflicting): not reached.
  - BLK_CLK_LIM -> LI(38,32,8): the 3-design entry contradicts the far design.
- iocodes.tab regenerated: **unchanged** (no iop probe uses these R24s). d29wm11 bit-identical; `make test` all pass; switch_check all identical.
- Board test of the far images: still pending (the DE0 is reserved for M010).
- **Board, D34-2l-b far images** (SRAM, no loader running and /dev/ttyUSB0 free before the start, t6_echo baseline before/after each image, 9600 baud; log work/logs/d34_2lb_board.txt):
  - **d34lb** (2l-b tables): **PASS 3/3**. Its sha 29d53d67 is the same as d34j/d34k, because every code matches Quartus, so this also covers the d34k/d34l state.
  - Control **d34lbz** (code of the new JTAG-row hop R24(27,21,0)->R24(9,21,14) cleared): **FAIL 3/3** (received 0).
  - Control **d34lbc** (code of the new LAB-control hop LI(38,32,8)->LAB_CONTROL_MUX(38,32,1) cleared): **FAIL 3/3** (received 0). This control mux drives the TX register (38,32), so with its select cleared the echo stops.
  - The board was left on t6_echo.

## D34-2l-c. JTAG-row R24 wires as a source (2026-12-21, 09:05-09:20; no Quartus, no board)
- work/d34/jtagsrc.py (1 min) collects the codes of training hops whose source is an R24 (9, y 18..21, i > 0). There are 396 keys, but few repeat at one exact position, and the far hop R24(9,21,14) -> C16(11,5,1) has no training sample.
- Source naming, found from the data: for 9 C16 destinations fed by such a wire, search for the start column S of a normal R24(S,y,0) whose general-table key gives the same code. 7 of 9 have a unique S, and it is **S = X - 24**, with X the mux column from 2l-b: (21,15) X 29 -> S 5; (21,16) 31 -> 7; (20,13) 25 -> 1; (20,16) 31 -> 7; (20,17) 33 -> 9; (18,12) 24 -> 0; (21,14) 27 -> 3. So the renumbered wire is the normal R24 that starts 24 columns left of its mux. The 2 without a match are (21,12), where S = -1 is off the chip edge, and (21,23), where index 23 is outside the 2l-b pattern.
- work/d29/ioroute.py: as a source, a JTAG-row R24 with X - 24 >= 0 is looked up as R24(X-24, y, 0).
- Far design: **R24(9,21,14) -> C16(11,5,1) now matches Quartus 2/2**. No-code hops 4 -> **3**. Bits **45 matched, 0 extra**, and the 1 IO-tile bit that is in our code but not in Quartus's image remains. iocodes.tab regenerated: **unchanged**. d29wm11 bit-identical.
- `make test` all pass; switch_check all identical.

## D34-2l-d. Chip-edge wire C4(12,1,50) (2026-12-21, 09:26-09:50; no Quartus, no board)
- **C4(12,1,50) -> R24(13,3,0) now has a code.** The general table already held a single code, ((-23,55),(-20,30)), seen in 2 designs. absbits failed with KeyError 13 because x = 13 is a non-LAB column with no CB base and the mux frames are negative, which the left-side case of the 2h/2k rule did not cover. Fix in work/d29/ioroute.py: a left-side mux (all frames < 0) of a **bottom-edge R24 (y <= 3)** in a non-LAB column is counted from the previous column, CB[x-1] + 35.
- A first version without the R24/y <= 3 restriction changed 5 iocodes.tab entries and broke d29wm11 (bytes differed). That version was rejected, and the narrowed rule leaves iocodes.tab unchanged.
- **LE_BUFFER(12,5,6) -> C4(12,1,50) still has no code.** The training set has no key at all for C4 index 50 fed by LE_BUFFER index 6 at dx 0. The codes are not conflicting; there is simply no sample. A training design with a bottom-edge LAB driving C4 index 50 downward is needed (a D34-1-style Quartus run).
- Far design: no-code hops 3 -> **2** (BLK_CLK_LIM(38,32,5) -> LOCAL and the LE_BUFFER hop above). Bits **47 matched, 0 extra**, and 1 IO-tile bit remains in the lumped code. d29wm11 bit-identical.
- `make test` all pass (0 DIFFER/FAIL); switch_check all identical.

## D34-2n. Far design rebuilt from the 2l-d tables; board echo (2026-12-21)
- farbuild.py rebuild of the far design (image d34ln, sha 9001ec12; byte-identical to the 2l-d image d34ld): 29 non-clock hops, **27 hops written from tables** (1 of them is a zero-bit fixed connection), 2 hops keep their Quartus bits (LE_BUFFER(12,5,6)->C4(12,1,50), BLK_CLK_LIM(38,32,5)->LOCAL). The tables write **48 config bits**: 47 equal to Quartus's bits, 1 IO-tile bit (lumped code of C4(38,33,1)->LI(39,34,10)) that Quartus does not set; 0 extra. The rest of the image is Quartus's (4 bits differ from the Quartus image, CRC bits included).
- d29wm11 emits bit-identical; `make test` all pass (0 DIFFER/FAIL, builds and emit branches ALL IDENTICAL).
- Board (SRAM only, FT232 free, no loader running, t6_echo baseline before/after, 9600 baud, 518 bytes x 3 runs; log work/logs/d34_2ln_board.txt):
  - **d34ln PASS 3/3**.
  - Control **d34lnz** (code of the 2l-d hop C4(12,1,50)->R24(13,3,0) cleared): **FAIL 3/3** (received 0).
  - t6_echo baseline PASS before and after. The board was left on t6_echo.
- Open: the two remaining hops need a training sample (bottom-edge LAB driving C4 index 50; BLK_CLK_LIM -> LI).

## D34-2o. BLK_CLK_LIM -> LI: no contradiction, the far-design check was the artifact (2026-12-21; no Quartus, no board)
- Samples: 22 LAB/LI instances of BLK_CLK_LIM(5) -> LI(8) in the fcz, m10 and m10b designs (LABs x 28..52, y 9..28, both column parities, rows 9..28) plus the far design (38,32). **All 23 set (11,35)** (window relative to CB[x], line relative to the LAB row). Other indexes follow the same pattern: LIM4 -> LI8 (12,35), LIM3 -> LI8 (13,35), LIM1 -> LI7 (12,30), LIM2 -> LI7 (13,30); no column-parity, row or LI-index dependence was found.
- labctl.json listed the (11,35) entry with only 3 designs because the 56-design list train_d34 contains few of these LABs; ioroute.py required >= 5 designs, so the entry was not used.
- Why it looked contradicted: farbuild.py compared the code against the generic 2-line mux block of the destination (P.place), and the LI(8) mux bit (11,35) lies outside that block, so Quartus's bit was counted "missing". Reading the bit directly: the far image has (11,35) set at LI(38,32,8) (absolute frame 1869, line 166), the same bit our code gives.
- Fix: work/d29/ioroute.py accepts LI(7)/LI(8) <- BLK_CLK_LIM entries seen in >= 2 designs (the one-design / LI 33,34 entries stay unused: their bit sets are not clean); work/d34/farbuild.py counts code bits that Quartus has even if they are outside the generic block. Backups *.bak_d34_2o.
- Far design: **28 of 29 hops now come from tables** (only LE_BUFFER(12,5,6) -> C4(12,1,50) keeps Quartus's bits). 48 bits matched, 0 extra. Image byte-identical to the 2n image (sha 29d53d67). Control with the hop's code cleared differs from it (12 bits vs Quartus), so the table code is what writes the bit. d29wm11 identical, iocodes.tab unchanged.
- Remaining uncoded hop needs a training sample: a bottom-edge LAB driving C4 index 50 (LE_BUFFER index 6, dx 0).

## D34-2l-e. Bottom-edge C4(x,1,50) as a destination learned; far design 29/29 hops from tables (2026-12-21, 12:47-13:10)
- New tiny Quartus 13.1 designs (work/d34/mk_e.py; each chain: input -> FF in LAB row y=5 -> far FF -> output, FF locations by LogicLock-free location assignments; 10-25 s per fit): e101 (x=12,16,20 LE index 6), e103 (6 chains, x=8..26), e111/e112 (x=12 only, different far targets) and the control-ish e102/e104/e113-e116. Locations FF_X.._N must be odd N (even N is illegal); x=13 is not a LAB column.
- **LE_BUFFER(12,5,6) -> C4(12,1,50) occurs in 3 designs** (e101, e111, e112; routing report checked). e103 also gives LE_BUFFER(26,5,7) -> C4(25,1,50) (2 designs with a second one in the older set); e115 gives C4(12,1,49).
- Why the old learner had no key: bulk_predict.place() cannot place a C4 with index >= 24, which only exists as a renumbered wire at the bottom edge. New work/d34/edgec4.py (60 s) learns these muxes per node and source: bits in frames CB[x]+13..+22 that are 1 in all designs driving the node from that source and 0 in all other designs; only clean (<= 4 bits), >= 2-design entries kept -> work/d34/edgec4.json (9 entries). Code for LE_BUFFER 6 -> C4(12,1,50): frames CB+19 and CB+21, line byte 65, bit 6 (idx 49 uses byte 70, same pattern; (25,1,50): CB+19/+20). work/d29/ioroute.py reads it (new first branch in _code). Training lists train_io_d34.txt / train_d34.txt got e101 e103 e104 e111 e112 e115. Backups *.bak_d34_2le.
- Far design: **29 of 29 hops from tables**, 50 bits matched, 0 extra, 1 missing = the known lumped IO-tile bit of C4(38,33,1)->LI(39,34,10) (not in Quartus's image). The new hop matches Quartus 2/2. Image byte-identical to the 2n image (sha 29d53d67). Control with that hop's code cleared differs from the Quartus image by 20 bits.
- d29wm11 IDENT; `make test` 0 DIFFER/FAIL; switch_check ALL IDENTICAL.

## D34-2p. Board: far image 100 % from tables (2026-12-21, 13:06-13:10)
- SRAM only, serial port free, no loader running, 9600 baud, 518 bytes x 3 runs (log work/logs/d34_2le_board.txt):
  - t6_echo baseline PASS 3/3 (before and after).
  - **d34le** (all 29 hops from tables): **PASS 3/3**.
  - Control **d34lez** (code of LE_BUFFER(12,5,6) -> C4(12,1,50) cleared): **FAIL 3/3** (received 0).
- Board left on t6_echo.

## D34-3a-3. Board test of the own-router image (2026-12-21)
- SRAM only, FT232 free, no loader running, 9600 baud, 518 bytes x 3 runs (log work/logs/d34_3a3_board.txt). route3a2_open.rbf = d29wm11 with the router's LI(38,31,17) instead of Quartus's LI(38,31,30) for LE_BUFFER(38,32,24)->C4(37,28,20)->LCCOMB(38,31,0).datac.
  - **route3a2 PASS 3/3.** d29wm11 (reference) PASS 3/3.
  - Control **route3a2z** (the 2 router-only bits (1839,125,0), (1848,130,0) cleared; so the datac mux has no LI code at all): **FAIL 3/3** (518 received, 5 mismatched blocks each; not 0 bytes since only one LUT input is stuck).
  - Board then reloaded with the M010 f1d image (SRAM). Its UART echo test fails by design (it is not an echo design; 0 bytes), so the board is on f1-d.

(D34-3a-2b/3b: ban-mode routing alternatives and shared-bit owner study were done in the separate writer tool (not public yet): 69/69 sinks have an all-coded alternative; 160 of 8,261 shared bits resolved.)

## D34-3a-4. Joint ban-mode reroute, board test (2026-12-21)
- Router: own PathFinder router on the routing graph built from the tables (in the separate writer tool, not public yet). All 36 nets / 69 LI sinks routed jointly (PathFinder, 4 iterations to 0 overuse) with each net's Quartus non-sink pips banned (shared-bit and uncoded pips excluded). Image = d29wm11 minus Quartus routing bits of the rerouted nets (unless re-claimed by a chosen pip) plus router bits; CRCs fixed. Check: 0 removed Quartus bits remain set.
- Images (work/d34/): `route3a4_open.rbf` (all 36 nets: Q bits 209, router 277, cleared 146, newly set 212), `route3a4_h1` (nets 1-18: cleared 73, set 105), `route3a4_h2` (nets 19-36: cleared 74, set 107). Note h1/h2 are routed jointly for all 36 nets, so a half image can collide with the Quartus wires of the other half.
- Board (9600 baud, 518 bytes x3, log work/logs/d34_3a4_board.txt): **route3a4 PASS 3/3**, **route3a4_h1 PASS 3/3**, route3a4_h2 FAIL 3/3 (reproduced on reload; echo stops after ~4 bytes). h2 router routes reuse 9 LI wires that h1's Quartus routes still drive (LI(38,31,10/30/31/34), LI(38,32,28/31/34/35/36)), so the h2 failure is a wire conflict of the half-image construction, not a bad code (the full image with both halves rerouted passes). No suspect pip. Board left on M010 f1d (SRAM).

## D34-3a-5. IO nets in the rgraph, ban-mode alternatives on the board (2026-12-21)
IO hops added to the routing graph (writer tool, not public yet). 72/75 IO hops of echo4_wm11 are graph pips with the table bits; router `allow` reproduces 10/10 IO nets, `ban` re-routes 8/10 (RX and LED BIM(0,26,21) unroutable). Board: image work/d34/route3a5_open.rbf **PASS 3/3** (echo, TX alternative proven), control route3a5z FAIL 3/3, d29wm11 PASS 3/3 before/after; LED alternatives not observable. Log work/logs/d34_3a5_board.txt. Board left on M010 f1d (SRAM).

## D34-3a-6. All echo nets in one joint router run (2026-12-21)
One joint router run (writer tool, not public yet): 36 LUT + 10 IO nets negotiated together, Quartus pips banned per net. 36/36 LUT nets and 8/10 IO nets use router routes (RX and LED BIM(0,26,21) stay Quartus); 0 wire conflicts; image work/d34/route3a6_open.rbf: 215 bits cleared, 297 set vs d29wm11. Board: route3a6 **PASS 3/3**, d29wm11 PASS 3/3, control route3a6z (TX hop LE(38,32,2)->C4(38,28,12) cleared) FAIL 3/3. LED alternatives unobservable. Log work/logs/d34_3a6_board.txt. Board left on M010 f1d (SRAM).

### D34-3a-6 LED check (visual, 21 Dec ~16:03)
route3a6 after one full 9600-baud echo test (PASS, 518/518): LED1 + LED2 on, all others off = correct last byte 0x06. So the 7 router-routed LED nets drive their pins correctly.

## D34-3a-7. The 18 LL / FF-direct sinks routed too (2026-12-21)
The 18 LAB-internal sinks (local-line and own-FF feedback inputs) are now extra sinks of their source FF's LE_BUFFER net (5 sources get a new LE_BUFFER root); every LUT input of the echo is router-coded (writer tool, not public yet). One joint run, 0 wire conflicts; image work/d34/route3a7_open.rbf: 247 bits cleared, 378 set vs d29wm11, no orphan bit. Board: **PASS 3/3** (d29wm11 PASS before/after). Per-sink controls (router-only bits of one sink's LE-input pip cleared): 16 of 18 FAIL, one PASS (sink not echo-critical), one has no router-only bits. Logs work/logs/d34_3a7_3b_board.txt, d34_3a7_controls.txt. Board left on M010 f1d (SRAM).

## D34-3b. First image with our own placement and our own router (2026-12-21)
Own placement (the nextpnr-cyclone4 placer does not run for EP4CE22 yet): the 14 movable LEs of echo4 (carry-chain LEs and the 9 IO-attached LEs fixed) are all moved inside their LABs by a small SA placer; LUT masks / LE-used / OUTSEL / FF-used / C2BUF bits come from the C++ models (emit of old and new placement, 124-bit delta), all 41 LUT nets incl. the 18 LL/FF sinks from the router (no Quartus pips); clock chain and pad/IO hops stay table-copied. Image work/d34/route3b_open.rbf. Board: **PASS 3/3**, control (router-only bit of one moved LE's input pip cleared) FAIL 3/3, d29wm11 PASS before/after. Limits: placement is a permutation inside two LABs (not a placement quality result), netlist connectivity still read back from the Quartus routing. Tools are in the private repo, not public yet. Board left on M010 f1d (SRAM).

## D34-3c. Netlist from yosys, LEs moved across LABs, carry chain moved as a unit (2026-12-21)
Netlist: the open front end (yosys `synth` + `abc -lut 4`, then the pnr packer: LUT4 + FF + carry-chain LEs) instead of reading the Quartus routes: 39 LEs, 87 sinks, same LE names as the earlier netlist. Placement (annealing, our own): LEs move between the 3 LABs that have clock bits, the 15-LE carry chain moves as one unit (start slot 0 or 2 of its LAB), the 10 pad-attached LEs stay at their slots. The design has one clock and no enable / sync-clear, so the only LAB-wide control is the clock (each LAB keeps its clock source). Placement-dependent bits (LUT masks, LE-used, FF-used, C2BUF, carry-in) come from the bit models, routing (LUT nets) from the router over the decoded routing graph (writer and router are separate tools, not public yet); pad routes, clock chain and LED/TX/RX cells stay as in work/d29wm11_open.rbf.
| image | placement | board (518 B x3) |
|---|---|---|
| d29wm11 (reference) | Quartus | PASS 3/3 (4 runs) |
| route3ch | hand placement, own netlist + router | PASS 3/3 |
| route3c | chain start N2, 27 LEs at another site, 1 LE in another LAB | PASS 3/3 |
| route3cp | same placement, our own LUT port choice | PASS 3/3 |
| route3ca / route3cb / route3cc | 9-10 LEs in another LAB | PASS 3/3 each |
| route3cx2 | 10 LEs in another LAB, chain start N0 | PASS 3/3 |
| route3cz / caz / ccz (router-only LE-input bits of one moved LE cleared) | | FAIL 3/3 (controls) |
Findings: (1) the LE_BUFFER (output buffer) of a register is not a free choice: letting the router pick either buffer of the LE gave an image that never answered, the buffer the earlier netlist used for the same LE (offset to the LE kept when the LE moves) works at every slot tested; for the 8 LED LEs and TX the buffer of the pad route is not the one the internal sinks use. (2) One placement (10 LEs in other LABs) with LUT ports copied from the Quartus masks failed 0/3 while the same placement with our own port choice passed 3/3: not understood, the own port choice is the default. LEDs are not read back over UART (LED states of route3c* not checked visually).
Next 45-min step: a second design not from Quartus (3d), buffer rule for LEs without an earlier netlist.

## D34-3f. One-command wrapper verilog -> rbf (2026-12-21)
A single driver now chains the existing stages (netlist, pack, own placement, bit emit with the C++ models, own router, CRC assembly, check) with `--from` / `--stop-after` per stage and intermediate files in a work dir. Without Quartus it rebuilds the 3b image of the echo design byte for byte (0 bits differ, 0 wire conflicts, 32 s, no board). Still template-based: the netlist and pack stages (taken from the earlier design), clocks and pad hops (base image), and placement limits (fixed LAB set); arbitrary verilog needs the yosys front end to be wired in.

## D34-3d. A second design, never compiled by Quartus, through the same flow (2026-12-21)
Design: the UART echo of echo4 (8N1, 9600 baud, 4x tick) with the 8 LEDs driven by an 8-bit Johnson counter that steps once per echoed byte (the shift register of the echo is separate now). 47 LEs (15-LE carry chain + 8 LED registers + TX + RX register + 22 others) in the same 3 LABs (every LAB full but one slot). Same stages as 3c: yosys synth + pack, own placement (cost 159), own port choice (random permutation seed 2: seed 1 and the default order did not route, 2 LI wires wanted by two nets), own router (converged in 6 iterations), LE_BUFFER per LE from the board-proven buffers of the LE pair (rule otherwise), image = bit models + routed bits on the reference image.
| image | result (518 B x3, 9600 baud) |
|---|---|
| work/d34/echo_led_route3d_open.rbf | PASS 3/3 |
| control (2 router-only bits of one LE-input pip cleared) | FAIL 3/3 (no byte received) |
Expected LED pattern after loading the image and the three 518-byte runs (visual check later, not observed): the counter holds the number of echoed bytes mod 16, 1554 mod 16 = 2, so LED0 and LED1 on, the other six off; right after a plain load all eight LEDs are off; after one 518-byte run (518 mod 16 = 6) LED0..LED5 on. The control image echoes nothing, all LEDs off.
Caveat: the LED registers and the counter are only checked through what the echo sees (LED states are not read back over UART).

## D34-3g. The one-command wrapper now runs the yosys flow (2026-12-21)
The wrapper has a second mode that wires in the front end and back end of the yosys-based flow: stage 1 runs yosys (abc, 4-input LUTs) on the verilog, stage 2 packs LEs and the carry chain, stage 3 places across LABs with the chain as one unit, stage 4/5 emit the LUT/FF bit models and route LUT nets and IO nets with the own router, stage 6 assembles on the reference image, stage 7 checks. The stage tools themselves are unchanged (patched copies with only output paths redirected). Dry runs, no board, 21-25 s each, all with 0 wire conflicts and 0 removed-but-still-set bits:
| input | settings | result vs the board-tested image |
|---|---|---|
| echo4 verilog | port order as the earlier hand check (masks of the Quartus netlist) | byte-identical to the 3c image; control image byte-identical to the 3c control |
| echo4 verilog | own port choice (default) | byte-identical to the "own ports" 3c image; control identical |
| LED-counter echo of D34-3d | proven-buffer rule, port seed 2 | byte-identical to the 3d image; control identical |
Stage status: 1 synth real (yosys), 2 pack real, 3 place real, 4 emit real, 5 route real (LUT nets + IO nets), 6 assemble template (clock bits, pad hops, per-LAB clock source come from the reference image; the table-derived clock bits of D34-3e are not wired in yet), 7 check real.

## D34-3e. Clock chain from the clock model, image without the template (2026-12-21)
Clock bits in the images up to 3d came from the reference image d29wm11 (which itself was emitted with the clock model, so the tree is table/model data, but the LAB set and the per-LAB clock line (I3/I5/I3, copied from the Quartus design) were fixed). 3e: the image is built from the bit models only (emit of the new design directory with clock model + pad/IO model + IO recipe: global clock select, quadrant spines, row enables, LAB clock line, R8 pin chain), the per-LAB clock line is our own choice (all three LABs I5, Quartus used I3 for two), then the routed bits of the router are added. No template image.
| image | clock | board (518 B x3) |
|---|---|---|
| models only, clock lines as Quartus (I3/I5/I3) | model | FAIL 0/3 |
| same + 3 bits the models do not produce without the LE-input / route hops of the old design (see below) | model | PASS 3/3 |
| models only + the same 3 bits, all LAB clock lines I5 (own choice) | model | PASS 3/3 |
| as before, the 6 set clock-tree bits (global select, spines, row enables) cleared | | FAIL 3/3 (control) |
| as before, one single tree bit (1836,158,0) cleared | | PASS 3/3 (that bit alone is not needed) |
The 3 residual bits (1848,183,0), (1856,183,0), (1866,131,0) are not in any pip of the routing graph or table; the models set them only when the LE-input and routing hops of the old design are given to emit (bisected with hop subsets: two come with the LE-input hops, one with the routing hops). Giving emit the routed hops of the new design instead (so the models compute them) gives an image that differs from the router's bits at 197 positions and does not work (FAIL 0/3): the route model and the router graph disagree for the alternative routes. So the clock chain is now from the models, 3 LAB-level bits of the LE-input / route rules are still taken from the reference image.
Also found: the router images up to 3c cleared 2 bits that belong to the first hop of the LED0 pad route (LE_BUFFER(38,31,2) -> C4(38,32,0) is also a hop of one of the old LUT nets). LED0 is not observable over UART, so the echo passed anyway; fixed (pad-route hop bits are never cleared): images route3cy and echo_led_route3dy keep them, board PASS 3/3 each.

### D34-3d LED check (visual, 21 Dec ~17:55)
echo_led design (UART echo + 8-bit Johnson counter stepping once per echoed byte), image echo_led_route3dy after exactly one 518-byte echo run (PASS): LED0-LED5 on, LED6-LED7 off = Johnson step 6 (518 mod 16), as expected. This also confirms the LED0 pad route after the pad-hop-clearing fix.
Addendum D34-3g (clock stage): the wrapper can also build the 3e variant (`--clock model`): the clock tree, row enables and LAB clock lines (all I5) come from the bit models instead of the reference image, only the 3 residual LAB-level bits of D34-3e are copied from the reference image. That image is written next to the normal one; it is built and checked (0 wire conflicts, 0 orphan bits) but is not byte-compared with the D34-3e board images, because the exact settings of those runs were not logged (6 settings tried: 525-735 bits differ, as expected from different placements and port picks; the router bits are not a clock matter). The stage tools were also changed by the D34-3e work after the byte-identity dry runs above (pad-route hop bits are no longer cleared), so a rerun today differs from those three 3c/3d images in the LED0 pad-route bits.

## D34-3h. A third design straight from verilog, never compiled by Quartus (2026-12-21)
Design: UART echo as before (8N1, 9600 baud, 4x tick) plus a UART-controlled LED register: at the end of every echoed byte the LED register loads that byte bit-reversed (LED7 = bit 0 of the byte, LED0 = bit 7), so the LEDs show the last received byte mirrored. Different from D34-3d (Johnson counter, no data path): here an 8-bit register with a load enable per bit sits behind the receive shifter. 47 LEs (15-LE carry chain, 10 IO-fixed), 3 LABs full but one slot; it went through the wrapper in one command (yosys, pack, placement cost 166, port seed 2, own router, proven-buffer rule), ~25 s, no Quartus. Seeds 1, 2, 3 all routed. Simulation (iverilog): 0x31 -> LEDs 10001100, 0xA3 -> 11000101 as designed.
| image | clock bits | result (518 B x3, 9600 baud) |
|---|---|---|
| echo_lr_route3h_open.rbf | reference image | PASS 3/3 |
| echo_lr_route3hm_open.rbf | clock model (+3 residual bits) | PASS 3/3 |
| control: 1 router-only bit of a LE-input pip cleared | reference image | FAIL 3/3 (nothing echoed) |
Expected LED pattern (visual check later, not observed): the last byte of the 518-byte test stream is 0x06 (00000110b), so after a run LED5 and LED6 are on and the other six off (an unmirrored echo design would show LED1 and LED2); after a plain load all eight are off; the control image echoes nothing, all off. Same caveat as D34-3d: the LED register is only checked through what the echo sees.

### D34-3h LED check (visual, 21 Dec ~18:03)
echo_lr design (UART echo + LED register = bit-reversed last byte), image echo_lr_route3hm (clock bits from the clock model) after exactly one 518-byte echo run (PASS): LED5 + LED6 on, rest off = 0x06 reversed, as expected (an unreversed echo would show LED1 + LED2).

## D34-3i. The three residual bits explained; images with no bit from a reference image (2026-12-21)
The three LAB-level bits that D34-3e still copied from the reference image are now accounted for. Method: emit the board-proven echo design with all its hops, remove one hop (class) at a time and diff the images.
| bit | what sets it | rule |
|---|---|---|
| (1848,183,0) and (1856,183,0) | the last hop of the receive net, local line (38,32,5) -> LUT input B of LE N10 in LAB (38,32) | LE-input code of that port: two of its 12 code bits (frames CB+29/CB+37 = the code's columns -10 and -2 relative to LAB column 38, lane 18/19). The pad route is an IO net, so the router never set them and the emit did not see the hop in the new design's hop list. Fix: give the emit that IO-net sink hop (it is fixed in every design); the LE-input model then sets both bits. |
| (1866,131,0) | LAB (38,31) bit (8,0), a member of every structural local-line code ("line <- LE_BUFFER of the neighbour LAB / C4 / R4": the common prefix of those codes also holds (-16,2), (-15,3), (15,17)). Set in the old design by the hop C4 -> local line 11 of that LAB. | not part of any routing mux of the pip table (no pip claims it), and **not needed**: images without it pass. |
Board (518 B x 3, SRAM load): images with 0 bits copied from a reference image (clock from the model, LE-input code of the receive net from the model, router bits for the rest): echo_lr (echo_lr_route3i_a) PASS 3/3; the same with (1866,131,0) added (echo_lr_route3i_b) PASS 3/3; echo_led (echo_led_route3i) PASS 3/3; echo4 (route3i_echo4) PASS 3/3. Control echo_lr_route3iz (the two receive-hop bits cleared): FAIL 3/3 (nothing echoed), so those two bits are needed and now come from the model. Log work/logs/d34_3i_board.txt. LED expectation: unchanged per design (echo_lr family after a run: LED5 + LED6; echo_led as in D34-3d).

## D34-3j. A fourth LAB: designs with more than 47 LEs (2026-12-21)
The clock model already writes row-enable triples for any LAB; the new LAB is (37,31) (same column as the carry-chain LAB, row 31 already used by LAB (38,31), but on the other side of the spine, so its own row-enable triple in frame 1836 is new: bits (1836,75,0),(1836,68,0) = 1, (1836,67,0) = 0). The placer takes the LAB as one more site list, the router builds the LE-input pips for it, the clock line is I5 like the other LABs.
| design | LEs | LABs | result |
|---|---|---|---|
| echo_lr with 16 LEs pushed into LAB (37,31) by a placement bonus (echo_lr_route3jb) | 47 | 4 | PASS 3/3; control with the two row-enable bits cleared (route3jbzc): FAIL 3/3 (nothing echoed) = the new row enable is derived correctly |
| echo_lr + 3 / 8 / 11 / 12-stage receive delay line (echo_dl_k3, _k8, _k11, _k12; verilog work/d34/d3j_src/) | 50 / 55 / 58 / 59 | 4 | PASS (k3, k8, k12 one run; k11 3/3); k11 controls: LE-input bit control FAIL 3/3, row-enable control FAIL 3/3 |
| same, 13 / 14 stages with the old fixed port order (_k13, echo_dl, seeds 7 and 11, variant with an AND per stage) | 60 / 61 / 62 | 4 | FAIL (different modes: nothing, 0xFF stream, bit-shifted bytes); not the 4th LAB (the 47-LE design with 16 LEs there passes) and not a clock problem; fixed by D34-3k (free LUT port choice + proven buffer table): the 61-LE design passes |
Logs work/logs/d34_3j_board.txt. Simulation of the delay-line design: echo of 0x55 0xA3 0x00 0xFF 0x31 correct. LED expectation for echo_dl / echo_lr family: after one 518-byte run (last byte 0x06) LED5 + LED6 on, rest off; after a plain load all off; control images all off.

## D34-3k. The router chooses the LUT input port; proven LE_BUFFER table (2026-12-21)
Each LUT input is now a sink that can reach any free data port of its LE (a-d; carry LEs a, b; the pad-fixed receive port stays), the router takes the cheapest coded LE-input pip, a port is used by one input per LE, and the LUT mask is re-permuted to the ports it chose (about 70 % of the ports differ from the fixed order; the 47-LE designs route in 4-5 negotiation rounds without any seed, the fixed order needed a seed for one design). The root-buffer rule gained a table of (LAB, buffer) pairs driven by register outputs in board-proven images of D34-3c/3d/3h/3i/3j/3k (97 pairs in 71 LE slots over the four LABs); a slot of a LAB with a proven buffer uses it, otherwise the previous rule.
| design | LEs | result |
|---|---|---|
| echo_lr, free ports (echo_lr_route3k) | 47 | PASS 3/3; control (a LE-input bit of a moved LE cleared) FAIL 3/3 |
| echo_led, free ports (echo_led_route3k) | 47 | PASS 3/3; control FAIL 3/3 |
| echo_lr, free ports + proven table (echo_lr_route3kp) | 47 | PASS (1 run) |
| echo_dl, free ports + proven table, 4 LABs (echo_dl_route3k) | 61 | PASS 3/3; control (echo_dl_route3kz) FAIL 3/3 |
Log work/logs/d34_3k_board.txt. The 61-LE design that failed in D34-3j with the fixed port order now works, so the port order (and possibly the buffer choice of the new LAB) was the weak point, not the fourth LAB. Which of the two (ports vs proven buffers) is responsible was not separated.

## D34-3l. Reproducibility of the generated images (2026-12-21)
Re-running the generator today with the settings of the earlier board runs gives byte-identical images for seven board-tested images of D34-3i/3k that use the clock model (echo, echo + LED counter, echo + LED register with fixed and free LUT ports, and the 61-LE four-LAB design with free ports + proven buffer table), so every one of those images is reproducible from Verilog alone; the settings are now the generator's default (free LUT port choice, proven-buffer table, buffer rule 2). The two older images that use the reference clock tree only reproduce when the stored placement is reused (echo) or with 16 differing bits in one LAB column (LED counter, unexplained; the same design's newer image is identical and board-passed), because the placer changed after they were made. For the 61-LE design the separate effect of the free port choice and of the proven-buffer table was built as two images (each alone, plus the combination = the passing image); the board test of the two single-change images did not run because the UART adapter dropped off USB during the job, so which of the two is needed is still open. Log work/logs/d34_3l_board.txt (loads only).

## D34-3l-b / 3m / 3n (2026-12-21)
- 3l-b: three images prepared to separate the two changes that cured the 61-LE delay-line design (free LUT-port choice vs. proven buffer table): port choice only, buffer table only, and the 60-LE variant with both. Board test pending (the UART adapter was not attached); expectation: the combined one passes.
- 3m: the generator now places and routes designs over any list of LABs next to the used ones (clock row enable per LAB from the clock model). An 81-LE design (echo + 34-stage input delay line, work/d34/d3m_src/echo_dl34.v) was built over 7 LABs and over 6 LABs; both pass the offline checks (0 wire conflicts, 0 unrouted, simulation echoes correctly). Board test pending.
- 3n: the M9K block RAM configuration (ROM 256x8 at M9K_X33_Y31, init map, fixed address/data slots) is already known from the earlier fixed-slot flow and was board-proven there (message from the ROM on a GPIO pin). Not yet wired into the newer generator, which needs fixed address/data slots, route obstacles for the M9K lines, and a combined M9K+RX pin bundle. A simulated message-then-echo design is in work/d34/d3n_src/ (echo_rom.v, tb.v).

## D34-3n: M9K block RAM in the new open flow (2026-12-21)
- The block-RAM configuration needed for a 256x8 ROM was already measured in the earlier fixed-slot flow; it is now wired into the generator. Of the 1254 configuration bits and 86 periphery bits of that ROM bundle, the 86 periphery bits all belong to the LED pins it was merged with (the block RAM needs none), and 1143 configuration bits are block-RAM specific (1061 in the block-RAM column frames, 82 for the address/data routes and spine). The ROM contents go through the measured init map (read-back of the generated image equals the hex file).
- Integration: pseudo-pins for the 8 address flip-flops (fixed slots of one LAB) and the data input registers (fixed slots of the next LAB), combined with the RX/TX pad pins; the 16 block-RAM nets are fixed obstacles for the router (49 wires), the address flip-flops are rooted at the buffer the measured route uses; the model's hop bits for those nets agree with the measured ones (59 of 59). The new design (echo_rom.v: "DE0 open flow" message from the ROM, then echo) builds with 0 wire conflicts; the same 28 of 49 block-RAM hops decode from the image as from the earlier board-proven ROM image. The tool run is deterministic (rebuild is byte-identical).
- Status: images built, control (ROM contents cleared) built; not yet tested on the board.

## D34-3l-b / 3m / 3n board results (2026-12-21)
- Free LUT-port choice alone cures the 61-LE delay-line design (3/3 pass); the proven buffer table alone does not (3/3 fail with a shifted, garbled echo); the 60-LE variant with both passes.
- Designs over more LABs work: an 81-LE echo with a 34-stage input delay line passes 3/3 both over 7 LABs and over 6 LABs; the controls with cleared LUT-input bits fail. So the generalised LAB list and the clock-row model hold for the new rows tested.
- The block-RAM ROM design (message from a 256x8 ROM, then echo) does not work yet: it neither prints the message nor echoes, and neither does its control with cleared ROM contents, so the merged block-RAM configuration disturbs the whole design rather than just the ROM. Next step is to add the block-RAM bits to the plain echo image in parts (routes, then mode/clock bits, then spine bits) to find the culprit.

## D34-3n-4 / 3n-5: block-RAM ROM bisect (2026-12-21)
- The earlier silent image had two causes. (1) The delivered image was the one built with the template clock tree, which has no clock for a fourth LAB, and the block-RAM bits had been merged only into that image, not into the model-clock image that all board-passing designs use; the overlay is now applied to the model-clock image too. (2) The merged hop bits of the unused data pins (the ROM bundle contains all eight data routes, the design reads one bit) set the LE-input muxes of logic elements the placer had filled with echo logic; three single bits were enough to kill the echo (found by halving the bit list, one board image per step). Overlaying only the used pins' hops, the config, spine and init bits on a working echo image each pass on their own (3/3).
- With these fixed the image no longer stays silent but answers every byte twice/garbled. The same logic without any block-RAM bit, and in the plain flow without any ROM pin, behaves identically, while RTL simulation is correct; so the remaining fault is in the echo core plus counter logic on hardware (timing/placement), not in the block-RAM bits. The ROM banner has therefore not been observed yet. Controls: a ROM with cleared contents is silent by design (the message line is ANDed into the TX register), a design with cleared LE-input bits fails.

## D34-3n-6: block-RAM ROM works in the open flow (2026-12-21)
- The "every byte answered twice" fault of the ROM design was not the block RAM, the counter or timing. It was the power-up value of the transmit register: declared `reg t = 1` (idle-high at power-up) it comes out wrong on hardware in the generated images, declared `reg t = 0` the same logic echoes correctly. Same echo core without any counter or ROM: power-up 1 -> 1019 bytes back for 518 sent (3/3 fail), power-up 0 -> 518/518 (3/3 pass). The echo core plus the 8-deep ripple counter, with power-up 0, also passes 3/3 (80 LEs over 6 LABs); the counter with registered carries and power-up 1 still fails, so the counter and the tick fan-out are cleared. Simulation cannot show this, since it honours the initial value. Rule for the generator's designs for now: every register powers up 0 (use an inverted register if an idle-high level is wanted); the flow does not yet reproduce power-up 1.
- With power-up values 0, the 256x8 ROM design (message "DE0 open flow\r\n" from the block RAM, then echo) built with the block-RAM overlay for the used pins only: banner "DE0 open flow\r\n" received (port opened before the load, capture long enough to cover the configuration time; a 6 s window earlier was probably too short) and the 512-byte echo test 3/3 pass. Controls: ROM contents cleared -> no banner (only a break), echo dead; LUT-input bits cleared -> echo fails 3/3.
- Address check through the ROM contents (echo dies exactly when a zero word is read): word 0 zero only -> echo alive (the address leaves word 0); word 255 zero only -> echo dead (the counter reaches word 255 and stops there); word 16 zero only -> a single 0xFF byte on the line (one low bit time). So address counting, block-RAM read and init mapping are all confirmed on the board.

## D34-3n-7: registers that power up high (2026-12-22)
- Cyclone IV logic-element flip-flops power up at 0 and have no power-up-high bit. A register declared with initial value 1 is implemented the way Quartus does it (NOT-gate push-back): the flip-flop stores the inverted value, its input is inverted and every consumer re-inverts it; an output pin driven by such a register is re-inverted either by the I/O cell's output-inversion bit or by one extra inverting register.
- The generator already did the push-back, but for output pins it chose the I/O-cell inversion without writing that bit (and the bit is only known for the LED pins), so a `reg t = 1` that drives a pin came out inverted and the UART echo was garbled. Fixed: pins without a measured inversion bit get an inverting output register (one extra cycle), pins with one get the bit written, and a note is printed whenever an output depends on a power-up-high register. The echo with `t = 1` now passes on the board (2 loads x 3 runs of 512 bytes). Initial value 1 no longer has to be avoided.

## D34-3n-8: first block-RAM write in the open flow (2026-12-22)
- A single-port 256x8 block RAM (altsyncram, M9K) was measured from a Quartus specimen exactly like the ROM: write-enable, 8 data-in and 8 address registers at fixed LE slots, 8 data-out registers. Compared with the ROM image the RAM mode adds 23 configuration bits in the block's own column and the routes of the nine new input nets (write enable reaches both the read- and write-enable inputs through one local-interconnect line).
- Design: the UART echo stores each received byte in the RAM and sends back what it reads from the same address (address increments per byte, wraps after 256). Board: 3 loads x 512-byte echo test (the RAM is overwritten twice; initial contents differ from the data) all pass. Control with write enable never active returns the initial RAM contents (word i*7+3) in order, 300 bytes, 3 loads.
- Pitfall found: pseudo-pins for the new nets must not be placed in the LED-pin slots of the merged pin bundle - the overlay leaves out every bit of that bundle, which silently removed route bits (write enable stuck active, one data bit dead).

## D34-3n-9a: output inversion bit of the tx pin (2026-12-22)
- Measured the I/O-cell output-inversion bit of pin C11 from a Quartus pair: the same two-register design with the pin driven by the register output, once plain and once through a NOT gate (Quartus pushes the inverter into the I/O cell). The two bitstreams differ in exactly one configuration bit, in the same position within its frame as the inversion bits of the other output pins; it was added to the inversion table.
- The echo design with a power-up-1 tx register was rebuilt without the extra inverting output register (39 instead of 40 logic elements) and passes the 512-byte echo test 3 loads x 3 runs (9/9).

## D34-3n-9b: simple dual-port block RAM - not working yet (2026-12-22)
- Specimen: altsyncram DUAL_PORT (write port A, read port B, 8 bits wide, 16 words, address registered on the same clock), write address on the first four and read address on the last four of the eight known address slots, so no new pseudo-pin slots were needed. Quartus again builds eight one-bit atoms, all placed in the same block; bundle derived the same way as for the single-port RAM. The clock input of port B shows up as an extra route (CLK1) in the routing file.
- Results on the board (3 loads each unless noted):
  - Echo with read address = write address - 1 computed by four small LUTs in front of the read-address registers (a one-byte delayed echo): build passes all internal checks, but the echo is dead (0 bytes back); the control build with write enable never active sends a steady stream of 0xCE. The same flow with the single-port design (256 addresses) on this bundle is alive, so the flow itself runs; the extra LUT-driven pin registers are the suspect.
  - Read address = a plain register copy of the write address (two address nets, same value): the design is alive and echoes, but every byte comes back rotated right by one bit (0x55 -> 0xAA, 0xA3 -> 0xD1, 0x01 -> 0x80). The control (write never enabled) returns 0x00 for all words instead of the initial contents, so the init-word map of the single-port block does not apply to this mode either.
- Conclusion: data-in/data-out lane order and the init layout of the dual-port mode differ from the single-port block (the lane/initial-content map has to be measured for this mode; a 256-word specimen would need eight more address slots). Left open.

## D34-3o-1: plan for a small CPU through the open flow (2026-12-22)
- Candidates: our AVR tiny core (reduced-core variant, 9-bit program address, hello UART as an I/O-mapped transmitter, no data RAM needed for a register-only program) and our 16-bit-datapath RV32E core with the register file pruned to a few registers and unused instruction classes disabled. Front end = the flow's own synthesis + packer (LUT4 mapping, no carry chains because subtraction/compare is not supported yet), program ROM external as block-RAM pseudo-pins.
| core | LUTs (2/3/4-input) | FFs | LEs | LABs (16 LE) |
|---|---|---|---|---|
| AVR reduced core + UART | 1531 (265/383/883) | 235 | 1531 | 96 |
| RV32E 16-bit, 3 registers + UART | 1114 (191/430/493) | 237 | 1114 | 70 |
| RV32E 16-bit, 4 registers + UART | 1152 | 270 | 1153 | 73 |
| RV32E 16-bit, 4 registers, shifts/compare/unsigned branches/halfwords/logic/JALR/AUIPC removed | 1046 | 264 | 1048 | 66 |
- Smallest: the pruned RV32E core (about 1050 LEs = 4.7 % of the EP4CE22's 22320). Block RAM: one 256x8 ROM block would hold the program (hello text plus a few instructions) if the core fetched bytes; with a 16-bit instruction bus two blocks are needed (the second block site is not measured), data RAM none for a register-only program.
- What the flow is missing for this: (1) carry chains for subtraction/comparison (the packer stops on adders with non-constant carry-in/invert; without chains LUT logic is used, roughly 15-25 % more LEs, not measured); (2) scale: the biggest design placed and routed so far has 81 LEs in 7 LABs, this needs 66-96 LABs (placement and routing time and the per-LAB clock/local-interconnect model are untested at that size; the LAB list is manual); (3) a second block-RAM site and a 16-bit wide read port (or a byte-fetch wrapper); (4) a synchronous reset net to ~270 flip-flops (global/row wires) and a bigger set of pseudo-pins for 10 address bits; (5) dual-port block RAM for a register file in RAM (above). Not placed or routed yet.

## D34-3p: carry chains for subtraction, comparison and carry-in (2026-12-22)
- The open packer now builds arithmetic chains for adders whose carry-in is a signal (leading helper LE), whose carry-out is used (trailing helper LE, also unsigned and signed compare; subtract and compare of the same operands share one chain) and whose operand needs inversion (XOR LUT per bit). The placer treats several chains as separate movable units (each inside one LAB, at most 16 LEs).
- Test design: a UART design that, per group of four bytes, returns an accumulator sum, a-b, a+b+carry-in (carry-in a register bit) and a<b; 111 LEs in 8 LABs. The packed netlist matches the RTL in a cycle-accurate simulation and a random check (20000 cases) of 8-bit sub/add/compare/signed compare (0 mismatches).
- Board: one placement passes 3 of 3 loads with 512 replies each (0 wrong), another placement passes 1 of 1; a control with one carry-out bit cleared fails in exactly the subtract/compare replies. Three of five placements show a single reply bit stuck at 1; the logic is correct in simulation, so this looks like the earlier placement-dependent routing defect and is still open.
- Size: the pruned RV32E core packs to 1046 LEs (66 LABs) with chains versus 1048 without; the AVR core grows from 1531 to 1846 LEs with chains. Carry chains therefore do not shrink these cores; their long chains (up to 32 bits) still need cross-LAB placement.

## D34-3q: automatic LAB selection and carry chains across LABs (2026-12-22)
- The placer can now choose the logic blocks itself: given the packed element count it takes a compact rectangle of logic blocks next to the I/O and block-RAM column (about 12 elements per block plus one spare, the blocks with a board-proven clock and routing model first); an explicit list still overrides it. Slots of the pseudo-pin block that belong to the LED-pin bundle are kept free.
- Carry chains of any length are placed as one unit over vertically adjacent blocks of one column (the carry leaves element 15 of a block into element 0 of the block below, as measured with Quartus probes; the only configuration bit per chained element is the input-C select, so the emitter needed no change); a chain never ends on element 15.
- Test designs (UART): a 32-bit accumulator over 4-byte groups (157 elements, chains of 32/15/2 elements) and a 394-element design with two 32-bit accumulators (one with a signal carry-in), two 32-bit LFSRs and a word buffer. A cycle-accurate simulation of the packed netlist equals the RTL simulation.
- Board: the accumulator passes 3 of 3 loads on one of three automatically chosen placements (a 32-element chain across three blocks), and 2 of 2 loads on three of four placements restricted to the proven blocks; a build with one block-to-block carry removed fails in exactly the upper byte lanes. The 394-element design in 34 blocks fails on all three seeds.
- Where it breaks: forcing the 111-element ALU design into four extra blocks at a time passes in columns 39 (rows 30-33) and fails with a single stuck reply bit in columns 35/36 and rows <= 28. The remaining defects are therefore single routing/model errors outside the proven blocks (the same class as the stuck-bit seeds of D34-3p), not chain or netlist errors; the next step is to learn the faulty hops by elimination over all board-tested images.

## D34-3n-10: dual-port block RAM - init layout found, lane order was not the problem (2026-12-22)
- Measured the content-bit map of the simple dual-port mode with 9 Quartus specimens (all-0, all-1, 7 index-bit patterns; 16 words x 8 bits). Dual-port word a is single-port word 224+2a with the same bit lanes; the earlier overlay applied the single-port map and cleared these cells, hence the all-zero control. With the new map the control (write never enabled) returns the 16 initial words in order on every load.
- The one-bit rotation seen in D34-3n-9b is not a lane order: with the same flow, the plain-copy read-address design returns exact bytes on 3 of 6 placements (3 of 3 loads each, 518-byte echo), and shows rotation, a lost byte or all-ones on the others. Rotating the data pins in the netlist only produced other garbage.
- A read address computed by LUTs (a-1, delayed echo) works on one of seven placements (3 of 3 loads); the others are dead or have a few wrong bytes, as are logically transparent 3- and 4-input variants. All input-mux bits of the address slot elements decode to valid line codes in passing and failing images, so no single undriven input explains it; the cause is again a placement-dependent routing defect, not the LUT in front of the register.

### D34-3r: learning bad routing bits by elimination (2026-12-22)
Designs placed outside the board-proven LAB block fail with single stuck bits, although the netlist simulation is exact. A database of all routed images and their board verdicts (34 pass, 29 fail) gives 6710 proven pips; the stuck output bit of each failing image was traced back through its netlist to the few routes that feed it. Those routes contain 16-51 pips that no passing image uses, but the intersection across failing images shows no common hop class: the defect is per pip (position specific), not a class property. Banning the 252 suspects alone did not help (the router picked other unproven pips); a router that pays a high cost for every pip not seen in a passing image produced a passing build of a 111-LE ALU design that failed before (3 of 3 loads), with its control failing. A 394-LE design improved from dead to alive but still fails. One design and one seed only: a hint, not yet a rule.

### D34-3r-3: is the routing pass repeatable? (2026-12-22)
Same 8-bit ALU test design, six placements (seeds 34-39), all routed with a bias towards routing resources already seen in working images plus a ban list of suspect ones. On the board (3 loads each, 512 reply bytes): 34, 35, 37, 38 pass with 0 wrong bytes; 36 fails (only the accumulator reply wrong); 39 fails (all replies wrong). Seed 37, which failed without the bias, now passes; the control image with a LE input cleared fails as expected. Two of the passing seeds use no unproven routing resources at all, and the failing seeds use as many unproven ones as the passing ones, so the bias helps but does not decide. The FPGA was reloaded with the previous design afterwards.

### D34-3r-4 / 3r-5: ban the failing cone, then try the 394-element design (2026-12-22)
3r-4: for the two failing ALU seeds the failing outputs were traced back through the netlist (seed 36: the 8-bit accumulator adder and its register; seed 39, whose replies were all garbage: the reply shift register and its control fan-in) and the unproven routing hops on those paths (104 and 94) were added to the ban list. Rebuilt with the same bias towards proven hops: seed 39 now passes 3 of 3 loads (0 wrong bytes, before 508 of 512 wrong); seed 36 still fails, now with a different stuck bit (accumulator result bit 3 stuck at 1; subtract, add and compare replies stay right), so one cone round did not fix it.
3r-5: the proven set was grown with all hops of every image that passed 3 of 3 (6710 -> 7252 hops) and the 394-element design was routed with it (34 blocks). Seed 34 converged after 78 iterations but uses 1859 of 2906 hops that no passing image has used (the small ALU images cover only a third of what a big design needs); on the board it fails 3 of 3 (286 of 384 bytes wrong, all lanes), the control image fails too. Seed 35 did not converge within the 45-minute time box (stopped at iteration 42). Conclusion: the bias towards proven hops only works while the design stays close to the proven set; large designs need a hop database learned from large images.

### D34-P4/P5: the internal PLL from the open flow (2026-12-22)
The PLL configuration (counters, input divider, feedback multiplier, loop-filter resistor) and the selection of its output as the global clock had been decoded from Quartus specimens (P2/P3). P4 adds a post-processing step to the open flow that turns an ordinary image into one clocked from the PLL: it sets the PLL enable bits, re-encodes the counter fields for the requested ratio and flips the global-clock source select. The periphery bits of the result are identical to those of the Quartus images with the same ratio; the first version stayed on 50 MHz on the board until one more clock-tree bit (cleared in every PLL image, set when the pin drives the clock directly) was changed, which the bit-diff alone had not made obvious. P5 on the DE0-Nano: the UART echo design clocked from the PLL at 25 MHz (50 MHz x 12 / 24, tick accumulator constant doubled) passes 3 of 3 loads of 512 bytes at 9600 baud, and at 100 MHz (x 12 / 6, 16-bit accumulator) also 3 of 3; with the wrong baud the same images fail, so the frequencies are real. A Quartus-built echo design with the same PLL ratio passes as the control. The FPGA was reloaded with the previous design afterwards.

### D34-3s-a: training designs for the big design's unproven routing hops (2026-12-22)
The 394-element design needs 2906 routing hops, of which 1859 had never appeared in an image that passed on the board. The small ALU design (known-good logic) was forced, 12 times, into different groups of the logic blocks the big design occupies, with the router steered towards exactly those 1859 hops (each image used 60-136 of them). 11 of 12 routed; on the board 8 images passed 3 of 3 loads, 2 failed with wrong accumulator results (one also wrong in subtract and add), and one was completely silent. The hops of the passing images joined the proven set (+3760): coverage of the big design's hops rose from 36 % to 54.8 % (545 of the 1859 now proven, 1314 open). Hops of the two failing images that no passing image uses (669, 70 of them in the big design) were banned; that is an over-approximation because the failing logic cone was not traced this time. The FPGA was reloaded with the previous design afterwards.

### D34-3s-f..i: the 394-element design passes; a device-default bit hid in a routing recipe (2026-12-22)
After 3s-a the open flow still failed on the 394-element UART design (394 elements, 34 logic blocks, 2906 routing hops) and on several small test images placed in blocks of one particular row. Test images that put the same small known-good ALU design into a single extra logic block at a time separated the causes: blocks (37,33), (37,28), (38,29), (38,30) were fine, a virgin block next to them was fine with about 100 never-before-used local routing hops, but block (38,28) was dead in five independent builds with different routes, and (39,28) returned 512 bytes of wrong data. A bit-level diff of the clock-related region of (38,28) against 66 Quartus specimens that use this block found exactly one differing bit: the "idle" bit of row 28's right-half clock (rows have select, enable and idle bits; a clocked row has idle 0). Our image had idle = 1 next to select = 1 and enable = 1, a contradictory row-clock state. Flipping that one bit (plus the CRC) in the two bad images made both pass 3 of 3 loads on the board (previously dead / wrong data on 3 of 3).

Where the bit came from: the recipe for the I/O path (learned by comparing Quartus specimens) contained it as part of a routing hop code. In all training specimens in which row 28 was unclocked the idle bit was constant 1, so the learner filed it under the hop that happened to be present in those specimens. The writer applied the clock model first and then ORed the recipe bits, so the recipe's 1 overwrote the model's 0. The lesson is general: a learned code is only as clean as its training set, and a bit that is constant in every specimen of a training set (here a device default of a row that was never clocked in them) gets attributed to whatever else is present; recipes learned this way should be checked for bits that belong to a different resource class (clock rows, global lines) before they are trusted, and model-derived values should be applied after, not before, learned recipes. The fix applied: re-apply the clock-tree entries after the recipe bits. The only bit that changed in the 26 images that use blocks (37..39, 28) was this one (or nothing, when row 28 was not clocked at x > 37); the C++ writer still reproduces the earlier board-proven images bit for bit.

Board result with the fixed writer: the 394-element design (seed 34, all 2906 hops, two 32-bit accumulators, two 32-bit LFSRs, word buffer, full UART echo) passes 3 of 3 loads (0 of 384 reply bytes wrong; before the fix 286 of 384 wrong). The images with the extra block (38,28) pass 3 of 3 for two of three routes (the third has a single real routing fault: 1 byte back, wrong). Other seeds of the big design and two of the training groups still fail with wrong accumulator/subtract replies (real routing faults, now no longer hidden by the dead block); the proven set grew to 13734 hops, the ban list to 800 (93 released).

### D34-3s-j: second round of failing-cone bans (2026-12-22)
With the clock-row bit fixed, the remaining failures of the training images are real routing faults. For the two ALU training images that still failed, the failing reply kinds were traced back to the logic that produces them (sum bits of the subtractor, the reply multiplexers) and the unproven routing hops in those cones (138-247 each, almost disjoint between images) were banned. Rebuilt for the same two logic-block groups: of four builds, two pass 3 of 3 loads and two fail again (one with the same wrong-accumulator/subtract/add signature as before, one with a new one), so the same group passes with one route and fails with another; trying a second seed is cheaper than isolating one hop. The silent-then-one-byte image of the previous round has only 11 unproven hops left in its route; two rebuilds with other seeds pass 3 of 3. The proven set is now 14422 hops.

The dual-port block-RAM echo whose plain-copy variants returned rotated bytes, a lost byte or all ones on three seeds (D34-3n-10) uses logic blocks that the clock-row bit does not touch (re-emitting all 25 of its images with the corrected writer gives byte-identical files), so that was not the cause either. Rebuilt with the proven-hop bias, the same three seeds all pass 3 of 3 loads (518-byte echo, no mismatched block), which points to routing hops, not the RAM bit map.


### D34-3s-k..m: one-command flow, group retries, and the router's numeric cliff (2026-12-22/23)
A one-command front end (Verilog or JSON in, bitstream out) around the existing synthesis/pack, place, route/write and check stages reproduced three earlier board-proven images byte for byte (100 MHz PLL UART echo, the PLL LED counter, the dual-port block-RAM echo), and built a fresh 111-element ALU design in 96 s that passed 3 of 3 loads; a second seed of the same design was dead on all three loads, the same route lottery as in 3s-j. Reproducing the big 394-element image was abandoned: the router was starved by parallel jobs (about a minute per pass instead of seconds).

Retrying every previously failing ALU training group with another seed was enough: each of the six groups now has a passing seed (3 of 3 loads), so those failures are routing-hop faults, not faults of the logic blocks. The proven set grew to 15600 hops. A cone trace of the two images that still fail (offline, no board) gave 60 and 129 unproven hops common to all wrong reply kinds; all were already banned, so nothing new was added. The sub/carry-out cone contains the whole subtract chain, so "subtract right, accumulate wrong" cannot be used to narrow it to one hop.

Two long routes of the big design (seeds 36 and 35, 200 passes allowed) both died at pass 98 with "unroutable" although 4-7 wires were overused. Cause: the congestion cost grows by 1.5x per pass without a bound, and the path search uses 1e18 as "no path"; around pass 95 genuine costs pass 1e18 and every sink looks unreachable. A numeric cliff, not an unroutable design. The earlier 78-pass success never reached it.

### D34-3s-n..r: a cap on the congestion cost, a block of LABs kept free, a plateau at 2 wires (2026-12-23)
A cap on the cost (optional, default off, previous behaviour unchanged and still byte-identical on the regression image) removes the pass-98 failure, but the big design (seed 36) still does not converge. Caps of 1e12 and 1e7 behaved the same: overused wires drop from 556 to about 7 by pass 11, then hover between 3 and 13 for 160-200 passes; best 4. The last overused wires are length-4 row wires around logic blocks x 36-40, y 30-33, fed by output-buffer hops. Lesson: once the arithmetic cliff is gone, tuning the cap does not matter; the plateau is structural.

Keeping the router out of a block of 10 LABs (x 38-40, y 30-33) was tried next. The list of LABs to avoid had so far only been an assertion; the automatic LAB choice ignored it, and the two base LABs that hold the I/O pseudo-pins cannot be avoided. After making the choice respect the list (and drop LABs cut off from their column), the extra LABs spread west and south, and the best plateau went from 4 to 2 overused wires. A rerun for 165 passes (about 100 min under machine load 6-12; 15-20 s per pass when quiet) sat at exactly 2 for the last 20 passes and for 59 of 165 overall, never 1 or 0. More passes do not help; the next options are widening the avoided set around those two wires, another port seed, or a different history growth. No image, so no board test and no new proven hops from the big design this round.

P5 board check of the PLL LED counter: loaded on the DE0-Nano (100 MHz PLL, two 14-bit counters, LEDs = high byte), a 4.3 s phone video shows the eight LEDs counting in binary frame by frame, so the design runs from the locked PLL. The clip is too short to time the slowest LED (2.68 s period); the 100 MHz rate itself is pinned by the UART echo from the same PLL, which passed 3 of 3 loads.

### D34 nextpnr port: routing-graph database status (2026-12-23)
Work towards a nextpnr (himbaechel) port generates a chip database from the routing graph learned so far. Status of the EP4CE22 database:
- Wires (B3): 285,530 logical wires (local lines 25,344; local interconnect 63,027; LE buffers 56,146; row-4 66,112; column-4 50,348; row-24 5,403; column-16 2,795; LAB control 6,336; clock-limit muxes 7,920; block-input mux 383; I/O data-in 268; M4K buffer 488; DSP buffer 608). Himbaechel pips must lie in one tile, so every tile with a coded pip from a foreign wire gets an alias wire (1,362,174), joined to its owner as a node: 1,647,704 tile wires in total. Spot check of 20 aliases: 40/40 position and name checks pass.
- Pips (B4): 2,234,493 coded pips of 2,302,344; 67,851 are uncoded. 13,847 coded pips that contain one of the 8,261 configuration bits claimed by two different destinations are dropped, leaving 2,220,646. Verified: count matches the generator, 1000/1000 random pips carry the right bits, rejected samples are absent.
- Logic elements (B5): 16 per LAB in 1,476 of the 1,661 LAB-class tiles (the other 185 lie outside the fuzzed grid, no bit positions known yet): 23,616 BELs, 94,464 LE-input wires, 1,794,816 local-interconnect-to-LUT-input pips, in total 4,015,462 pips. All 9,728 LE pips of 8 random LABs match an independent recomputation, and 70 of 70 LUT-input codes of a Quartus specimen are present with all bits set in its bitstream.
- Memory: the pure-Python generator first died at 3.12 GB peak while writing; streaming the per-pip bit lists out directly and freeing each tile type after writing brought it to 2.38 GB peak (6 min) at the cost of no cross-tile deduplication (database 1.08 GB as text, 273 MB binary).
- Not done: loading the database in nextpnr itself, LAB control pins (clock, enable, clear), I/O, PLL and global-clock wires, and a timing model (the router uses constant delay per wire type).

### Open flow: power-up-high register read by a carry chain, board PASS (2026-12-27)
`examples/de0nano_cnt25_init_openflow.v`: the two-chain 25-bit counter of `de0nano_cnt25_led0_openflow` with `b` starting at 0x80 (counter starts at 25'h1000000, LED0 = bit 24). Before the push-back fix of 2026-12-27 (`tools/pnr/pnr.py` `push_back()`), a register with initial value 1 that feeds an adder crashed the flow (`init` is None for an arithmetic LE). Now the arithmetic reader gets a shared inverting LUT (with an integer net id), and the D-side inversion is folded only into LUTs with a table. Built with `pnr.py initcnt.v NAME --pins initcnt.pins` + `emit.py NAME` (emit lists A15 as inverted: the I/O-cell output inversion re-inverts the stored value); two runs with different `PYTHONHASHSEED` give the identical rbf. DE0-Nano, SRAM load: LED0 is ON right after the load and then blinks evenly at ~1.5 Hz (0.34 s on / 0.34 s off) = PASS (initial value applied, inversion correct, carry chain counts).
Pitfall seen on the way: `work/NAME/top.rbf` is only the empty base image and `work/NAME_model_only.rbf` lacks the carry-in bits; the file to load is `work/NAME_open.rbf` from `emit.py` (README updated).
