// 6o column-35 chain test, dest row 30, source row 29, entry col_vert_35.json:11 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, a = 0, x37 = 0, x36 = 0, b = 0, c = 0, y36 = 0, y37 = 0, d = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; a <= p30; x37 <= a; x36 <= x37; b <= x36; c <= b; y36 <= c; y37 <= y36; d <= y37; u31 <= d; t <= u31; end
  assign tx = t;
endmodule
