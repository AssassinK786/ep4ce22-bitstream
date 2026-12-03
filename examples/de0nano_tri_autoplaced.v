// three independent counters in columns 36, 37 and 39; each slow bit is re-registered in its own column (q*) and
// crosses to the LED LAB (38,31) over a board-proven hop (36: R4, 37: direct link, 39: direct link). Placed
// automatically (tools/pnr/auto.py). LED0 = c37[22] (period 2^23, ~6 Hz), LED1 = c39[23] (2^24, ~3 Hz),
// LED2 = c36b[3] (21-bit c36 + 4-bit c36b counting its wraps: period 2^25, ~1.5 Hz).
module top(input clk, output [2:0] led);
  reg [22:0] c37 = 0; reg [23:0] c39 = 0; reg [20:0] c36 = 0; reg e36 = 0; reg [3:0] c36b = 0;
  reg q37 = 0, q39 = 0, q36 = 0; reg [2:0] r = 0;
  always @(posedge clk) begin
    c37 <= c37 + 1'b1; c39 <= c39 + 1'b1; c36 <= c36 + 1'b1; e36 <= c36[20]; c36b <= c36b + (e36 & ~c36[20]);
    q37 <= c37[22]; q39 <= c39[23]; q36 <= c36b[3]; r <= {q36, q39, q37};
  end
  assign led = r;
endmodule
