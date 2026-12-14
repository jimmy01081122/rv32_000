// Fixed 100 MHz input. 72/3125 cycles of pixel credit per clock yields
// exactly 240*320*30 pixels/s. No backpressure on the pixel output.
// AXI arbitration accepts one complete 8-beat burst at a time.
module rv32_s1_display (
  input logic clk, rst, dev_write, dev_commit,
  input logic [31:0] dev_addr, dev_wdata,
  output logic present, fault,
  output logic [31:0] value,
  output logic dma_req,
  output logic [31:0] dma_addr,
  input logic dma_take, dma_valid, error,
  input logic [31:0] data,
  output logic pixel_valid, frame_start, frame_done,
  output logic [15:0] pixel
);
  `include "s1.svh"
  localparam logic [31:0] PAGE_BYTES = 153600;
  logic active, front, pending, next_page, underrun, bus_error, discard;
  logic [31:0] frames;
  logic [11:0] phase;
  logic [16:0] index;
  logic [12:0] bursts;
  logic [3:0] owed;
  logic [31:0] fifo [0:119];
  logic [6:0] rd, wr, count;

  assign present = dev_addr[31:8] == S1_DISPLAY_BASE[31:8];
  wire submit = dev_write && dev_commit && dev_addr == S1_DISPLAY_SUBMIT;
  wire clear = dev_write && dev_commit && dev_addr == S1_DISPLAY_CLEAR;
  always_comb begin
    value = 0;
    case (dev_addr)
      S1_DISPLAY_STATUS: begin
        fault = dev_write;
        value = {27'd0, bus_error, underrun, pending, front, active};
      end
      S1_DISPLAY_FRAMES: begin
        fault = dev_write;
        value = frames;
      end
      S1_DISPLAY_SUBMIT: fault = !dev_write || dev_wdata > 1 || pending ||
                                 (active && dev_wdata[0] == front);
      S1_DISPLAY_CLEAR: fault = !dev_write || dev_wdata != 1;
      default: fault = 1;
    endcase
  end

  assign dma_addr = S1_FRAME_BASE + (front ? PAGE_BYTES : 0) + {14'd0, bursts, 5'b0};
  assign dma_req = !rst && active && !discard && owed == 0 && count <= 112 && bursts < 4800;
  assign pixel_valid = !rst && active && phase >= 12'd3053;
  assign frame_start = pixel_valid && index == 0;
  assign pixel = (discard || count == 0) ? 0 :
                 index[0] ? fifo[rd][31:16] : fifo[rd][15:0];
  wire boundary = pixel_valid && index == 76799;
  assign frame_done = boundary;
  wire pop = pixel_valid && index[0] && !discard && count != 0;
  wire push = dma_valid && !discard && !error;
  wire empty_pixel = pixel_valid && !discard && count == 0;

  always_ff @(posedge clk) begin
    if (rst) begin
      active <= 0;
      front <= 0;
      pending <= 0;
      next_page <= 0;
      frames <= 0;
      phase <= 0;
      index <= 0;
      bursts <= 0;
      owed <= 0;
      rd <= 0;
      wr <= 0;
      count <= 0;
      discard <= 0;
      underrun <= 0;
      bus_error <= 0;
    end else begin
      if (submit) begin
        if (!active) begin
          active <= 1;
          front <= dev_wdata[0];
        end else begin
          pending <= 1;
          next_page <= dev_wdata[0];
        end
      end
      if (clear) begin
        underrun <= 0;
        bus_error <= 0;
      end
      if (empty_pixel) underrun <= 1;
      if (dma_valid && error) bus_error <= 1;
      if (empty_pixel || (dma_valid && error)) discard <= 1;
      if (active) phase <= pixel_valid ? phase - 12'd3053 : phase + 12'd72;
      if (pixel_valid) index <= boundary ? 0 : index + 1'b1;

      if (dma_take) begin
        owed <= 8;
        bursts <= bursts + 1'b1;
      end else if (dma_valid) owed <= owed - 1'b1;
      if (push) begin
        fifo[wr] <= data;
        wr <= wr == 119 ? 0 : wr + 1'b1;
      end
      if (pop) rd <= rd == 119 ? 0 : rd + 1'b1;
      if (push != pop) count <= push ? count + 1'b1 : count - 1'b1;
      if (boundary) begin
        frames <= frames + 1'b1;
        rd <= 0;
        wr <= 0;
        count <= 0;
        bursts <= 0;
        // Do not release an old page until its last read has drained.
        discard <= owed != 0 || dma_take;
        if (pending && owed == 0 && !dma_take) begin
          front <= next_page;
          pending <= 0;
        end
      end
      assert (count <= 120);
      if (dma_valid) assert (owed != 0);
      if (dma_take) assert (dma_req && dma_addr >= S1_FRAME_BASE &&
                             dma_addr <= S1_FRAME_END - 32 && dma_addr[4:0] == 0);
    end
  end
endmodule
