// 6k hop ladder ho37_15R row 29 hops 37:10,36:0,35:0,34:0,37:15,38:45 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, s0 = 0, s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, d = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; s0 <= p30; s1 <= s0; s2 <= s1; s3 <= s2; s4 <= s3; s5 <= s4; d <= s5; u30 <= d; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
