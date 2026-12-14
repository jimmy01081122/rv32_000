// AXI4-Lite endpoint for TEST and single-cycle peripheral registers.
// The CPU bridge issues one transaction at a time. Buffer AW and W separately,
// including when both arrive with AR. A concurrent read observes pre-write data.
module rv32_axil_regs (
  input logic clk, rst,
  input logic [31:0] awaddr, wdata, araddr,
  input logic [3:0] wstrb,
  input logic awvalid, wvalid, arvalid, bready, rready,
  output logic awready, wready, arready, bvalid, rvalid,
  output logic [31:0] rdata,
  output logic [1:0] rresp, bresp,
  output logic [31:0] dev_addr, dev_wdata,
  output logic dev_write, dev_commit,
  input logic dev_present, dev_error,
  input logic [31:0] dev_rdata,
  output logic [31:0] result,
  output logic result_done
);
  `include "s1.svh"
  localparam logic [1:0] OKAY = 0, SLVERR = 2, DECERR = 3;
  logic have_aw, have_w, result_pending;
  logic [31:0] addr_q, scratch, value;
  logic [3:0] mask_q;
  logic [1:0] resp;
  wire idle = !rst && !rvalid && !bvalid;
  assign awready = idle && !have_aw;
  assign wready = idle && !have_w;
  assign arready = idle && !have_aw && !have_w;
  wire reading = arready && arvalid;
  assign dev_write = idle && have_aw && have_w;
  assign dev_addr = dev_write ? addr_q : araddr;
  wire test_sel = dev_addr[31:8] == S1_TEST_BASE[31:8];
  assign dev_commit = !test_sel && (reading || dev_write) && resp == OKAY;
  assign result_done = !rst && bvalid && bready && result_pending && result[31];

  always_comb begin
    resp = OKAY;
    value = 0;
    if (!test_sel && !dev_present)
      resp = DECERR;
    else if (dev_addr[1:0] != 0 || (dev_write && mask_q != 4'hf))
      resp = SLVERR;
    else if (test_sel) begin
      case (dev_addr)
        S1_TEST_ID: begin
          if (dev_write) resp = SLVERR;
          else value = S1_TEST_ID_RESET;
        end
        S1_TEST_SCRATCH: value = scratch;
        S1_TEST_RESULT: value = result;
        default: resp = SLVERR;
      endcase
    end else if (dev_error) resp = SLVERR;
    else value = dev_rdata;
  end

  always_ff @(posedge clk) begin
    if (rst) begin
      have_aw <= 0;
      have_w <= 0;
      addr_q <= 0;
      dev_wdata <= 0;
      mask_q <= 0;
      rvalid <= 0;
      bvalid <= 0;
      rdata <= 0;
      rresp <= OKAY;
      bresp <= OKAY;
      scratch <= S1_TEST_SCRATCH_RESET;
      result <= S1_TEST_RESULT_RESET;
      result_pending <= 0;
    end else begin
      if (awvalid && awready) begin
        addr_q <= awaddr;
        have_aw <= 1;
      end
      if (wvalid && wready) begin
        dev_wdata <= wdata;
        mask_q <= wstrb;
        have_w <= 1;
      end
      if (reading) begin
        rvalid <= 1;
        rresp <= resp;
        rdata <= resp == OKAY ? value : 0;
      end else if (rready) rvalid <= 0;
      if (dev_write) begin
        have_aw <= 0;
        have_w <= 0;
        bvalid <= 1;
        bresp <= resp;
        result_pending <= resp == OKAY && addr_q == S1_TEST_RESULT;
        if (resp == OKAY && addr_q == S1_TEST_RESULT) result <= dev_wdata;
        if (resp == OKAY && addr_q == S1_TEST_SCRATCH) scratch <= dev_wdata;
      end else if (bready) bvalid <= 0;
    end
  end
endmodule
