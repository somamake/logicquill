module nand3 #(parameter integer WIDTH=1) (
input wire [WIDTH-1:0] a,
input wire [WIDTH-1:0] b,
input wire [WIDTH-1:0] c,
output wire [WIDTH-1:0] y
);
assign y = ~(a & b & c);
endmodule
