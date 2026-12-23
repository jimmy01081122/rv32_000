// Bare-metal integration, optional split caches. The host preloads the boot ROM
// under reset and releases reset only when the external AXI target is ready.
module rv32_s1_soc #(parameter bit ROM_BOOT = 1, parameter bit CACHE = 0) (
  input logic clk, rst,
  // Simulation pause: stop new fetches and let accepted work drain.
  input logic pause_fetch,
  input logic rom_load,
  input logic [10:0] rom_index,
  input logic [31:0] rom_word,
  input logic link_up, link_rx_valid, link_tx_ready,
  input logic [31:0] link_session,
  input logic [7:0] link_rx_data,
  output logic link_rx_ready, link_tx_valid,
  output logic [7:0] link_tx_data,
  input logic key_valid, key_down,
  input logic [7:0] key_code,
  output logic pixel_valid, frame_start,
  output logic [15:0] pixel,
  output logic retire, sp_write,
  output logic i_access, d_access, i_hit, d_hit,
  output logic [31:0] retired_pc, sp_data,
  input logic rx_valid, tx_ready,
  input logic [7:0] rx_data,
  output logic tx_valid,
  output logic [7:0] tx_data,
  output logic result_done,
  output logic [31:0] test_result,
  output logic read_fire, write_fire, dev_write, dev_commit, trap,
  output logic [31:0] dev_addr, pc,
  output logic [31:0] m_araddr, m_awaddr, m_wdata,
  output logic [7:0] m_arlen, m_awlen,
  output logic [2:0] m_arsize, m_awsize,
  output logic [1:0] m_arburst, m_awburst,
  output logic [3:0] m_wstrb,
  output logic m_arvalid, m_awvalid, m_wvalid, m_wlast, m_bready, m_rready,
  input logic m_arready, m_awready, m_wready, m_bvalid, m_rvalid, m_rlast,
  input logic [31:0] m_rdata,
  input logic [1:0] m_rresp, m_bresp
);
  `include "s1.svh"
  logic [31:0] rom [0:2047];
  logic [31:0] sram [0:32767];
  logic [31:0] i_addr, d_addr, d_data, i_value, d_value, io_value;
  logic [3:0] d_mask;
  logic i_valid, i_ready, i_resp, i_error, i_accept, i_busy;
  logic d_valid, d_ready, d_resp, d_error, d_accept, d_busy, d_write;
  logic io_ready, io_resp, io_error;
  logic [31:0] dev_wdata;
  rv32_ooo_types::commit_trace_t trace_out;
  assign trap = trace_out.trap_valid;
  assign retire = trace_out.retire_valid;
  assign retired_pc = trace_out.pc;
  assign sp_write = retire && trace_out.int_dst_valid && trace_out.int_dst_arch == 2;
  assign sp_data = trace_out.int_dst_data;
  assign pc = i_addr;
  logic timer_irq, external_irq, key_pending, frame_done;
  rv32_ooo_core #(
    .RESET_VECTOR(ROM_BOOT ? S1_RESET_PC : S1_APP_BASE),
    .TRAP_VECTOR(ROM_BOOT ? S1_MTVEC : S1_APP_BASE)
  ) cpu (
    .clk, .rst, .timer_irq, .external_irq,
    .imem_req_addr(i_addr), .imem_req_valid(i_valid), .imem_req_ready(i_ready),
    .imem_rsp_valid(i_resp), .imem_rsp_rdata(i_value), .imem_rsp_error(i_error),
    .imem_rsp_ready(i_accept),
    .dmem_req_addr(d_addr), .dmem_req_valid(d_valid), .dmem_req_ready(d_ready),
    .dmem_req_wen(d_write), .dmem_req_wdata(d_data), .dmem_req_byte_en(d_mask),
    .dmem_rsp_valid(d_resp || io_resp), .dmem_rsp_rdata(io_resp ? io_value : d_value),
    .dmem_rsp_error(io_resp ? io_error : d_error), .dmem_rsp_ready(d_accept),
    .commit_trace(trace_out)
  );

  wire i_ext = i_addr >= S1_APP_BASE && i_addr < S1_APP_END;
  wire d_ext = d_addr >= S1_APP_BASE && d_addr < S1_DATA_END;
  wire d_io = d_addr >= S1_MMIO_BASE && d_addr < S1_MMIO_END;
  wire i_ram = i_addr >= S1_SRAM_BASE && i_addr < S1_SRAM_END;
  wire d_ram = d_addr >= S1_SRAM_BASE && d_addr < S1_SRAM_END;
  wire i_open = !rst && !pause_fetch && !i_busy && !i_resp;
  wire d_open = !rst && !d_busy && !d_resp && !io_resp;
  logic i_take, d_take, i_done, d_done, error;
  logic [31:0] data;
  logic dma_take, dma_valid, dma_req;
  logic [31:0] dma_addr;
  logic input_sel, input_fault, display_sel, display_fault;
  logic [31:0] input_value, display_value;
  logic comm_sel, comm_fault, comm_pending;
  logic [31:0] comm_value;
  rv32_s4_comm comm (.present(comm_sel), .fault(comm_fault), .value(comm_value), .*);
  logic irq_sel, irq_fault;
  logic [31:0] irq_value;
  rv32_s3_irq irq (.present(irq_sel), .fault(irq_fault), .value(irq_value), .*);
  rv32_s1_input keys (.present(input_sel), .fault(input_fault), .value(input_value), .*);
  rv32_s1_display display (.present(display_sel), .fault(display_fault), .value(display_value), .*);
  assign i_ready = i_open && (!i_ext || i_take);
  assign d_ready = d_open && (d_io ? io_ready : !d_ext || d_take);

  rv32_s1_peripherals peripherals (
    .req_valid(d_valid && d_open && d_io), .req_addr(d_addr), .req_wdata(d_data),
    .req_wen(d_write), .req_byte_en(d_mask), .req_ready(io_ready),
    .rsp_valid(io_resp), .rsp_error(io_error), .rsp_rdata(io_value), .rsp_ready(d_accept),
    .result(test_result), .extra_present(input_sel || display_sel || irq_sel || comm_sel),
    .extra_error(input_sel ? input_fault : display_sel ? display_fault :
                 comm_sel ? comm_fault : irq_fault),
    .extra_rdata(input_sel ? input_value : display_sel ? display_value :
                 comm_sel ? comm_value : irq_value), .*
  );
  logic i_req, d_req, i_line, d_line, i_grant, d_grant, i_beat, d_beat, i_fault, d_fault;
  logic [31:0] i_bus_addr, d_bus_addr, i_data_out, d_data_out;
  wire fence_i = retire && trace_out.insn[6:0] == 7'b0001111 && trace_out.insn[14:12] == 3'b001;
  wire d_cacheable = d_addr < S1_FRAME_BASE || d_addr >= S1_FRAME_END;
  assign i_access = i_take;
  assign d_access = d_take && !d_write && d_cacheable;
  rv32_s2_cache #(.ENABLE(CACHE)) icache (
    .clk, .rst, .invalidate(fence_i), .req(i_open && i_valid && i_ext),
    .write_en(1'b0), .addr(i_addr), .wdata(32'd0), .mask(4'd0), .cacheable(1'b1),
    .take(i_take), .done(i_done), .fault(i_fault), .hit(i_hit), .rdata(i_data_out),
    .bus_req(i_req), .bus_line(i_line), .bus_addr(i_bus_addr),
    .grant(i_grant), .beat(i_beat), .bus_error(error), .bus_data(data)
  );
  rv32_s2_cache #(.ENABLE(CACHE)) dcache (
    .clk, .rst, .invalidate(1'b0), .req(d_open && d_valid && d_ext),
    .write_en(d_write), .addr(d_addr), .wdata(d_data), .mask(d_mask), .cacheable(d_cacheable),
    .take(d_take), .done(d_done), .fault(d_fault), .hit(d_hit), .rdata(d_data_out),
    .bus_req(d_req), .bus_line(d_line), .bus_addr(d_bus_addr),
    .grant(d_grant), .beat(d_beat), .bus_error(error), .bus_data(data)
  );
  rv32_s1_axi memory (
    .i_addr(i_bus_addr), .d_addr(d_bus_addr), .i_take(i_grant), .d_take(d_grant),
    .i_done(i_beat), .d_done(d_beat), .*
  );

  always_ff @(posedge clk) begin
    if (rst) begin
      if (rom_load) rom[rom_index] <= rom_word;
      i_busy <= 0;
      d_busy <= 0;
      i_resp <= 0;
      d_resp <= 0;
      i_value <= 0;
      d_value <= 0;
      i_error <= 0;
      d_error <= 0;
    end else begin
      if (i_take) i_busy <= 1;
      if (d_take) d_busy <= 1;
      if (i_resp && i_accept) i_resp <= 0;
      if (d_resp && d_accept) d_resp <= 0;
      if (i_done) begin
        i_busy <= 0;
        i_resp <= 1;
        i_error <= i_fault;
        i_value <= i_data_out;
      end else if (i_valid && i_ready && !i_ext) begin
        i_resp <= 1;
        i_error <= !i_ram && i_addr >= S1_ROM_END;
        i_value <= i_ram ? sram[i_addr[16:2]] :
                   i_addr < S1_ROM_END ? rom[i_addr[12:2]] : 0;
      end
      if (d_done) begin
        d_busy <= 0;
        d_resp <= 1;
        d_error <= d_fault;
        d_value <= d_data_out;
      end else if (d_valid && d_ready && !d_ext && !d_io) begin
        d_resp <= 1;
        d_error <= !d_ram && (d_write || d_addr >= S1_ROM_END);
        d_value <= d_ram ? sram[d_addr[16:2]] :
                   d_addr < S1_ROM_END ? rom[d_addr[12:2]] : 0;
        if (d_write && d_ram)
          for (integer k = 0; k < 4; k++)
            if (d_mask[k]) sram[d_addr[16:2]][8*k +: 8] <= d_data[8*k +: 8];
      end
      assert (!(d_resp && io_resp));
    end
  end
`ifdef RV32_PIXEL_TRACE
  `include "pixel_trace.svh"
`endif
`ifdef RV32_FLOW_TRACE
  `include "observe.svh"
`endif
endmodule
