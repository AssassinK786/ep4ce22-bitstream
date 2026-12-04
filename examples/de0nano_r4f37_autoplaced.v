// NEW R4 hop 3 columns into 37: prescaler in column 34, s <= b[5] at (34,31) N20 -> R4 X34 I9 -> (37,31) t
// -> board-proven I12 -> (38,31) line 20 -> LED reg.
// b[5] toggles every 2^22 clocks: period 2^23 (~6 Hz).
module top(input clk, output led);
  reg [16:0] a = 0; reg ea = 0; reg [5:0] b = 0; reg s = 0; reg t = 0; reg r = 0;
  wire t1 = a[16] & ~ea;
  always @(posedge clk) begin a <= a + 1'b1; ea <= a[16]; b <= b + t1; s <= b[5]; t <= s; r <= t; end
  assign led = r;
endmodule
