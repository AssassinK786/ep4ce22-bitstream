// 6j column-38 chain test, dest row 31, source row 29, entry idx 198 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, b = 0, c = 0, d = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; b <= p30; c <= b; d <= c; t <= d; end
  assign tx = t;
endmodule
