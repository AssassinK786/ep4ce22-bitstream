// 6k hop ladder ho39_10R row 31 hops 39:10,38:36 (Z index None)
module top(input clk, input rx, output tx);
  reg p32 = 0, s0 = 0, s1 = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; s0 <= p32; s1 <= s0; d <= s1; t <= d; end
  assign tx = t;
endmodule
