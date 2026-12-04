// M9K ROM test. Prescaler p (23-bit chain) -> tick t once every 2^23 clocks (~6 per s); 8-bit address counter a
// as LUT ripple logic (no carry chain: a chain ending at N30 is not decoded) on the MA slots (38,32) N16..N30;
// a addresses M9K_X33_Y31 (ROM 256x8, address registered in the M9K); data q -> pnr's inserted register at the MQ
// slot (38,31) -> l -> LED0..7. ROM contents: work/pnr_rom8/rom.hex, written by emit.py via fuzz/m9k_init33.json.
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
