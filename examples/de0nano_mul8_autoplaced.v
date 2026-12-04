// 9x9 multiplier test (bundle mul42): a (8-bit, ~6 steps/s) on MA0..7 feeds BOTH inputs of DSPMULT_X42_Y31;
// a as LUT ripple logic on (38,32) N16..N30; product bits p[7:0] = (a*a)[7:0] arrive as q on the MP slots
// (38,31) -> pnr inserted register -> l -> LED0..7.
//
module top(input clk, input [7:0] q, output [7:0] ma, output [7:0] led);
  reg [22:0] p = 0; reg ep = 0; reg t = 0; reg [7:0] a = 0; reg [7:0] l = 0;
  wire [8:0] e;
  assign e[0] = t;
  genvar k;
  generate for (k = 0; k < 8; k = k + 1) begin : g
    assign e[k + 1] = e[k] & a[k];
    always @(posedge clk) a[k] <= a[k] ^ e[k];
  end endgenerate
  always @(posedge clk) begin
    p <= p + 1'b1;
    ep <= p[22];
    t <= p[22] & ~ep;        // one clock per 2^23 (rising edge of p[22])
    l <= q;
  end
  assign ma = a;
  assign led = l;
endmodule
