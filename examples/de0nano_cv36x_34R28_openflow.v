// 6n column-36 chain test, dest row 28, source row 27, entry col_vert_36.json:34 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, p29 = 0, p28 = 0, a = 0, x = 0, b = 0, c = 0, y = 0, d = 0, u29 = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; p29 <= p30; p28 <= p29; a <= p28; x <= a; b <= x; c <= b; y <= c; d <= y; u29 <= d; u30 <= u29; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
