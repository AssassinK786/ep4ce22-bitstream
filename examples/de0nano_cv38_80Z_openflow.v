// 6j column-38 chain test, dest row 28, source row 27, entry idx 80 (Z)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, p29 = 0, p28 = 0, b = 0, c = 0, d = 0, u29 = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; p29 <= p30; p28 <= p29; b <= p28; c <= b; d <= c; u29 <= d; u30 <= u29; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
