// Bare-metal integration, cache bypassed. The host preloads the boot ROM
// under reset and releases reset only when the external AXI target is ready.
module rv32_s1_soc #(parameter bit ROM_BOOT = 1) (
  input logic clk, rst,
  input logic rom_load,
  input logic [10:0] rom_index,
  input logic [31:0] rom_word,
  input logic rx_valid, tx_ready,
  input logic [7:0] rx_data,
  output logic tx_valid,
  output logic [7:0] tx_data,
  output logic result_done,
  output logic [31:0] test_result,
  output logic read_fire, write_fire, trap,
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
  logic dev_write, dev_commit;
  rv32_ooo_types::commit_trace_t trace_out;
  assign trap = trace_out.trap_valid;
  assign pc = i_addr;
  rv32_ooo_core #(
    .RESET_VECTOR(ROM_BOOT ? S1_RESET_PC : S1_APP_BASE),
    .TRAP_VECTOR(ROM_BOOT ? S1_MTVEC : S1_APP_BASE)
  ) cpu (
    .clk, .rst,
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
  wire i_open = !rst && !i_busy && !i_resp;
  wire d_open = !rst && !d_busy && !d_resp && !io_resp;
  logic i_take, d_take, i_done, d_done, error;
  logic [31:0] data;
  logic dma_take, dma_valid;
  assign i_ready = i_open && (!i_ext || i_take);
  assign d_ready = d_open && (d_io ? io_ready : !d_ext || d_take);

  rv32_s1_peripherals peripherals (
    .req_valid(d_valid && d_open && d_io), .req_addr(d_addr), .req_wdata(d_data),
    .req_wen(d_write), .req_byte_en(d_mask), .req_ready(io_ready),
    .rsp_valid(io_resp), .rsp_error(io_error), .rsp_rdata(io_value), .rsp_ready(d_accept),
    .result(test_result), .extra_present(1'b0), .extra_error(1'b0), .extra_rdata(32'd0), .*
  );
  rv32_s1_axi memory (
    .i_req(i_open && i_valid && i_ext), .d_req(d_open && d_valid && d_ext),
    .dma_req(1'b0), .dma_addr(32'd0), .*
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
        i_error <= error;
        i_value <= data;
      end else if (i_valid && i_ready && !i_ext) begin
        i_resp <= 1;
        i_error <= !i_ram && i_addr >= S1_ROM_END;
        i_value <= i_ram ? sram[i_addr[16:2]] :
                   i_addr < S1_ROM_END ? rom[i_addr[12:2]] : 0;
      end
      if (d_done) begin
        d_busy <= 0;
        d_resp <= 1;
        d_error <= error;
        d_value <= data;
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
endmodule
