// One accepted native data request at a time. The caller owns address attributes
// and speculation policy. The master and slave must share a reset boundary.
module rv32_axil_bridge (
  input logic clk, rst,
  input logic req_valid, req_wen,
  input logic [31:0] req_addr, req_wdata,
  input logic [3:0] req_byte_en,
  output logic req_ready,
  output logic rsp_valid, rsp_error,
  output logic [31:0] rsp_rdata,
  input logic rsp_ready,

  output logic [31:0] awaddr, wdata, araddr,
  output logic [2:0] awprot, arprot,
  output logic [3:0] wstrb,
  output logic awvalid, wvalid, arvalid, bready, rready,
  input logic awready, wready, arready, bvalid, rvalid,
  input logic [31:0] rdata,
  input logic [1:0] rresp, bresp
);
  typedef enum logic [2:0] {IDLE, WRITE, WAIT_B, READ, WAIT_R, RESPONSE} state_t;
  state_t state;
  logic [31:0] addr_q;
  logic aw_pending, w_pending;

  assign req_ready = !rst && state == IDLE;
  assign rsp_valid = !rst && state == RESPONSE;
  assign awaddr = addr_q;
  assign araddr = addr_q;
  // Privileged data accesses, single security domain in this prototype.
  assign awprot = 3'b001;
  assign arprot = 3'b001;
  assign awvalid = !rst && state == WRITE && aw_pending;
  assign wvalid  = !rst && state == WRITE && w_pending;
  assign arvalid = !rst && state == READ;
  assign bready  = !rst && state == WAIT_B;
  assign rready  = !rst && state == WAIT_R;

  always_ff @(posedge clk) begin
    if (rst) begin
      state <= IDLE;
      addr_q <= '0;
      wdata <= '0;
      wstrb <= '0;
      aw_pending <= 1'b0;
      w_pending <= 1'b0;
      rsp_rdata <= '0;
      rsp_error <= 1'b0;
    end else begin
      case (state)
        IDLE: if (req_valid) begin
          addr_q <= req_addr;
          wdata <= req_wdata;
          wstrb <= req_byte_en;
          aw_pending <= req_wen;
          w_pending <= req_wen;
          state <= req_wen ? WRITE : READ;
        end
        WRITE: begin
          if (awready) aw_pending <= 1'b0;
          if (wready)  w_pending <= 1'b0;
          if ((!aw_pending || awready) && (!w_pending || wready))
            state <= WAIT_B;
        end
        WAIT_B: if (bvalid) begin
          rsp_error <= bresp != 2'b00;
          rsp_rdata <= '0;
          state <= RESPONSE;
        end
        READ: if (arready) state <= WAIT_R;
        WAIT_R: if (rvalid) begin
          rsp_error <= rresp != 2'b00;
          rsp_rdata <= rdata;
          state <= RESPONSE;
        end
        RESPONSE: if (rsp_ready) state <= IDLE;
        default: state <= IDLE;
      endcase
    end
  end
endmodule
