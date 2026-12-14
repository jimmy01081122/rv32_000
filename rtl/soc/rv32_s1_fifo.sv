// A simultaneous pop frees one position before the push. Empty pops never
// consume an arriving event. Overflow wins over software clear.
module rv32_s1_fifo #(parameter integer WIDTH = 8) (
  input logic clk, rst, push, pop, clear,
  input logic [WIDTH-1:0] data,
  output logic [WIDTH-1:0] head,
  output logic valid, full, overflow
);
  logic [WIDTH-1:0] mem [0:15];
  logic [3:0] rd, wr;
  logic [4:0] count;
  assign valid = count != 0;
  assign full = count == 16;
  assign head = valid ? mem[rd] : '0;
  wire take = pop && valid;
  wire put = push && (!full || take);
  always_ff @(posedge clk) begin
    if (rst) begin
      rd <= 0;
      wr <= 0;
      count <= 0;
      overflow <= 0;
    end else begin
      if (put) begin
        mem[wr] <= data;
        wr <= wr + 1'b1;
      end
      if (take) rd <= rd + 1'b1;
      if (put != take) count <= put ? count + 1'b1 : count - 1'b1;
      if (push && !put) overflow <= 1;
      else if (clear) overflow <= 0;
      assert (count <= 16);
    end
  end
endmodule
