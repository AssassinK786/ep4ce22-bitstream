// 6j column-38 chain test, dest row 30, source row 32, entry idx 145 (R)
module top(input clk, input rx, output tx);
  reg b = 0, c = 0, d = 0, u31 = 0, t = 0;
  always @(posedge clk) begin b <= rx; c <= b; d <= c; u31 <= d; t <= u31; end
  assign tx = t;
endmodule
