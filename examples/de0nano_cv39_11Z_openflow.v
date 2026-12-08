// 6g column-39 chain test, dest row 29, entry idx 11 (Z)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, a = 0, b = 0, c = 0, d = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; a <= p31; b <= a; c <= b; d <= c; u30 <= d; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
