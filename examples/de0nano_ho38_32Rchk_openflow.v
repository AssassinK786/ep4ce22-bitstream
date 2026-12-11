// 6k hop ladder ho38_32Rchk row 31 hops 37:10,36:0,35:0,34:0,38:32 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, s0 = 0, s1 = 0, s2 = 0, s3 = 0, s4 = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; s0 <= p32; s1 <= s0; s2 <= s1; s3 <= s2; s4 <= s3; d <= s4; t <= d; end
  assign tx = t;
endmodule
