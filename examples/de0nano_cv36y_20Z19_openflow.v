// 6n column-36 chain test, dest row 19, source row 18, entry col_vert_36.json:20 (Z)
module top(input clk, input rx, output tx);
  reg p32 = 0, p31 = 0, p30 = 0, p29 = 0, p28 = 0, p27 = 0, p26 = 0, p25 = 0, p24 = 0, p23 = 0, p22 = 0, p21 = 0, p20 = 0, p19 = 0, a = 0, x = 0, b = 0, c = 0, y = 0, d = 0, u20 = 0, u21 = 0, u22 = 0, u23 = 0, u24 = 0, u25 = 0, u26 = 0, u27 = 0, u28 = 0, u29 = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p32 <= rx; p31 <= p32; p30 <= p31; p29 <= p30; p28 <= p29; p27 <= p28; p26 <= p27; p25 <= p26; p24 <= p25; p23 <= p24; p22 <= p23; p21 <= p22; p20 <= p21; p19 <= p20; a <= p19; x <= a; b <= x; c <= b; y <= c; d <= y; u20 <= d; u21 <= u20; u22 <= u21; u23 <= u22; u24 <= u23; u25 <= u24; u26 <= u25; u27 <= u26; u28 <= u27; u29 <= u28; u30 <= u29; u31 <= u30; t <= u31; end
  assign tx = t;
endmodule
