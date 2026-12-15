// VALUE is 64 bits wide so that WIDTH up to 64 works (an integer parameter is 32 bits).
module constant #(parameter integer WIDTH=1, parameter [63:0] VALUE=0) (
output wire [WIDTH-1:0] y
);
assign y = VALUE[WIDTH-1:0];
endmodule
