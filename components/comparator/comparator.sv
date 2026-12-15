module comparator #(parameter integer WIDTH=3, parameter [63:0] VALUE=3) (
input wire [WIDTH-1:0] a,
output wire hit
);
assign hit = (a == VALUE[WIDTH-1:0]);
endmodule
