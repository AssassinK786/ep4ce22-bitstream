// 6k hop ladder hz39_24R28 row 28 hops 37:10,36:0,35:0,39:24,38:36 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, p29 = 0, s0 = 0, s1 = 0, s2 = 0, s3 = 0, s4 = 0, d = 0, u29 = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; p29 <= p30; s0 <= p29; s1 <= s0; s2 <= s1; s3 <= s2; s4 <= s3; d <= s4; u29 <= d; u30 <= u29; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
