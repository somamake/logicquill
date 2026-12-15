// {hi, lo}: hi (upper pin) becomes the upper bits. Input widths are taken from the connected nets.
module concat #(parameter integer HI_WIDTH=1, parameter integer LO_WIDTH=1) (
input wire [HI_WIDTH-1:0] hi,
input wire [LO_WIDTH-1:0] lo,
output wire [HI_WIDTH+LO_WIDTH-1:0] y
);
assign y = {hi, lo};
endmodule
