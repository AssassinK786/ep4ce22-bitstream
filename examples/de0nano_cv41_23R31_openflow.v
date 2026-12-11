// 6o column-41 chain test, dest row 31, source row 32, entry col_vert_41.json:23 (R)
module top(input clk, input rx, output tx);
  reg a = 0, x39 = 0, x40 = 0, b = 0, c = 0, y40 = 0, y39 = 0, d = 0, t = 0;
  always @(posedge clk) begin a <= rx; x39 <= a; x40 <= x39; b <= x40; c <= b; y40 <= c; y39 <= y40; d <= y39; t <= d; end
  assign tx = t;
endmodule
