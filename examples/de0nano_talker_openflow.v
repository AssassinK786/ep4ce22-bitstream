// DE0-Nano, open flow (no Quartus): see NOTES.md "6t part 7" for the build command; read C11 (JP1 pin 35) at 9600 8N1
// talker: sends "OPEN FLOW nn" CR LF at 9600 8N1 on C11, nn counts 00..99; about two lines per second. 50 MHz clock on R8.
// Built with the open flow only (yosys + tools/pnr). rx (D11) is only kept for the pin bundle: a low level holds the text.
module top(input clk, input rx, output tx);
  reg [16:0] acc = 0; reg tk = 0; (* keep *) reg tk2 = 0;                 // 25 / 2^17 * 50 MHz = 9537 baud (0.7 % slow)
  reg [9:0] sh = 0; reg [3:0] bc = 0;             // shifter (inverted: powers up 0 = idle), bits sent
  reg [3:0] ix = 0; reg [4:0] gap = 0;            // character, pause (in characters x 16)
  reg [3:0] lo = 0, hi = 0; reg t = 0, run = 0;
  wire [17:0] s = {1'b0, acc} + 18'd25;
  wire last = bc[3] & bc[0];                      // 9
  reg [6:0] ch;
  always @* case (ix)
    4'd0: ch = "O"; 4'd1: ch = "P"; 4'd2: ch = "E"; 4'd3: ch = "N"; 4'd4: ch = " "; 4'd5: ch = "F"; 4'd6: ch = "L"; 4'd7: ch = "O";
    4'd8: ch = "W"; 4'd9: ch = " "; 4'd10: ch = {3'b011, hi}; 4'd11: ch = {3'b011, lo}; 4'd12: ch = 7'h0d; 4'd13: ch = 7'h0a; default: ch = 7'h00;
  endcase
  wire send = (gap == 0) & ~(&ix[3:1]);
  always @(posedge clk) begin
    acc <= s[16:0]; tk <= s[17]; tk2 <= s[17]; run <= rx;
    t <= ~sh[0];
    if (tk) begin
      bc[0] <= ~bc[0] & ~last; bc[1] <= (bc[1] ^ bc[0]) & ~last; bc[2] <= (bc[2] ^ (bc[1] & bc[0])) & ~last; bc[3] <= (bc[3] ^ (bc[2] & bc[1] & bc[0])) & ~last;
      if (last) begin
        ix[0] <= ~ix[0]; ix[1] <= ix[1] ^ ix[0]; ix[2] <= ix[2] ^ (&ix[1:0]); ix[3] <= ix[3] ^ (&ix[2:0]);
        if (&ix) begin
          gap[0] <= ~gap[0]; gap[1] <= gap[1] ^ gap[0]; gap[2] <= gap[2] ^ (&gap[1:0]); gap[3] <= gap[3] ^ (&gap[2:0]); gap[4] <= gap[4] ^ (&gap[3:0]);
          if (gap == 0) begin
            if (lo == 9) begin lo <= 0; if (hi == 9) hi <= 0; else begin hi[0] <= ~hi[0]; hi[1] <= hi[1]^hi[0]; hi[2] <= hi[2]^(&hi[1:0]); hi[3] <= hi[3]^(&hi[2:0]); end end
            else begin lo[0] <= ~lo[0]; lo[1] <= lo[1]^lo[0]; lo[2] <= lo[2]^(&lo[1:0]); lo[3] <= lo[3]^(&lo[2:0]); end
          end
        end
      end
    end
    if (tk2) sh <= last ? (send & run ? ~{1'b1, 1'b0, ch, 1'b0} : 10'd0) : {1'b0, sh[9:1]};
  end
  assign tx = t;
endmodule
