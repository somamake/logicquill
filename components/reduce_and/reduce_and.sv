// Reduction AND of all bits of a. WIDTH is taken from the net driving a.
module reduce_and #(parameter integer WIDTH=1) (
input wire [WIDTH-1:0] a,
output wire y
);
assign y = &a;
endmodule
