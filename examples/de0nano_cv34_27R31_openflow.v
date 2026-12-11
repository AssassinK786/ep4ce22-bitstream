// 6o column-34 chain test, dest row 31, source row 32, entry col_vert_34.json:27 (R)
module top(input clk, input rx, output tx);
  reg a = 0, x37 = 0, x36 = 0, x35 = 0, b = 0, c = 0, y37 = 0, d = 0, t = 0;
  always @(posedge clk) begin a <= rx; x37 <= a; x36 <= x37; x35 <= x36; b <= x35; c <= b; y37 <= c; d <= y37; t <= d; end
  assign tx = t;
endmodule
