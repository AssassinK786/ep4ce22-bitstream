# Long wires (R24, C16) and position-dependent links on the EP4CE22

Status: December 2026. Everything here was measured on our own designs: Quartus routing reports and
`.rbf` diffs for the bits, and loading the rebuilt bitstreams into a DE0-Nano (SRAM configuration) for the
board results. Frame and bit numbers are relative to a LAB's frame base and byte position, written
`(frame, bit)`, as used throughout [NOTES.md](../NOTES.md) (sections 6v to 6y).

## 1. Wire types used here

| Wire | Runs | Driven by |
|---|---|---|
| LOCAL_INTERCONNECT | inside a LAB | LE outputs, R4/C4, neighbour LABs |
| R4 | horizontal, 4 LABs | LE outputs, C4, R4, long wires |
| C4 | vertical, 4 LABs | LE outputs, R4, C4, long wires |
| **R24** | horizontal, 24 columns | one driver per LAB, a 16-input mux (+ a second block, section 3) |
| **C16** | vertical, 16 rows | two per LAB (index 0 and 1), a 16-input mux each |

### R24 direction rule

Each LAB drives one R24. Its direction depends only on the LAB position:

```
direction = R   if (x % 2 == 0) == (y % 4 < 2)
direction = L   otherwise
driver column:  x       for R
                x + 24  for L
```

This rule agrees with the majority driver direction at all **1,050 R24 positions** seen in 16 Quartus
training designs.

### C16

Index 0 is driven from row `y - 1`, index 1 from row `y + 16`.

## 2. Driver mux bits

A mux code is one bit from a 16-position "row" plus one frame-select bit, i.e. **2 set bits per driver**.

| Mux | Position bit | Positions (bit numbers) | Select bit |
|---|---|---|---|
| R24 | frame -23 | -2, 2, 6, 10, 14, 18, 22, 26, 39, 43, 47, 51, 55, 59, 63, 67 | bit 30 of one of frames -22 / -21 / -20 |
| C16 | frame 12 | 1, 5, 9, ..., 29, 36, 40, ..., 64 (16) | bit 35 of one of frames 13 / 14 / 15 |

Board check (NOTES 6w): in an unmodified Quartus design that uses R24(31,26,0), clearing only its 2 set
bits `(-23,59)`, `(-20,30)` makes the design fail; the unmodified file passes.

## 3. The second R24 mux block

The 16-position R24 mux has a second block for inputs that come **from another long wire**
(R24 -> R24, C16 -> R24):

```
frame -27 : the same 16 positions as frame -23
frame -26 / -25 / -24 : bit 30 select
```

Found by board bisection (NOTES 6x): a 17-hop reroute failed although every bit inside its new paths
matched Quartus's own bitstream of the same routes. Copying Quartus's values for groups of frames back
in narrowed it to column 38:

- an old R24(14,4) -> R24(38,4) link had code `(-27,43)`, `(-24,30)`, outside the known block, so it was
  never cleared when that R24 was freed;
- a new C16(37,14) -> R24(14,27) link needed `(-27,14)`, `(-25,30)` in addition to the frame -23 code.

Rules that follow:

- **when an R24 fed from an R24 or C16 is freed, clear its frame -27 bits at the 16 positions;**
- bit 30 of frames -26/-25/-24 is learned like the frame -22/-21/-20 select;
- frame -27 itself is noisy in training designs (it varies for the same link between designs), so it is
  not learned from the table. For C16 -> R24 the `(-27, pos)` bit is still required on the board (section 6).

## 4. Links depend on position

Early reroutes used one code table keyed by folded positions (x mod 8..16, y mod 4). Quartus rejected
most of the long-wire links that table produced: the connections into and out of R24/C16 do **not**
repeat with a short period, especially near the array edges and the hard columns (13, 22, 33, 42).

A link (source wire, index -> destination wire, index) is accepted only if the same link with the same
key occurs in a training route. Results, trained on 16 designs, tested against the links Quartus
rejected ("bans") and against held-out training routes:

