// 6h column-37 chain test, dest row 31, entry idx 64 (R)
module top(input clk, input rx, output tx);
  reg a = 0, b = 0, c = 0, d = 0, t = 0;
  always @(posedge clk) begin a <= rx; b <= a; c <= b; d <= c; t <= d; end
  assign tx = t;
endmodule
