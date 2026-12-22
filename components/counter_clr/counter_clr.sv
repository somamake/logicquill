// Counter with synchronous clear. clr has priority over en: clr=1 makes q 0 at the next clock edge.
// MAX: last value; the count returns to 0 after MAX (0 = full range, wraps at 2**WIDTH-1).
module counter_clr #(parameter integer WIDTH=3, parameter [63:0] MAX=0) (
input wire clk,
input wire rst_n,
input wire clr,
input wire en,
output reg [WIDTH-1:0] q
);
always @(posedge clk or negedge rst_n)
  if (!rst_n) q <= 0;
  else if (clr) q <= 0;
  else if (en) q <= (MAX != 0 && q == MAX[WIDTH-1:0]) ? {WIDTH{1'b0}} : q + 1'b1;
endmodule
