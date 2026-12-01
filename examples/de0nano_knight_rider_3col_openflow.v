// open-flow "Knight Rider" over columns 37, 38, 39 using only board-proven hops:
//  column 39: c[10:0] + e + toggle d3 in (39,32) (d3 at N2) -> LE I3 -> C4 X38 Y28 I13 -> (39,31) line 29 (phase 3, v39c);
//             e2 + b39[11:0] in (39,31); r39 <= b39[11] at N24 -> I24 -> (38,31) line 12 (hzC): r39 toggles every 2^22.
//  column 37: a (37,31 N16 -> 37,30) + ea + t1 (37,30 N20) -> LE I20 -> C4(-1,0,7) -> (37,31) line 28 (v37b);
//             b + eb + t2 in (37,31), t2 at N12 -> I12 -> (38,31) line 20 (hzA): t2 pulses every 2^23.
//  column 38 (38,31): m toggles on t2; every edge of r39 while m = 1 steps k (4-bit carry chain);
//             LED[i] = (pos == i), pos = k[3] ? ~k[2:0] : k[2:0]  (bouncing dot, 2 steps dwell at the ends).
module top(input clk, output [7:0] led);
  reg [10:0] c = 0; reg e = 0; reg d3 = 0; reg e2 = 0; reg [11:0] b39 = 0; reg r39 = 0;
  reg [16:0] a = 0; reg ea = 0; reg t1 = 0; reg [5:0] b = 0; reg eb = 0; reg t2 = 0;
  reg m = 0; reg er = 0; reg s = 0; reg [3:0] k = 0; reg [7:0] l = 0;
  wire [2:0] pos = k[3] ? ~k[2:0] : k[2:0];
  integer i;
  always @(posedge clk) begin
    c <= c + 1'b1; e <= c[10]; d3 <= d3 ^ (c[10] & ~e);
    e2 <= d3; b39 <= b39 + (d3 ^ e2); r39 <= b39[11];
    a <= a + 1'b1; ea <= a[16]; t1 <= a[16] & ~ea; b <= b + t1; eb <= b[5]; t2 <= b[5] & ~eb;
    m <= m ^ t2; er <= r39; s <= (r39 ^ er) & m; k <= k + s;
    for (i = 0; i < 8; i = i + 1) l[i] <= (pos == i);
  end
  assign led = l;
endmodule
