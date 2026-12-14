module comparator #(parameter integer WIDTH=3, parameter integer VALUE=3) (
input wire [WIDTH-1:0] a,
output wire hit
);
assign hit = (a == VALUE);
endmodule
