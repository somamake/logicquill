// d = a - b (mod 2**WIDTH); bo (borrow) = 1 when a < b.
module sub #(parameter integer WIDTH=4) (
input wire [WIDTH-1:0] a,
input wire [WIDTH-1:0] b,
output wire [WIDTH-1:0] d,
output wire bo
);
assign {bo, d} = {1'b0, a} - {1'b0, b};
endmodule
