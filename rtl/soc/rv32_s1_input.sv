module rv32_s1_input (
  input logic clk, rst, dev_write, dev_commit,
  input logic [31:0] dev_addr, dev_wdata,
  output logic present, fault, key_pending,
  output logic [31:0] value,
  input logic key_valid, key_down,
  input logic [7:0] key_code
);
  `include "s1.svh"
  logic [8:0] head;
  logic valid, full, overflow;
  assign key_pending = valid;
  assign present = dev_addr[31:8] == S1_INPUT_BASE[31:8];
  wire update = present && dev_write && dev_commit;
  rv32_s1_fifo #(.WIDTH(9)) events (
    .clk, .rst, .push(key_valid), .data({key_down, key_code}), .head,
    .valid, .full, .overflow, .pop(update && dev_addr == S1_INPUT_ACK),
    .clear(update && dev_addr == S1_INPUT_CLEAR)
  );
  always_comb begin
    value = 0;
    case (dev_addr)
      S1_INPUT_STATUS: begin
        fault = dev_write;
        value = {29'd0, overflow, full, valid};
      end
      S1_INPUT_HEAD: begin
        fault = dev_write;
        if (valid) value = {1'b1, head[8] ? 3'd1 : 3'd2, 20'd0, head[7:0]};
      end
      S1_INPUT_ACK: fault = !dev_write || dev_wdata != 1 || !valid;
      S1_INPUT_CLEAR: fault = !dev_write || dev_wdata != 1;
      default: fault = 1;
    endcase
  end
endmodule
