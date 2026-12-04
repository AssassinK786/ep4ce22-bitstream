// UART TX test (8N1), message "DE0 open flow\r\n" streamed from an M9K ROM (bundle m9kgpio, work/pnr_<name>/rom.hex).
// The ROM holds the LINE LEVEL in bit 7 of every word: one word per bit time (256 bit times = one pass, 15 characters x 10 bits
// + idle). Baud generator b (chain, 0..DIV-1) -> tick t -> 8-bit address counter a (LUT ripple on MA0..7 = (38,32) N16..N30)
// -> M9K (address registered in the block) -> q[7] -> MQ7 register (38,31) N0 -> column-38 up link -> TX register at the
// GPIO_0 C11 slot (38,32) N2 (JP1 pin 35). Baud tick from a 14-bit phase accumulator (acc += 38 per clock, msb rising edge = tick): 115967 baud (+0.67 %).
module top(input clk, input [7:0] q, output [7:0] ma, output tx);
  reg [13:0] acc = 0; reg ep = 0; reg t = 0; reg [7:0] a = 0; reg txr = 0;
  wire [8:0] e;
  assign e[0] = t;
  genvar k;
  generate for (k = 0; k < 8; k = k + 1) begin : g
    assign e[k + 1] = e[k] & a[k];
    always @(posedge clk) a[k] <= a[k] ^ e[k];
  end endgenerate
  always @(posedge clk) begin
    acc <= acc + 14'd38;
    ep <= acc[13];
    t <= acc[13] & ~ep;
    txr <= q[7];
  end
  assign ma = a;
  assign tx = txr;
endmodule
