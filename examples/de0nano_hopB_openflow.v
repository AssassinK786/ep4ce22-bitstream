// 6e hop test: rx -> a (38,32) N4 -> [38->39 buf 4, board PASS 6e] b (39,32) N0 -> [39->40 buf 0] c (40,32) slot K -> [40->39 hop under test] d (39,32) N24 -> [39->38 buf 24 PASS] t = tx pin reg
module top(input clk, input rx, output tx);
  reg a = 0, b = 0, c = 0, d = 0, t = 0;
  always @(posedge clk) begin a <= rx; b <= a; c <= b; d <= c; t <= d; end
  assign tx = t;
endmodule
