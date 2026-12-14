// Scalar pins for the unmodified frontend. Predictor training is disabled.
module fetch_top
  import rv32_ooo_params::*;
  import rv32_ooo_types::*;
(
  input logic clk, rst, redirect, run, decode_ready,
  input logic [31:0] target,
  input logic req_ready, rsp_valid, rsp_error,
  input logic [31:0] rsp_word,
  output logic req_valid, rsp_ready, decode_valid,
  output logic [31:0] addr, pc, insn, tval,
  output logic fault,
  output logic [4:0] cause,
  output logic [FETCH_EPOCH_W-1:0] epoch, decoded_epoch
);
  decoded_uop_t decoded;
  rv32_ooo_frontend dut (
    .clk(clk), .rst(rst), .fetch_epoch(epoch),
    .core_state(run ? CORE_RUN : BRANCH_ROLLBACK),
    .imem_req_valid(req_valid), .imem_req_addr(addr), .imem_req_ready(req_ready),
    .imem_rsp_valid(rsp_valid), .imem_rsp_rdata(rsp_word),
    .imem_rsp_error(rsp_error), .imem_rsp_ready(rsp_ready),
    .int_cmp('0), .int_cmp_pc('0), .invalidate_btb(1'b0),
    .redirect_valid(redirect), .redirect_pc(target), .redirect_epoch(epoch + 4'd1),
    .uop_valid(decode_valid), .uop_out(decoded), .uop_ready(decode_ready)
  );
  assign pc = decoded.pc;
  assign insn = decoded.insn;
  assign decoded_epoch = decoded.fetch.epoch;
  assign fault = decoded.exception.valid;
  assign tval = decoded.exception.tval;
  assign cause = decoded.exception.cause;
endmodule
