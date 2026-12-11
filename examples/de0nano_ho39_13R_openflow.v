// 6k hop ladder ho39_13R row 32 hops 39:13,38:36 (Z index None)
module top(input clk, input rx, output tx);
  reg s0 = 0, s1 = 0, d = 0, t = 0;
  always @(posedge clk) begin s0 <= rx; s1 <= s0; d <= s1; t <= d; end
  assign tx = t;
endmodule
