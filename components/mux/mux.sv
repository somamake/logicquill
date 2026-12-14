module mux #(parameter integer WIDTH=1) (
input wire [WIDTH-1:0] a,
input wire [WIDTH-1:0] b,
input wire sel,
output wire [WIDTH-1:0] q
);
assign q = sel ? b : a;
endmodule
