// single-hop R4 test (column 34): prescaler a + b in column 34 ((34,32) -> (34,31)); s <= b[5] at (34,31) N12 -> ONE R4 hop
// LE_BUFFER(34,31) I13 -> R4 X34 Y31 I5 -> (38,31) line 19 (row_horiz_38 R4 entry, phases 1/2/3 measured) -> LED reg in (38,31).
// b[5] toggles every 2^22 clocks: period 2^23.
module top(input clk, output led);
  reg [16:0] a = 0; reg ea = 0; reg [5:0] b = 0; reg s = 0; reg r = 0;
  wire t1 = a[16] & ~ea;
  always @(posedge clk) begin a <= a + 1'b1; ea <= a[16]; b <= b + t1; s <= b[5]; r <= s; end
  assign led = r;
endmodule
