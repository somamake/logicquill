module add #(parameter integer WIDTH=4) (
input wire [WIDTH-1:0] a,
input wire [WIDTH-1:0] b,
output wire [WIDTH-1:0] s,
output wire co
);
assign {co, s} = a + b;
endmodule
