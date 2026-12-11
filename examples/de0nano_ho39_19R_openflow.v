// 6k hop ladder ho39_19R row 30 hops 37:10,39:19,38:36 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, s0 = 0, s1 = 0, s2 = 0, d = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; s0 <= p31; s1 <= s0; s2 <= s1; d <= s2; u31 <= d; t <= u31; end
  assign tx = t;
endmodule
