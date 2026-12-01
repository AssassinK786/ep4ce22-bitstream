// two independent counters in columns 37 and 39; each slow bit is re-registered in its own column and crosses to
// the LED LAB (38,31) over a board-proven direct link; column 38 combines them. Placed automatically.
// LED0 = c37[22] (period 2^23, ~6 Hz), LED1 = c39[23] (2^24, ~3 Hz), LED2 = LED0 XOR LED1.
module top(input clk, output [2:0] led);
  reg [22:0] c37 = 0; reg [23:0] c39 = 0;
  reg q37 = 0, q39 = 0; reg [2:0] r = 0;
  always @(posedge clk) begin
    c37 <= c37 + 1'b1; c39 <= c39 + 1'b1;
    q37 <= c37[22]; q39 <= c39[23]; r <= {q37 ^ q39, q39, q37};
  end
  assign led = r;
endmodule
