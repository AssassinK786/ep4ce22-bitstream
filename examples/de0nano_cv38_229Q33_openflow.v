// 6j column-38 chain test, dest row 33, source row 32, entry idx 229 (R)
module top(input clk, input rx, output tx);
  reg b = 0, c = 0, d = 0, t = 0;
  always @(posedge clk) begin b <= rx; c <= b; d <= c; t <= d; end
  assign tx = t;
endmodule
