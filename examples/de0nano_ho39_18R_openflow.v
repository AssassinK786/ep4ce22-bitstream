// 6k hop ladder ho39_18R row 32 hops 37:10,39:18,38:36 (Z index None)
module top(input clk, input rx, output tx);
  reg s0 = 0, s1 = 0, s2 = 0, d = 0, t = 0;
  always @(posedge clk) begin s0 <= rx; s1 <= s0; s2 <= s1; d <= s2; t <= d; end
  assign tx = t;
endmodule
