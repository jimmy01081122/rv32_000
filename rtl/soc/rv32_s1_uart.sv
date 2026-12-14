// Simulated console. RX is a one-cycle event, TX uses held valid/ready.
module rv32_s1_uart (
  input logic clk, rst, dev_write, dev_commit,
  input logic [31:0] dev_addr, dev_wdata,
  output logic dev_present, dev_error,
  output logic [31:0] dev_rdata,
  input logic rx_valid, tx_ready,
  input logic [7:0] rx_data,
  output logic tx_valid,
  output logic [7:0] tx_data
);
  `include "s1.svh"
  logic rx_available, rx_overflow, rx_full, tx_full, tx_overflow;
  logic [7:0] rx_head;
  assign dev_present = dev_addr[31:8] == S1_UART_BASE[31:8];
  wire update = dev_present && dev_write && dev_commit;
  rv32_s1_fifo rx (
    .clk, .rst, .push(rx_valid), .data(rx_data), .head(rx_head),
    .valid(rx_available), .full(rx_full), .overflow(rx_overflow),
    .pop(update && dev_addr == S1_UART_RX_ACK), .clear(update && dev_addr == S1_UART_CLEAR)
  );
  rv32_s1_fifo tx (
    .clk, .rst, .push(update && dev_addr == S1_UART_TX), .data(dev_wdata[7:0]),
    .head(tx_data), .valid(tx_valid), .full(tx_full), .overflow(tx_overflow),
    .pop(tx_ready), .clear(1'b0)
  );
  always_comb begin
    dev_rdata = 0;
    case (dev_addr)
      S1_UART_STATUS: begin
        dev_error = dev_write;
        dev_rdata = {28'd0, !tx_valid, rx_overflow, !tx_full, rx_available};
      end
      S1_UART_RX_HEAD: begin
        dev_error = dev_write;
        dev_rdata = {rx_available, 23'd0, rx_head};
      end
      S1_UART_RX_ACK: dev_error = !dev_write || dev_wdata != 1 || !rx_available;
      S1_UART_CLEAR: dev_error = !dev_write || dev_wdata != 1;
      S1_UART_TX: dev_error = !dev_write || dev_wdata[31:8] != 0 || tx_full;
      default: dev_error = 1;
    endcase
  end
endmodule
