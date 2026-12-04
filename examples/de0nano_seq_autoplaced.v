// Item 4: ROM-programmed LED sequencer (M9K program memory, bundle m9k33). Program counter a (LUT ripple on MA0..7,
// (38,32) N16..N30) steps on tick t (once every 2^23 clocks, ~6 steps/s). ROM word: bits 6..0 -> LED0..6, bit 7 = "last
// word": shown on LED7, and at the next tick the program counter jumps back to 0. q[7] reaches the PC through pnr's
// register at MQ7 = (38,31) N0 and the column-38 up link (I1 -> (38,32) line 29). Program: work/pnr_seq/rom.hex.
module top(input clk, input [7:0] q, output [7:0] ma, output [7:0] led);
  reg [22:0] p = 0; reg ep = 0; reg t = 0; reg [7:0] a = 0; reg [7:0] l = 0;
  wire [8:0] e;
  assign e[0] = t;
  genvar k;
  generate for (k = 0; k < 8; k = k + 1) begin : g
    assign e[k + 1] = e[k] & a[k];
    always @(posedge clk) a[k] <= (t & q[7]) ? 1'b0 : a[k] ^ e[k];
  end endgenerate
  always @(posedge clk) begin
    p <= p + 1'b1;
    ep <= p[22];
    t <= p[22] & ~ep;
    l <= q;
  end
  assign ma = a;
  assign led = l;
endmodule
