// 6n column-36 chain test, dest row 31, source row 30, entry col_vert_36.json:68 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, a = 0, x = 0, b = 0, c = 0, y = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; a <= p31; x <= a; b <= x; c <= b; y <= c; d <= y; t <= d; end
  assign tx = t;
endmodule
