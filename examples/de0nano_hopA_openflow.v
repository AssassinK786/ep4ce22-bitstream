// 6e hop test: rx pin reg (38,32) -> a (38,32) slot K1 -> [38->39 hop under test] b (39,32) -> [39->38 board-proven buffer 24] t = tx pin reg (38,32) N2
module top(input clk, input rx, output tx);
  reg a = 0, b = 0, t = 0;
  always @(posedge clk) begin a <= rx; b <= a; t <= b; end
  assign tx = t;
endmodule
