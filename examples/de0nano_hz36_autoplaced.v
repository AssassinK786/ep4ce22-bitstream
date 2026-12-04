// NEW direct hop into column 36: prescaler in column 35, s <= b[5] at (35,31) -> (36,31) register t
// -> board-proven R4 LE_BUFFER(36,31) I10 -> R4 X37 Y31 I3 -> (38,31) line 3 -> LED reg.
// b[5] toggles every 2^22 clocks: period 2^23 (~6 Hz).
module top(input clk, output led);
  reg [16:0] a = 0; reg ea = 0; reg [5:0] b = 0; reg s = 0; reg t = 0; reg r = 0;
  wire t1 = a[16] & ~ea;
  always @(posedge clk) begin a <= a + 1'b1; ea <= a[16]; b <= b + t1; s <= b[5]; t <= s; r <= t; end
  assign led = r;
endmodule
