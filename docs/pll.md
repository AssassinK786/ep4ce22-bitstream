# Cyclone IV E (EP4CE22): internal PLL in the bitstream

Status: 2026-12-22. Device EP4CE22F17C6 (DE0-Nano), PLL_4 fed by the pin R8 (50 MHz clock), Quartus 13.1 specimens as reference.

## What was found
All PLL configuration sits in the periphery block (the 1788-byte region at the start of the file; each logical byte is stored four times and only bit 3 carries data). Logical byte index k = 298*frame + byte. Every divider is an 18-bit field: low count (8 bits, LSB first), odd flag, high count (8 bits, LSB first), bypass flag. Divide ratio = low + high (bypass = 1); odd = 1 when high = low + 1.

| field | k (LSB position) |
|---|---|
| C4 / C3 / C2 / C1 / C0 counters | 120 / 138 / 156 / 174 / 192 |
| M (feedback multiplier) | 210 |
| N (input divider; N = 1 is bypass) | 228 |
| loop-filter resistor setting (5 bits) | 255..259 |
| no-compensation mode | 288 |
| self-reset on loss of lock | 282, 283 |
| C0 / C1 phase tap (3 bits, one tap = 1/8 VCO period, 208 ps at a 600 MHz VCO) | 429..431 / 418..420 |

Quartus names its output ports clock2/clock3/clock4 after counters C4/C3/C2. VCO = Fin * M / N. Charge-pump setting, loop-filter capacitor and VCO post-scale are not selectable in Quartus 13.1 and stayed constant. The phase tap coding has extra companion bits that change with the tap value; only the plain binary field above is understood.

Routing the PLL output to a global clock is a separate choice in the clock-control block: the source select for global clock 18 (PLL_4 output C0 instead of the R8 pin) is three configuration bits, plus the pin-chain bits that are only set when the pin drives the clock tree directly, plus one more clock-tree bit that is cleared in every PLL image. C1 goes to global clock 19 with its own three bits.

## Method
About 30 specimens were built with Quartus (one parameter changed at a time: ratios, odd values, duty cycle, bypass, Fin, bandwidth, phase, number of outputs) and compared bit by bit. A decoder reads the counters back from any image and a validator compares them to the Quartus fit report: 30 of 30 specimens agree (counters, VCO frequency, filter resistor).

An ordinary image from the open flow is turned into a PLL-clocked one by a post-processing step: set the PLL enable bits, write the counter fields for the wanted M/N/C0 ratio, flip the global-clock source select. The first version stayed on 50 MHz until the last clock-tree bit mentioned above was changed; it did not show up in the periphery diff, only in a diff of the whole configuration RAM.

## Board results (DE0-Nano, UART echo design, 9600 baud)
- 25 MHz (M=12, N=1, C0=24): 3 of 3 loads x 512 bytes pass; the same image fails at a wrong host baud rate, so the frequency is real. A Quartus-built design with the same ratio passes as a control.
- 100 MHz (M=12, N=1, C0=6, tick accumulator rescaled): 3 of 3 loads x 512 bytes pass.

## Limits (not covered)
Dynamic reconfiguration, PLL_1..3, external clock outputs, C2..C4 as global-clock sources (counter fields are decoded, the clock-control bits are not), phase-tap companion bits, spread of lock behaviour under temperature.
