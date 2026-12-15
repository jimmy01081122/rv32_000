// Full-duplex byte stream. A temporary disconnect retains both queues.
// The simulator supplies a new session identifier on either board's reset.
// Frames from an earlier session are rejected by the firmware.
module rv32_s4_comm (
  input logic clk, rst, dev_write, dev_commit,
  input logic [31:0] dev_addr, dev_wdata,
  output logic present, fault,
  output logic [31:0] value,
  input logic link_up, link_rx_valid, link_tx_ready,
  input logic [31:0] link_session,
  input logic [7:0] link_rx_data,
  output logic link_rx_ready, link_tx_valid,
  output logic [7:0] link_tx_data,
  output logic comm_pending
);
  `include "s1.svh"
  logic rx_valid_q, rx_full, rx_overflow, tx_valid_q, tx_full, tx_overflow;
  logic [7:0] rx_head;
  logic prev_up, changed;
  logic [31:0] prev_session;
  wire update = dev_write && dev_commit;
  assign present = dev_addr[31:8] == S1_COMM_BASE[31:8];
  assign link_rx_ready = !rst && link_up && !rx_full;
  assign link_tx_valid = !rst && link_up && tx_valid_q;
  assign comm_pending = rx_valid_q || changed;

  rv32_s1_fifo rx (
    .clk, .rst, .push(link_rx_valid && link_rx_ready), .data(link_rx_data),
    .pop(update && dev_addr == S1_COMM_RX_ACK), .head(rx_head),
    .valid(rx_valid_q), .full(rx_full), .overflow(rx_overflow), .clear(1'b0)
  );
  rv32_s1_fifo tx (
    .clk, .rst, .push(update && dev_addr == S1_COMM_TX), .data(dev_wdata[7:0]),
    .pop(link_tx_valid && link_tx_ready), .head(link_tx_data),
    .valid(tx_valid_q), .full(tx_full), .overflow(tx_overflow), .clear(1'b0)
  );

  always_comb begin
    value = 0;
    case (dev_addr)
      S1_COMM_STATUS: begin
        value = {26'd0, rx_full, !tx_valid_q, changed, link_up, !tx_full, rx_valid_q};
        fault = dev_write;
      end
      S1_COMM_TX: fault = !dev_write || |dev_wdata[31:8] || tx_full;
      S1_COMM_RX_HEAD: begin
        value = {rx_valid_q, 23'd0, rx_head};
        fault = dev_write;
      end
      S1_COMM_RX_ACK: fault = !dev_write || dev_wdata != 1 || !rx_valid_q;
      S1_COMM_SESSION: begin
        value = link_session;
        fault = dev_write;
      end
      S1_COMM_CLEAR: fault = !dev_write || dev_wdata != 1;
      default: fault = 1;
    endcase
  end

  always_ff @(posedge clk) begin
    if (rst) begin
      prev_up <= 0;
      prev_session <= 0;
      changed <= 0;
    end else begin
      prev_up <= link_up;
      prev_session <= link_session;
      if (prev_up != link_up || prev_session != link_session) changed <= 1;
      else if (update && dev_addr == S1_COMM_CLEAR) changed <= 0;
      assert (!rx_overflow && !tx_overflow);
    end
  end
endmodule
