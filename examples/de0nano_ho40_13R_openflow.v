// 6k hop ladder ho40_13R row 31 hops 39:8,40:1,41:0,40:13,39:6,38:36 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, s0 = 0, s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; s0 <= p32; s1 <= s0; s2 <= s1; s3 <= s2; s4 <= s3; s5 <= s4; d <= s5; t <= d; end
  assign tx = t;
endmodule
