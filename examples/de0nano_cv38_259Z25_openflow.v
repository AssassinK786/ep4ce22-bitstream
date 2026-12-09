// 6j column-38 chain test, dest row 25, source row 23, entry idx 259 (Z)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, p29 = 0, p28 = 0, p27 = 0, p26 = 0, p25 = 0, p24 = 0, b = 0, c = 0, d = 0, u26 = 0, u27 = 0, u28 = 0, u29 = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; p29 <= p30; p28 <= p29; p27 <= p28; p26 <= p27; p25 <= p26; p24 <= p25; b <= p24; c <= b; d <= c; u26 <= d; u27 <= u26; u28 <= u27; u29 <= u28; u30 <= u29; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
