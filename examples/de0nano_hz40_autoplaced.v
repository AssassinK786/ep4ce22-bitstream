// NEW direct hop into column 40: prescaler in column 41, s <= b[5] at (41,31) -> (40,31) register t
// -> board-proven (40,31) I24 -> (39,31) line 12 -> u -> board-proven (39,31) I24 -> (38,31) line 12 -> LED reg.
// b[5] toggles every 2^22 clocks: period 2^23 (~6 Hz).
module top(input clk, output led);
  reg [16:0] a = 0; reg ea = 0; reg [5:0] b = 0; reg s = 0; reg t = 0; reg u = 0; reg r = 0;
  wire t1 = a[16] & ~ea;
  always @(posedge clk) begin a <= a + 1'b1; ea <= a[16]; b <= b + t1; s <= b[5]; t <= s; u <= t; r <= u; end
  assign led = r;
endmodule
