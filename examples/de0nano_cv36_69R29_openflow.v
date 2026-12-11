// 6n column-36 chain test, dest row 29, source row 31, entry col_vert_36.json:69 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, a = 0, x = 0, b = 0, c = 0, y = 0, d = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; a <= p32; x <= a; b <= x; c <= b; y <= c; d <= y; u30 <= d; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
