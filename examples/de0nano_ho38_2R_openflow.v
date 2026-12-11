// 6k hop ladder ho38_2R row 31 hops 39:8,40:1,38:2 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, s0 = 0, s1 = 0, s2 = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; s0 <= p32; s1 <= s0; s2 <= s1; d <= s2; t <= d; end
  assign tx = t;
endmodule
