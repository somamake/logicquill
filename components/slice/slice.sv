// Bits [LSB+WIDTH-1:LSB] of a. IN_WIDTH is taken from the connected net (component.json "derived").
module slice #(parameter integer IN_WIDTH=1, parameter integer LSB=0, parameter integer WIDTH=1) (
input wire [IN_WIDTH-1:0] a,
output wire [WIDTH-1:0] y
);
assign y = a[LSB +: WIDTH];
endmodule
