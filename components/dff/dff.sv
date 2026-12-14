module dff #(parameter integer WIDTH=1) (
input wire clk,
input wire rst_n,
input wire [WIDTH-1:0] d,
output reg [WIDTH-1:0] q
);
always @(posedge clk or negedge rst_n) if (!rst_n) q <= 0; else q <= d;
endmodule
