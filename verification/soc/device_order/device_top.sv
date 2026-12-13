// Direct LSU fixture. Inputs model the AGU, the ROB head, and ordered memory.
module device_top
  import rv32_ooo_types::*;
(
  input logic clk, rst, flush, head_open, present, no_dst, fp, collide,
  input rob_tag_t head_tag, load_tag,
  input logic [31:0] test_addr,
  input logic accept, reply, error,
  input logic [31:0] word,
  output logic consumed, req_valid, rsp_ready, incoming, cmp_valid, written, fault,
  output logic [31:0] bus_addr, cmp_data,
  output logic [3:0] lanes,
  output rob_tag_t cmp_tag,
  output reg_domain_e cmp_domain,
  output phys_reg_t cmp_phys
);
  exec_req_t req;
  completion_t completion, writer;
  logic ready;
  always_comb begin
    req = '0;
    req.uop.rob_tag = load_tag;
    req.uop.mem.is_load = 1'b1;
    req.uop.mem.size = MEM_WORD;
    req.uop.dst.valid = !no_dst;
    req.uop.dst.domain = fp ? REG_FP : REG_INT;
    req.uop.dst.new_phys = {2'b01, load_tag.idx};
    writer = '0;
    writer.valid = collide;
    writer.result_valid = collide;
    writer.result_domain = REG_INT;
    writer.result_phys = {2'b01, head_tag.idx};
  end
  assign consumed = present && ready;
  assign cmp_valid = completion.valid;
  assign written = completion.result_valid;
  assign fault = completion.exception.valid;
  assign cmp_tag = completion.rob_tag;
  assign cmp_phys = completion.result_phys;
  assign cmp_domain = completion.result_domain;
  assign cmp_data = completion.result_data;
  rv32_ooo_lsu dut (
    .clk, .rst, .core_state(CORE_RUN), .load_bypass_room(1'b1),
    .head_load_open(head_open), .incoming_head_load(incoming), .dmem_pending(),
    .disp_valid(1'b0), .disp_uop('0), .agu_valid(present), .agu_req(req), .agu_addr(test_addr),
    .int_cmp(writer), .fp_cmp('0), .ld_cmp(completion), .lsu_ready(ready),
    .sq_retire_valid(1'b0), .sq_retire_rob_tag(head_tag), .sq_retire_ack(),
    .retire_store_addr(), .retire_store_mask(), .retire_store_data(),
    .dmem_req_valid(req_valid), .dmem_req_ready(accept), .dmem_req_addr(bus_addr),
    .dmem_req_wdata(), .dmem_req_byte_en(lanes), .dmem_req_wen(),
    .dmem_rsp_valid(reply), .dmem_rsp_ready(rsp_ready), .dmem_rsp_error(error),
    .dmem_rsp_rdata(word), .flush_valid(flush), .flush_rob_tag(head_tag)
  );
endmodule
