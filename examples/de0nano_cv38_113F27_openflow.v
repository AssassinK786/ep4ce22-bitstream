// 6j column-38 chain test, dest row 27, source row 31, entry idx 113 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, b = 0, c = 0, d = 0, u28 = 0, u29 = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; b <= p32; c <= b; d <= c; u28 <= d; u29 <= u28; u30 <= u29; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
