// 6h column-37 chain test, dest row 32, entry idx 47 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, a = 0, b = 0, c = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; a <= p32; b <= a; c <= b; d <= c; t <= d; end
  assign tx = t;
endmodule
