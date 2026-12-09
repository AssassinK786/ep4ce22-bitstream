// 6j column-38 chain test, dest row 29, source row 31, entry idx 123 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, b = 0, c = 0, d = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; b <= p32; c <= b; d <= c; u30 <= d; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
