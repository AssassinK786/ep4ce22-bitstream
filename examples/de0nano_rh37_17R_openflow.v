// 6i row_horiz test: row_horiz_37 idx 17 (R) dest (37,29), source (34,29) buf 13
module top(input clk, input rx, output tx);
  reg p = 0, s = 0, c = 0, rp = 0, xr = 0, d = 0, u30 = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p <= rx; s <= ~s; c <= s; rp <= c; xr <= c ^ rp; d <= xr; u30 <= d; u31 <= u30; t <= p | ~u31; end
  assign tx = t;
endmodule
