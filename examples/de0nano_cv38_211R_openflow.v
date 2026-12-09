// 6j column-38 chain test, dest row 31, source row 33, entry idx 211 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, b = 0, c = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; b <= p32; c <= b; d <= c; t <= d; end
  assign tx = t;
endmodule