**Links touching R24 or C16** (136 bans):

| Key | Bans still accepted | Held-out links kept |
|---|---|---|
| relative dx, dy only | 136 / 136 | 94 % |
| + destination column x | 22 / 136 | 78 % |
| + destination y mod 4 | 83 / 136 | 93 % |
| **+ exact column x + y mod 4** | **0 / 136** | 76 % |
| + exact x + exact y | 0 / 136 | 51 % |

**C4 -> R4 links** (55 bans):

| Key | Bans still accepted | Held-out links kept |
|---|---|---|
| relative only | 55 / 55 | 99 % |
| + x mod 4 + y mod 4 | **0 / 55** | **99 %** |
| + exact x + y mod 4 | 0 / 55 | 83 % |

So: long-wire links need the **exact column**, the row period of 4 holds; short links need only
`(x mod 4, y mod 4)`. With both keys together all **197 / 197** known bans are rejected, and new routes
are legal in the first round (one test chain needed a second round for 2 links).

## 5. Quartus as a legality check

No Quartus internals are read. A candidate path is written into a copy of the project's routing
constraints file (`top.rcf`) and `quartus_fit` is run. If a link does not exist, the fitter stops with

```
Error ... on line number N in Routing Constraints File
```

and lines N-1 -> N name the first illegal link. A loop of route -> check -> ban that link -> route again
collects negative training data. On its own it converged slowly (about one net per round, 178 bans in
15 rounds); with the position keys above it needs 1-2 rounds.

## 6. Board evidence

Test designs: Quartus places a chain of registers, one per far-apart LAB, between the UART RX and TX pins of
an echo design; each hop is rerouted by our router over wires the design does not use, with every mux code
taken from our tables, and the old paths cleared. Each file is run 3 times; an echo baseline runs before and
after each batch. Z-controls drop one mux code from a passing design and must fail.

| Test | Content | Result |
|---|---|---|
| D24 | one hop through R24(19,13,0) | PASS |
| D24 Z | same, R24 driver bits cleared | FAIL |
| D25 | chain 3, 17 of 21 hops (16 use an R24, 11 a C16) | PASS |
| D25 Z1-Z4 | one R24 / C16 / C4 / R4 code dropped | FAIL x4 |
| D26 | chain 2, **21 of 21 hops** ours | PASS |
| D26 | Quartus assembly of the same routes | PASS |
| D26 Z1-Z4 | one R24 / C16 / C4 / R4 code dropped | FAIL x4 |
| D26 | chain 3, 19 of 21 hops | FAIL |
| D26 | the same + `(-27,14)` for the C16(37,14) -> R24(14,27) link | PASS |
| D26 Z1-Z4 | one R24 / C16 / C4 / R4 code dropped from that | FAIL x4 |

In D25 alone, 145 new links with 127 distinct codes were confirmed on the board
(R4 48, C4 39, R24 16, local 15, C16 9). In every case all bits inside the new paths equal Quartus's
bitstream for the same routes. The regression set (22 earlier designs) stays byte-identical throughout.

## 7. Open items

- Chain 3 hops r[2] and r[7]: no legal path found (path length up to 12).
- Frame -27 bits for long-wire sources must be modelled by position; the `(-27,14)` C16 -> R24 bit above
  was copied by hand.
- Global clocks and I/O routing still come from Quartus in these tests.

## Tools

`tools/bulk_predict.py` (code tables, wire-name canonicalisation, R24/C16 mux places; second R24 block on by
default, `R24W=0` disables) and `tools/bulk_board.py` (rerouting with `POSKEY=2` position keys, `BAN=` lists,
`FIRST=` hop order, old-R24 clearing). The route -> Quartus check -> ban loop and the link-model scripts
are still experimental and not in `tools/` yet; the `POSKEY`, `FIRST` and second-block changes to these two tools will be
committed together with the next tools update.
