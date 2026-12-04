module top(input clk, input [1:0] key, input [3:0] sw, output [5:0] led);
  // pnr inserts one register per input pin at its fixed slot = first synchroniser stage.
  // SW0..3 -> LED0..3 (2nd stage s); KEY0 press toggles LED4; LED5 lights while KEY1 is pressed.
  reg [3:0] s = 0;
  reg k0a = 0, t = 0;              // k0a=0 at power-up: no false edge (edge needs k0a=1)
  always @(posedge clk) begin
    s <= sw;
    k0a <= key[0];
    if (k0a & ~key[0]) t <= ~t;       // falling edge of KEY0 (press); key[0] = pnr's pin register
  end
  assign led[3:0] = s;
  assign led[4] = t;
  assign led[5] = ~key[1];
endmodule
