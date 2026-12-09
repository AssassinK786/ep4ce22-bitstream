// 6j column-38 chain test, dest row 26, source row 25, entry idx 270 (R)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, p29 = 0, p28 = 0, p27 = 0, p26 = 0, b = 0, c = 0, d = 0, u27 = 0, u28 = 0, u29 = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; p29 <= p30; p28 <= p29; p27 <= p28; p26 <= p27; b <= p26; c <= b; d <= c; u27 <= d; u28 <= u27; u29 <= u28; u30 <= u29; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
