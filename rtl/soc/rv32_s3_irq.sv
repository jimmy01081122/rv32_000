// Single-hart machine timer and level-sensitive external interrupt summary.
// Inputs are synchronous to the SoC clock. The register slave qualifies writes.
module rv32_s3_irq (
  input logic clk, rst, dev_write, dev_commit,
  input logic [31:0] dev_addr, dev_wdata,
  input logic key_pending, frame_done, comm_pending,
  output logic present, fault, timer_irq, external_irq,
  output logic [31:0] value
);
  `include "s1.svh"
  logic [63:0] mtime, mtimecmp;
  logic [2:0] enable;
  logic frame_pending;
  wire [2:0] pending = {comm_pending, frame_pending, key_pending};
  wire update = dev_write && dev_commit;

  assign present = dev_addr[31:8] == S1_TIMER_BASE[31:8] ||
                   dev_addr[31:8] == S1_IRQ_BASE[31:8];
  assign timer_irq = mtime >= mtimecmp;
  assign external_irq = |(enable & pending);

  always_comb begin
    fault = 0;
    value = 0;
    case (dev_addr)
      S1_TIMER_TIME_LO: value = mtime[31:0];
      S1_TIMER_TIME_HI: value = mtime[63:32];
      S1_TIMER_CMP_LO:  value = mtimecmp[31:0];
      S1_TIMER_CMP_HI:  value = mtimecmp[63:32];
      S1_IRQ_PENDING: begin
        value = {29'd0, pending};
        fault = dev_write;
      end
      S1_IRQ_ENABLE: begin
        value = {29'd0, enable};
        fault = dev_write && |dev_wdata[31:3];
      end
      S1_IRQ_CLEAR: fault = !dev_write || dev_wdata != 2;
      default: fault = 1;
    endcase
  end

  always_ff @(posedge clk) begin
    if (rst) begin
      mtime <= 0;
      mtimecmp <= '1;
      enable <= 0;
      frame_pending <= 0;
    end else begin
      if (update && dev_addr == S1_TIMER_TIME_LO)
        mtime <= {mtime[63:32], dev_wdata};
      else if (update && dev_addr == S1_TIMER_TIME_HI)
        mtime <= {dev_wdata, mtime[31:0]};
      else
        mtime <= mtime + 64'd1;
      if (update && dev_addr == S1_TIMER_CMP_LO) mtimecmp[31:0] <= dev_wdata;
      if (update && dev_addr == S1_TIMER_CMP_HI) mtimecmp[63:32] <= dev_wdata;
      if (update && dev_addr == S1_IRQ_ENABLE) enable <= dev_wdata[2:0];
      // New frame wins over acknowledgement. Keys clear only via INPUT.ACK.
      if (frame_done) frame_pending <= 1;
      else if (update && dev_addr == S1_IRQ_CLEAR) frame_pending <= 0;
    end
  end
endmodule
