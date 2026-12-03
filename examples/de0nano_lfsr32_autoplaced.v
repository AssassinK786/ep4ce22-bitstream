// lfsr32.v with the step enable t2 duplicated: four identical registers t2a..t2d (same D, same cycle), kept apart
// by (* keep *) on their always blocks so each copy can drive one board-proven hop (one hop buffer per net). Logic function and timing
// are identical to lfsr32.v: 32-bit XNOR LFSR (taps 32,22,2,1) stepped every 2^23 clocks; LED0..7 = l[7:0].
module top(input clk, output [7:0] led);
  reg [16:0] a = 0; reg ea = 0; reg [5:0] b = 0; reg eb = 0;
  reg t2a = 0, t2b = 0, t2c = 0, t2d = 0;
  reg [31:0] l = 0;
  wire t1 = a[16] & ~ea;
  wire s = b[5] & ~eb;
  always @(posedge clk) begin
    a <= a + 1'b1; ea <= a[16]; b <= b + t1; eb <= b[5];
    if (t2a) l[7:0] <= {l[6:0], ~(l[31] ^ l[21] ^ l[1] ^ l[0])};
    if (t2b) l[15:8] <= l[14:7];
    if (t2c) l[23:16] <= l[22:15];
    if (t2d) l[31:24] <= l[30:23];
  end
  (* keep *) always @(posedge clk) t2a <= s;
  (* keep *) always @(posedge clk) t2b <= s;
  (* keep *) always @(posedge clk) t2c <= s;
  (* keep *) always @(posedge clk) t2d <= s;
  assign led = l[7:0];
endmodule
