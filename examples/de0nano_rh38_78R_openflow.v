// 6i row_horiz test: row_horiz_38 idx 78 (R) dest (38,30), source (41,30) buf 14
module top(input clk, input rx, output tx);
  reg p = 0, s = 0, c = 0, rp = 0, xr = 0, u31 = 0, t = 0;
  always @(posedge clk) begin p <= rx; s <= ~s; c <= s; rp <= c; xr <= c ^ rp; u31 <= xr; t <= p | ~u31; end
  assign tx = t;
endmodule
