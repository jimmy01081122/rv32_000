// Drive real LSU requests and competing completion ports without forcing model state.
module incoming_top
  import rv32_ooo_types::*;
(input logic clk, rst, open_head, request, response, error, flush, fp, no_dst,
 input rob_tag_t head_tag, load_tag, flush_tag,
 input logic [31:0] test_addr, word,
 input logic collision, other_bank, different_phys, misaligned,
 output logic incoming, test_cmp, fault, req_valid, rsp_ready, buffered,
 output logic [31:0] value);
  exec_req_t req;
  completion_t result, writer;
  dmem_pending_t pending;
  always_comb begin
    req = '0;
    req.uop.rob_tag = load_tag;
    req.uop.mem.is_load = 1'b1;
    req.uop.mem.size = MEM_WORD;
    req.uop.dst.valid = !no_dst;
    req.uop.dst.domain = fp ? REG_FP : REG_INT;
    req.uop.dst.new_phys = 6'd33;
    writer = '0;
    writer.valid = collision;
    writer.result_valid = collision;
    writer.result_domain = (fp ^ other_bank) ? REG_FP : REG_INT;
    writer.result_phys = different_phys ? 6'd34 : 6'd33;
  end
  assign value = result.result_data;
  assign test_cmp = result.valid;
  assign fault = result.exception.valid;
  assign buffered = pending.buffered_load_valid;
  rv32_ooo_lsu dut (
    .clk(clk), .rst(rst), .core_state(CORE_RUN), .load_bypass_room(1'b1),
    .head_load_open(open_head), .incoming_head_load(incoming), .dmem_pending(pending),
    .disp_valid(1'b0), .disp_uop('0), .agu_valid(request), .agu_req(req),
    .agu_addr(misaligned ? test_addr+1 : test_addr), .int_cmp(fp ? '0 : writer),
    .fp_cmp(fp ? writer : '0), .ld_cmp(result), .lsu_ready(),
    .sq_retire_valid(1'b0), .sq_retire_rob_tag(head_tag), .sq_retire_ack(),
    .retire_store_addr(), .retire_store_mask(), .retire_store_data(),
    .dmem_req_valid(req_valid), .dmem_req_ready(1'b1), .dmem_req_addr(), .dmem_req_wdata(),
    .dmem_req_byte_en(), .dmem_req_wen(), .dmem_rsp_ready(rsp_ready), .dmem_rsp_valid(response),
    .dmem_rsp_error(error), .dmem_rsp_rdata(word), .flush_valid(flush), .flush_rob_tag(flush_tag));
endmodule
