// UART echo, 8N1, 9600 baud from the 50 MHz clock. RX = JP1 pin 38 (D11, the flow's pin register is the synchroniser), TX = JP1 pin 35 (C11), LED0..7 = last received byte (LED0 = bit 0).
// echo4 (2026-12-07): 37 LEs. 4x-oversampling tick from a free-running 14-bit accumulator (K = 13: 1260 clocks per tick, 5040 per bit = 3.2 % fast;
// the sample points stay inside the bit for the whole frame), 2-bit phase counter reset while idle (the 3rd tick after the start edge = first event,
// then every 4th tick = one event per bit, near the bit centre), 5-bit Johnson event counter (10 states: 0 = start check, 1..8 = d0..d7, 9 = stop
// centre), ONE 8-bit register that is both the receive shifter and the transmit rotator (LED0..7). The stop-bit centre starts the echo
// on the same grid: start bit, d0..d7 (the register rotates, the LEDs show the byte again afterwards), stop bit, then idle. Half duplex:
// a start bit arriving while the echo runs is not seen (send bytes >= 2 byte times apart).
module top(input clk, input rx, output tx, output [7:0] led);
  parameter K = 13;
  reg [13:0] acc = 0; reg tk = 0;
  reg [1:0] ph = 0;
  reg ev = 0, act = 0, txm = 0, sh = 0, din = 0, m = 0, t = 0;
  reg [4:0] c = 0;
  reg [7:0] sr = 0;
  wire [14:0] sum = {1'b0, acc} + K;
  wire cend = c[4] & ~c[3];          // Johnson state 9
  wire mid  = c[3] | c[0];           // Johnson states 1..8
  always @(posedge clk) begin
    acc <= sum[13:0];
    tk <= sum[14];
    ph[0] <= act & (ph[0] ^ tk);
    ph[1] <= act & (ph[1] ^ (ph[0] & tk));
    ev <= tk & (ph == 2'd2);
    if (!act) begin if (!rx & t) act <= 1'b1; end   // t = 0 only in the first clock after configuration (pin register powers up 0)
    else if (ev & txm & cend) act <= 1'b0;
    if (ev & cend) txm <= ~txm;
    if (ev) c <= {c[3:0], ~c[4]};
    sh <= ev & mid;
    din <= txm ? sr[0] : rx;
    if (sh) sr <= {din, sr[7:1]};
    m <= mid ? sr[0] : c[4];
    t <= ~txm | m;
  end
  assign tx = t;
  assign led = sr;
endmodule
