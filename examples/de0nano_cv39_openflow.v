// 6f column-39 vertical chain test (slot N of b = chain source buffer, see de0nano_cv39_<idx>_openflow.place): a (38,32) N4 -> [38->39 I4] b (39,32) -> [chain under test, dest row 31] c (39,31) N24 -> [39->38 I24] d (38,31) N0 -> [38 up link I1] t = tx pin reg (38,32) N2
module top(input clk, input rx, output tx);
  reg a = 0, b = 0, c = 0, d = 0, t = 0;
  always @(posedge clk) begin a <= rx; b <= a; c <= b; d <= c; t <= d; end
  assign tx = t;
endmodule
