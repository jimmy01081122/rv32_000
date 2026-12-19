// Simulation-only, passive taps. Cycle 0 is the first edge after ROM preload.
// Values describe transactions sampled on the upcoming rising edge.
logic [31:0] flow_cycle;
logic flow_on;
always_ff @(posedge clk) begin
  if (rst) begin
    flow_cycle <= 0;
    flow_on <= 0;
  end else begin
    flow_cycle <= flow_cycle + 1;
    if (key_valid || link_rx_valid) flow_on <= 1;
    if (flow_on || key_valid || link_rx_valid) begin
      if (key_valid)
        $display("@ %m %0d key %x %x",flow_cycle,key_code,keys.events.count);
      if (cpu.trap_valid)
        $display("@ %m %0d trap %x %x %x",flow_cycle,cpu.trap_cause,cpu.trap_pc,cpu.mtvec_out);
      if (cpu.rob_alloc_valid && !cpu.flush_valid)
        $display("@ %m %0d alloc %x %x %x %x %x %x",flow_cycle,cpu.rob_alloc_tag,
          cpu.ren_uop.pc,cpu.ren_uop.insn,cpu.ren_uop.src0.phys,cpu.ren_uop.src1.phys,cpu.u_rob.rob_count);
      if (cpu.int_issue_valid && cpu.int_issue_ready && !cpu.flush_valid)
        $display("@ %m %0d issue %x %x %x",flow_cycle,cpu.int_issue_uop.rob_tag,
          cpu.int_issue_req.operand0,cpu.int_issue_req.operand1);
      if (cpu.agu_valid && cpu.int_execute_ready && !cpu.flush_valid)
        $display("@ %m %0d agu %x %x",flow_cycle,cpu.agu_req.uop.rob_tag,cpu.agu_addr);
      if (cpu.retire_valid)
        $display("@ %m %0d retire %x %x %x %x",flow_cycle,cpu.retire_entry.tag,
          cpu.retire_entry.pc,cpu.retire_entry.insn,cpu.retire_entry.result_data);
      if (d_valid && d_ready && d_io)
        $display("@ %m %0d mmio %x %x %x %x",flow_cycle,cpu.sq_retire_rob_tag,d_addr,d_write,d_data);
      if (io_resp && d_accept)
        $display("@ %m %0d rsp %x %x",flow_cycle,io_value,io_error);
      if (write_fire)
        $display("@ %m %0d aw %x",flow_cycle,peripherals.awaddr);
      if (peripherals.wvalid && peripherals.wready)
        $display("@ %m %0d w %x %x",flow_cycle,peripherals.wdata,peripherals.wstrb);
      if (peripherals.bvalid && peripherals.bready)
        $display("@ %m %0d b %x",flow_cycle,peripherals.bresp);
      if (read_fire)
        $display("@ %m %0d ar %x",flow_cycle,peripherals.araddr);
      if (peripherals.rvalid && peripherals.rready)
        $display("@ %m %0d r %x %x",flow_cycle,peripherals.rdata,peripherals.rresp);
      if (dev_commit)
        $display("@ %m %0d dev %x %x %x %x %x",flow_cycle,dev_addr,dev_write,
          dev_wdata,comm.tx.count,comm.rx.count);
      if (link_tx_valid && link_tx_ready)
        $display("@ %m %0d tx %x %x",flow_cycle,link_tx_data,comm.tx.count);
      if (link_rx_valid && link_rx_ready)
        $display("@ %m %0d rx %x %x",flow_cycle,link_rx_data,comm.rx.count);
      if (tx_valid && tx_ready)
        $display("@ %m %0d uart %x",flow_cycle,tx_data);
      if (i_access && !i_hit)
        $display("@ %m %0d imiss %x",flow_cycle,i_addr);
      if (m_arvalid && m_arready)
        $display("@ %m %0d burst %x %x",flow_cycle,m_araddr,m_arlen);
    end
  end
end
