// two counters in columns 34 and 41; each slow bit crosses to the LED LAB (38,31) over a board-proven R4 hop
// (34->38 I13/R4 I5/line 19, 41->38 I8/R4 X38 I20/line 3); column 38 combines them. Placed automatically.
// Each counter is split into a 15-bit and an 8/9-bit carry chain (hi adds 1 once per lo wrap, detected as a falling edge of
// lo's MSB: same period as one wide counter), so no chain spills from row 32 into the low N slots of row 31 where the hop sources must sit.
// LED0 = c34[22] (period 2^23, ~6 Hz), LED1 = c41[23] (2^24, ~3 Hz), LED2 = LED0 XOR LED1.
module top(input clk, output [2:0] led);
  reg [14:0] l34 = 0; reg [7:0] h34 = 0;
  reg [14:0] l41 = 0; reg [8:0] h41 = 0;
  reg p34 = 0, p41 = 0, q34 = 0, q41 = 0; reg [2:0] r = 0;
  always @(posedge clk) begin
    l34 <= l34 + 1'b1; p34 <= l34[14]; h34 <= h34 + (p34 & ~l34[14]);
    l41 <= l41 + 1'b1; p41 <= l41[14]; h41 <= h41 + (p41 & ~l41[14]);
    q34 <= h34[7]; q41 <= h41[8]; r <= {q34 ^ q41, q41, q34};
  end
  assign led = r;
endmodule
