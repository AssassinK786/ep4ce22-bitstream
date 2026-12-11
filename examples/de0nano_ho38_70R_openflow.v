// 6k hop ladder ho38_70R row 31 hops 39:8,40:1,41:0,38:70 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, s0 = 0, s1 = 0, s2 = 0, s3 = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; s0 <= p32; s1 <= s0; s2 <= s1; s3 <= s2; d <= s3; t <= d; end
  assign tx = t;
endmodule
