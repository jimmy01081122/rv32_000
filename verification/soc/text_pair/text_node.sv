// Simulation fixture. Instruction memory stays native. All data requests use
// the experimental bridge, so only idempotent reads are safe in this fixture.
module text_node (
  input logic clk, rst,
  output logic imem_req_valid, imem_rsp_ready,
  output logic [31:0] imem_req_addr,
  input logic imem_req_ready, imem_rsp_valid,
  input logic [31:0] imem_rsp_rdata,
  output logic trap,
  output logic [31:0] awaddr, wdata, araddr,
  output logic [2:0] awprot, arprot,
  output logic [3:0] wstrb,
  output logic awvalid, wvalid, arvalid, bready, rready,
  input logic awready, wready, arready, bvalid, rvalid,
  input logic [31:0] rdata,
  input logic [1:0] rresp, bresp
);
  rv32_ooo_types::commit_trace_t trace_out;
  logic req_valid, req_wen, req_ready, rsp_valid, rsp_error, rsp_ready;
  logic [31:0] req_addr, req_wdata, rsp_rdata;
  logic [3:0] req_byte_en;
  assign trap = trace_out.trap_valid;

  rv32_ooo_core cpu (
    .timer_irq(1'b0), .external_irq(1'b0),
    .clk, .rst, .imem_req_valid, .imem_req_addr, .imem_req_ready,
    .imem_rsp_valid, .imem_rsp_rdata, .imem_rsp_ready, .imem_rsp_error(1'b0),
    .dmem_req_valid(req_valid), .dmem_req_wen(req_wen), .dmem_req_ready(req_ready),
    .dmem_req_addr(req_addr), .dmem_req_wdata(req_wdata), .dmem_req_byte_en(req_byte_en),
    .dmem_rsp_valid(rsp_valid), .dmem_rsp_ready(rsp_ready), .dmem_rsp_error(rsp_error),
    .dmem_rsp_rdata(rsp_rdata), .commit_trace(trace_out)
  );
  rv32_axil_bridge bridge (.*);
endmodule
