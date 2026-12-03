// Feed-through test (2026-12-03): board-proven v37d with its plain register r at (37,31) removed. d3 (37,29) has no
// direct hop into the LED LAB (38,31), so pnr (PNR_FEEDTHRU=1) routes it through ONE combinational feed-through LE in
// (37,31): (37,29) I22 -> C4(-1,-1,8) -> (37,31) line 19 -> feed-through LUT (datad/datac -> combout) -> LE_BUFFER I12 ->
// (38,31) line 20 -> l (LED reg). Same hops and clock tree as v37d; only the (37,31) LE is comb instead of a register.
module top(input clk, output led);
  reg [18:0] c = 0; reg e = 0; reg d0 = 0, d1 = 0, d2 = 0, d3 = 0; reg l = 0;
  wire tk = c[18] & ~e;
  always @(posedge clk) begin
    c <= c + 1'b1; e <= c[18];
    d0 <= d0 ^ tk; d1 <= d1 ^ (tk & d0); d2 <= d2 ^ (tk & d0 & d1); d3 <= d3 ^ (tk & d0 & d1 & d2);
    l <= d3;
  end
  assign led = l;
endmodule
