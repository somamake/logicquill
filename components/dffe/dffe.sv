// INIT: value loaded by reset (default 0).
module dffe #(parameter integer WIDTH=1, parameter [63:0] INIT=0) (
input wire clk,
input wire rst_n,
input wire [WIDTH-1:0] d,
input wire en,
output reg [WIDTH-1:0] q
);
always @(posedge clk or negedge rst_n) if (!rst_n) q <= INIT[WIDTH-1:0]; else if (en) q <= d;
endmodule
