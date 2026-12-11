// 6n column-36 chain test, dest row 30, source row 32, entry col_vert_36.json:36 (R)
module top(input clk, input rx, output tx);
  reg a = 0, x = 0, b = 0, c = 0, y = 0, d = 0, u31 = 0, t = 0;
  always @(posedge clk) begin a <= rx; x <= a; b <= x; c <= b; y <= c; d <= y; u31 <= d; t <= u31; end
  assign tx = t;
endmodule
