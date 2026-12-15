// Synchronous reset: rst_n is sampled at the clock edge (IEEE 91 labels C1 / 1D / 1R show the dependency).
module sdff #(parameter integer WIDTH=1) (
input wire clk,
input wire rst_n,
input wire [WIDTH-1:0] d,
output reg [WIDTH-1:0] q
);
always @(posedge clk) if (!rst_n) q <= 0; else q <= d;
endmodule
