// 6o column-34 chain test, dest row 31, source row 29, entry col_vert_34.json:28 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, a = 0, x37 = 0, x36 = 0, x35 = 0, b = 0, c = 0, y37 = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; a <= p30; x37 <= a; x36 <= x37; x35 <= x36; b <= x35; c <= b; y37 <= c; d <= y37; t <= d; end
  assign tx = t;
endmodule
