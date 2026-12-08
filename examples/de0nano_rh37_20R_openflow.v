// 6i row_horiz test: row_horiz_37 idx 20 (R) dest (37,31), source (41,31) buf 5
module top(input clk, input rx, output tx);
  reg p = 0, s = 0, c = 0, rp = 0, xr = 0, d = 0, t = 0;
  always @(posedge clk) begin p <= rx; s <= ~s; c <= s; rp <= c; xr <= c ^ rp; d <= xr; t <= p | ~d; end
  assign tx = t;
endmodule
