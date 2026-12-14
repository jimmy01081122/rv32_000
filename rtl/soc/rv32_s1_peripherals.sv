// Shared reset and one outstanding native access from the LSU.
module rv32_s1_peripherals (
  input logic clk, rst, req_valid, req_wen,
  input logic [31:0] req_addr, req_wdata,
  input logic [3:0] req_byte_en,
  output logic req_ready, rsp_valid, rsp_error,
  output logic [31:0] rsp_rdata,
  input logic rsp_ready,
  input logic rx_valid, tx_ready,
  input logic [7:0] rx_data,
  output logic tx_valid,
  output logic [7:0] tx_data,
  output logic result_done,
  output logic [31:0] result,
  output logic [31:0] dev_addr, dev_wdata,
  output logic dev_write, dev_commit,
  input logic extra_present, extra_error,
  input logic [31:0] extra_rdata,
  output logic read_fire, write_fire
);
  logic [31:0] awaddr, wdata, araddr, rdata;
  logic [2:0] awprot, arprot;
  logic [3:0] wstrb;
  logic awvalid, wvalid, arvalid, bready, rready;
  logic awready, wready, arready, bvalid, rvalid;
  logic [1:0] bresp, rresp;
  logic uart_present, uart_error;
  logic [31:0] uart_rdata;
  assign read_fire = arvalid && arready;
  assign write_fire = awvalid && awready;
  rv32_axil_bridge bridge (.*);
  rv32_axil_regs regs (
    .dev_present(uart_present || extra_present),
    .dev_error(uart_present ? uart_error : extra_error),
    .dev_rdata(uart_present ? uart_rdata : extra_rdata), .*
  );
  rv32_s1_uart uart (
    .dev_present(uart_present), .dev_error(uart_error), .dev_rdata(uart_rdata), .*
  );
endmodule
