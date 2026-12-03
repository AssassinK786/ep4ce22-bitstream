// one new horizontal hop into column 39: prescaler a + b in column 40 ((40,32) -> (40,31)); s <= b[5] in (40,31)
// -> NEW hop into (39,31) register t (slot N24) -> board-proven hop LE_BUFFER(39,31) I24 -> (38,31) -> LED reg.
// b[5] toggles every 2^22 clocks: period 2^23 (~6 Hz).
module top(input clk, output led);
  reg [16:0] a = 0; reg ea = 0; reg [5:0] b = 0; reg s = 0; reg t = 0; reg r = 0;
  wire t1 = a[16] & ~ea;
  always @(posedge clk) begin a <= a + 1'b1; ea <= a[16]; b <= b + t1; s <= b[5]; t <= s; r <= t; end
  assign led = r;
endmodule
