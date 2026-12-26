// Passive taps for the first S2 frame. Count from the first edge after reset.
logic [31:0] px_cycle, px_fetch, px_pc;
logic px_hit;
always_ff @(posedge clk) begin
  if (rst) px_cycle <= 0;
  else begin
    px_cycle <= px_cycle + 1;
    // One outstanding I-port request in this SoC. Follow only live responses
    // into the actual instruction FIFO, whose slots are cleared on redirect.
    if (i_valid && i_ready) begin
      px_fetch <= px_cycle;
      px_pc <= i_addr;
      px_hit <= i_hit;
    end
    if (cpu.redirect_valid) $display("%x redirect 0",px_cycle);
    if (cpu.u_frontend.iq_push && i_value[6:0] == 7'h23)
      $display("%x fill %x %x %x %x %x %x",px_cycle,cpu.u_frontend.iq_tail_ptr,
        px_fetch,px_pc,px_hit,i_value,i_error);
    if (cpu.dec_valid && cpu.dec_ready && !cpu.flush_valid && cpu.dec_uop.mem.is_store)
      $display("%x decode %x %x %x %x %x %x %x %x %x %x %x",px_cycle,
        cpu.u_frontend.iq_head_ptr,cpu.dec_uop.pc,cpu.dec_uop.insn,cpu.dec_uop.src0.arch,
        cpu.dec_uop.src1.arch,cpu.dec_uop.imm,cpu.ren_uop.src0.phys,cpu.ren_uop.src1.phys,
        cpu.u_frontend.iq_count,cpu.u_rob.rob_count,cpu.dec_uop.alloc_sq);
    if (cpu.int_issue_valid && cpu.int_issue_ready && !cpu.flush_valid && cpu.int_issue_uop.insn[6:0] == 7'h23)
      $display("%x operands %x %x %x",px_cycle,cpu.int_issue_uop.rob_tag,
        cpu.int_issue_uop.src0.phys,cpu.int_issue_uop.src1.phys);
    if (!display.active && cpu.u_rob.rob_head_valid && cpu.u_rob.head_entry.pc[31])
      $display("%x head %x %x %x %x",px_cycle,cpu.sq_retire_rob_tag,
        cpu.u_rob.head_entry.pc,cpu.u_rob.head_entry.is_store,cpu.retire_valid);
    if (cpu.u_lsu.first_head_store)
      $display("%x authorize %x %x %x",px_cycle,cpu.sq_retire_rob_tag,
        cpu.u_lsu.retire_sq_idx,cpu.retire_store_addr);
    if (cpu.sq_retire_ack)
      $display("%x ack %x",px_cycle,cpu.sq_retire_rob_tag);
    if (cpu.rob_alloc_valid && !cpu.flush_valid && cpu.ren_uop.insn[6:0] == 7'h23)
      $display("%x alloc %x %x %x",px_cycle,cpu.rob_alloc_tag,cpu.ren_uop.pc,cpu.ren_uop.insn);
    if (cpu.int_issue_valid && cpu.int_issue_ready && !cpu.flush_valid && cpu.int_issue_uop.insn[6:0] == 7'h23)
      $display("%x issue %x %x %x",px_cycle,cpu.int_issue_uop.rob_tag,
        cpu.int_issue_req.operand0,cpu.int_issue_req.operand1);
    if (cpu.agu_valid && cpu.int_execute_ready && !cpu.flush_valid && cpu.agu_req.uop.insn[6:0] == 7'h23)
      $display("%x agu %x %x",px_cycle,cpu.agu_req.uop.rob_tag,cpu.agu_addr);
    if (d_valid && d_ready && d_write && (d_ext || d_io))
      $display("%x req %x %x %x %x",px_cycle,cpu.sq_retire_rob_tag,d_addr,d_data,d_mask);
    if (m_awvalid && m_awready) $display("%x aw %x",px_cycle,m_awaddr);
    if (m_wvalid && m_wready) $display("%x w %x %x",px_cycle,m_wdata,m_wstrb);
    if (m_bvalid && m_bready) $display("%x b %x",px_cycle,m_bresp);
    if (write_fire) $display("%x io_aw %x",px_cycle,peripherals.awaddr);
    if (peripherals.wvalid && peripherals.wready)
      $display("%x io_w %x %x",px_cycle,peripherals.wdata,peripherals.wstrb);
    if (dev_commit && dev_write) $display("%x dev %x %x",px_cycle,dev_addr,dev_wdata);
    if (peripherals.bvalid && peripherals.bready) $display("%x io_b %x",px_cycle,peripherals.bresp);
    if (cpu.retire_valid && cpu.retire_entry.insn[6:0] == 7'h23)
      $display("%x retire %x %x %x",px_cycle,cpu.retire_entry.tag,cpu.retire_entry.pc,cpu.retire_entry.insn);
    if (dma_take) $display("%x grant %x",px_cycle,dma_addr);
    if (m_arvalid && m_arready && m_araddr >= S1_FRAME_BASE && m_araddr < S1_FRAME_END)
      $display("%x ar %x %x",px_cycle,m_araddr,m_arlen);
    if (dma_valid) $display("%x beat %x %x %x %x",px_cycle,data,display.wr,m_rlast,error);
    if (pixel_valid) $display("%x lcd %x %x %x %x",px_cycle,display.index,display.rd,display.count,pixel);
  end
end
