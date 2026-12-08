// 6g column-39 chain test, dest row 23, entry idx 32 (Z)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, p29 = 0, p28 = 0, p27 = 0, p26 = 0, p25 = 0, a = 0, b = 0, c = 0, d = 0, u24 = 0, u25 = 0, u26 = 0, u27 = 0, u28 = 0, u29 = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; p29 <= p30; p28 <= p29; p27 <= p28; p26 <= p27; p25 <= p26; a <= p25; b <= a; c <= b; d <= c; u24 <= d; u25 <= u24; u26 <= u25; u27 <= u26; u28 <= u27; u29 <= u28; u30 <= u29; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
