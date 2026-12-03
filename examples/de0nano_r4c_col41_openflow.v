// single-hop R4 test (column 41): prescaler a + b in column 41 ((41,32) -> (41,31)); s <= b[5] at (41,31) N8 -> ONE R4 hop
// LE_BUFFER(41,31) I8 -> R4 X41 Y31 I20 -> (38,31) line 3 (row_horiz_38 R4 entry, phase 3 measured at 27/31) -> LED reg in (38,31).
// b[5] toggles every 2^22 clocks: period 2^23.
module top(input clk, output led);
  reg [16:0] a = 0; reg ea = 0; reg [5:0] b = 0; reg s = 0; reg r = 0;
  wire t1 = a[16] & ~ea;
  always @(posedge clk) begin a <= a + 1'b1; ea <= a[16]; b <= b + t1; s <= b[5]; r <= s; end
  assign led = r;
endmodule
