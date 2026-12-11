// 6h column-37 chain test, dest row 30, entry idx 34 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, a = 0, b = 0, c = 0, d = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; a <= p30; b <= a; c <= b; d <= c; u31 <= d; t <= u31; end
  assign tx = t;
endmodule
