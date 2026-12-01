module top(input clk, output led);
  // lfsr_slow over columns 37/38 with one vertical and one horizontal hop (both board-proven):
  // prescaler a (37,31)->(37,30); registered tick t1 at (37,30) N20 -> LE I20 -> C4(-1,0,7) -> (37,31) line 28;
  // b + eb + t2 in (37,31); t2 at N12 -> I12 -> (38,31) line 20; LFSR l[6:0] + LED register in (38,31).
  reg [16:0] a = 0; reg ea = 0; reg t1 = 0;
  reg [5:0]  b = 0; reg eb = 0;
  reg t2 = 0;
  reg [6:0]  l = 0;             // 7-bit XNOR LFSR, x^7 + x^6 + 1 (all-zero = power-up state is valid)
  always @(posedge clk) begin
    a <= a + 1'b1;  ea <= a[16];
    t1 <= a[16] & ~ea;
    b <= b + t1;    eb <= b[5];
    t2 <= b[5] & ~eb;
    if (t2) l <= {l[5:0], ~(l[6] ^ l[5])};
  end
  assign led = l[0];
endmodule
