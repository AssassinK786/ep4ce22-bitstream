// Input pin test (JP1 pin 38 = GPIO_031 = D11): the pin level is registered at the input slot (38,32) N10, then copied to LED0 (A15) and to C11 (JP1 pin 35).
// LED0 lit = pin high; pin 35 follows pin 38 two clocks later (a level mirror: a UART TX wired to pin 38 comes back unchanged on pin 35 at any baud).
// The unused GPIO outputs (B11/A12/B12) and LED1..7 are driven low by the bundle.
module top(input clk, input rx, output led0, output tx);
  reg l = 0, t = 0;
  always @(posedge clk) begin
    l <= rx;
    t <= rx;
  end
  assign led0 = l;
  assign tx = t;
endmodule
