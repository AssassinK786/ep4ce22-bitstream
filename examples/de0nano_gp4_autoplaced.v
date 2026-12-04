// GPIO test 4 (qgpio behaviour): 22-bit prescaler p -> tick t (one pulse per 2^22 clocks = 83.9 ms) -> 4-bit counter k (carry chain
// whose four FFs ARE the GPIO slot registers at (38,32) N2/N4/N6/N8); the tick is passed down to LAB (38,31) (t2) for the LED counter kl
// (the four FFs are the LED0..3 slot registers). Pins: C11 = k0 (toggles every tick), B11 = k1, A12 = k2, B12 = k3 (every 8 ticks);
// LED0..3 = the same bits (one clock later); LED4..7 are not in the design (the bundle drives them low).
module top(input clk, output [3:0] led, output [3:0] g);
  reg [21:0] p = 0; reg ep = 0; reg t = 0; reg t2 = 0; reg [3:0] k = 0; reg [3:0] kl = 0;
  always @(posedge clk) begin
    p <= p + 1'b1;
    ep <= p[21];
    t <= p[21] & ~ep;
    t2 <= t;
    k <= k + t;
    kl <= kl + t2;
  end
  assign g = k;
  assign led = kl;
endmodule
