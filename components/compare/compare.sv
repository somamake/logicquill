// Unsigned comparison of two values.
module compare #(parameter integer WIDTH=4) (
input wire [WIDTH-1:0] a,
input wire [WIDTH-1:0] b,
output wire eq,
output wire lt,
output wire gt
);
assign eq = a == b;
assign lt = a < b;
assign gt = a > b;
endmodule
