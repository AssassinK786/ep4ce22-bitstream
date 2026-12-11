// 6k hop ladder ho36_10R row 31 hops 37:10,36:10,37:14,38:0 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, s0 = 0, s1 = 0, s2 = 0, s3 = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; s0 <= p32; s1 <= s0; s2 <= s1; s3 <= s2; d <= s3; t <= d; end
  assign tx = t;
endmodule
