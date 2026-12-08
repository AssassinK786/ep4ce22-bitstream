// 6i row_horiz test: row_horiz_38 idx 37 (R) dest (38,32), source (36,32) buf 12
module top(input clk, input rx, output tx);
  reg p = 0, s = 0, c = 0, rp = 0, xr = 0, t = 0;
  always @(posedge clk) begin p <= rx; s <= ~s; c <= s; rp <= c; xr <= c ^ rp; t <= p | ~xr; end
  assign tx = t;
endmodule
