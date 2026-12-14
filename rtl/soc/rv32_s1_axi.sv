// AXI4, single ID, one transaction at a time. CPU bypasses use one beat.
// Cache fills and display requests use eight beats. Rotate after each grant.
module rv32_s1_axi (
  input logic clk, rst,
  input logic i_req, d_req, dma_req, d_write, i_line, d_line,
  input logic [31:0] i_addr, d_addr, dma_addr, d_data,
  input logic [3:0] d_mask,
  output logic i_take, d_take, dma_take,
  output logic i_done, d_done, dma_valid, error,
  output logic [31:0] data,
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
  typedef enum logic [2:0] {IDLE, AR, R, AW_W, B} state_t;
  typedef enum logic [1:0] {FETCH, LSU, DISPLAY} owner_t;
  state_t state;
  owner_t owner, turn, grant;
  logic aw_pending, w_pending, line_q;
  logic [2:0] left;
  always_comb begin
    case (turn)
      FETCH: grant = i_req ? FETCH : d_req ? LSU : DISPLAY;
      LSU: grant = d_req ? LSU : dma_req ? DISPLAY : FETCH;
      default: grant = dma_req ? DISPLAY : i_req ? FETCH : LSU;
    endcase
  end
  wire idle = state == IDLE && !rst;
  assign i_take = idle && grant == FETCH && i_req;
  assign d_take = idle && grant == LSU && d_req;
  assign dma_take = idle && grant == DISPLAY && dma_req;
  assign m_arlen = line_q ? 8'd7 : 0;
  assign m_awlen = 0;
  assign m_arsize = 2;
  assign m_awsize = 2;
  assign m_arburst = 1;
  assign m_awburst = 1;
  assign m_wlast = 1;
  assign m_arvalid = !rst && state == AR;
  assign m_rready = !rst && state == R;
  assign m_awvalid = !rst && state == AW_W && aw_pending;
  assign m_wvalid = !rst && state == AW_W && w_pending;
  assign m_bready = !rst && state == B;
  wire beat = m_rvalid && m_rready;
  assign i_done = beat && owner == FETCH;
  assign d_done = (beat && owner == LSU) || (m_bvalid && m_bready);
  assign dma_valid = beat && owner == DISPLAY;
  assign error = state == B ? m_bresp != 0 : m_rresp != 0;
  assign data = error ? 0 : m_rdata;
  always_ff @(posedge clk) begin
    if (rst) begin
      state <= IDLE;
      turn <= FETCH;
      owner <= FETCH;
      m_araddr <= 0;
      m_awaddr <= 0;
      m_wdata <= 0;
      m_wstrb <= 0;
      aw_pending <= 0;
      w_pending <= 0;
      left <= 0;
      line_q <= 0;
    end else case (state)
      IDLE: if (i_take || d_take || dma_take) begin
        turn <= i_take ? LSU : d_take ? DISPLAY : FETCH;
        owner <= grant;
        if (d_take && d_write) begin
          m_awaddr <= d_addr;
          m_wdata <= d_data;
          m_wstrb <= d_mask;
          aw_pending <= 1;
          w_pending <= 1;
          state <= AW_W;
        end else begin
          m_araddr <= i_take ? i_addr : d_take ? d_addr : dma_addr;
          line_q <= dma_take || (i_take && i_line) || (d_take && d_line);
          left <= (dma_take || (i_take && i_line) || (d_take && d_line)) ? 7 : 0;
          state <= AR;
        end
      end
      AR: if (m_arready) state <= R;
      R: if (m_rvalid) begin
        assert (m_rlast == (left == 0));
        if (m_rlast) state <= IDLE;
        else left <= left - 1'b1;
      end
      AW_W: begin
        if (m_awready) aw_pending <= 0;
        if (m_wready) w_pending <= 0;
        if ((!aw_pending || m_awready) && (!w_pending || m_wready)) state <= B;
      end
      B: if (m_bvalid) state <= IDLE;
      default: state <= IDLE;
    endcase
  end
endmodule
