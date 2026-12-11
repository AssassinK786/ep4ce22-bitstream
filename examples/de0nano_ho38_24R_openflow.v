// 6k hop ladder ho38_24R row 32 hops 37:10,36:0,35:0,38:24 (Z index None)
module top(input clk, input rx, output tx);
  reg s0 = 0, s1 = 0, s2 = 0, s3 = 0, d = 0, t = 0;
  always @(posedge clk) begin s0 <= rx; s1 <= s0; s2 <= s1; s3 <= s2; d <= s3; t <= d; end
  assign tx = t;
endmodule
