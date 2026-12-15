// Synchronous reset: rst_n is sampled at the clock edge (IEEE 91 labels C1 / 1D / 1R show the dependency).
// INIT: value loaded by reset (default 0).
module sdff #(parameter integer WIDTH=1, parameter [63:0] INIT=0) (
input wire clk,
input wire rst_n,
input wire [WIDTH-1:0] d,
output reg [WIDTH-1:0] q
);
always @(posedge clk) if (!rst_n) q <= INIT[WIDTH-1:0]; else q <= d;
endmodule
