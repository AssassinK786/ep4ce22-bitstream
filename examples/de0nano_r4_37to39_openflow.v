// one new R4 hop into column 39: prescaler a + b in column 37 ((37,32) -> (37,31)); s <= b[5] at (37,31) N12
// -> NEW R4 hop LE_BUFFER(37,31) I13 -> R4 X37 Y31 I5 -> (39,31) line 19 (row_horiz_39, phase 3) -> register t at
// (39,31) N24 -> board-proven hop LE_BUFFER(39,31) I24 -> (38,31) line 12 -> LED reg. Period 2^23 (~6 Hz).
module top(input clk, output led);
  reg [16:0] a = 0; reg ea = 0; reg [5:0] b = 0; reg s = 0; reg t = 0; reg r = 0;
  wire t1 = a[16] & ~ea;
  always @(posedge clk) begin a <= a + 1'b1; ea <= a[16]; b <= b + t1; s <= b[5]; t <= s; r <= t; end
  assign led = r;
endmodule
