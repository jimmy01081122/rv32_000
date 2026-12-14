// Blocking 8 KiB, 128 sets x 2 ways x 32 bytes. One instance per CPU port.
// take/done feed the SoC's registered native response. A read hit completes
// locally on the acceptance edge. A miss reserves one complete AXI burst.
module rv32_s2_cache #(parameter bit ENABLE = 1) (
  input logic clk, rst, invalidate, req, write_en, cacheable,
  input logic [31:0] addr, wdata,
  input logic [3:0] mask,
  output logic take, done, fault, hit,
  output logic [31:0] rdata,
  output logic bus_req, bus_line,
  output logic [31:0] bus_addr,
  input logic grant, beat, bus_error,
  input logic [31:0] bus_data
);
  if (!ENABLE) begin : bypass
    assign bus_req = req;
    assign bus_line = 0;
    assign bus_addr = addr;
    assign take = grant;
    assign done = beat;
    assign fault = bus_error;
    assign hit = 0;
    assign rdata = bus_data;
  end else begin : cached
    logic [255:0] valid;
    logic [127:0] victim;
    logic [19:0] tags [0:255];
    logic [31:0] words [0:2047];
    logic pending, filling, failed, killed, update;
    logic [7:0] slot;
    logic [2:0] requested, count;
    logic [31:0] saved, store;
    logic [3:0] lanes;
    wire [6:0] idx = addr[11:5];
    wire [7:0] way0 = {idx,1'b0};
    wire [7:0] way1 = {idx,1'b1};
    wire match0 = valid[way0] && tags[way0] == addr[31:12];
    wire match1 = valid[way1] && tags[way1] == addr[31:12];
    wire [7:0] found = {idx,match1};
    wire [7:0] replace_slot = {idx,valid[way0] && (!valid[way1] || victim[idx])};
    wire want = req && !pending && !rst && !invalidate;
    wire local_hit = want && cacheable && (match0 || match1) && !write_en;
    assign hit = local_hit;
    assign bus_req = want && !local_hit;
    assign bus_line = cacheable && !write_en;
    assign bus_addr = bus_line ? {addr[31:5],5'd0} : addr;
    assign take = local_hit || grant;
    assign done = local_hit || (beat && (!filling || count == 7));
    assign fault = !local_hit && (failed || bus_error);
    assign rdata = local_hit ? words[{found,addr[4:2]}] :
                   fault ? 0 : filling && count != requested ? saved : bus_data;

    always_ff @(posedge clk) begin
      if (rst) begin
        valid <= '0;
        victim <= '0;
        pending <= 0;
        filling <= 0;
        update <= 0;
        failed <= 0;
        killed <= 0;
        count <= 0;
        slot <= 0;
        requested <= 0;
        saved <= 0;
        store <= 0;
        lanes <= 0;
      end else begin
        if (local_hit) victim[idx] <= !match1;
        if (grant) begin
          assert (bus_req);
          pending <= 1;
          filling <= bus_line;
          killed <= 0;
          failed <= 0;
          count <= 0;
          requested <= addr[4:2];
          store <= wdata;
          lanes <= mask;
          update <= write_en && cacheable && (match0 || match1);
          slot <= bus_line ? replace_slot : found;
          if (bus_line) begin
            valid[replace_slot] <= 0;
            tags[replace_slot] <= addr[31:12];
          end
        end
        if (beat) begin
          assert (pending);
          if (done) pending <= 0;
          if (filling) begin
            words[{slot,count}] <= bus_data;
            if (count == requested) saved <= bus_data;
            failed <= failed || bus_error;
            count <= count + 1'b1;
            if (count == 7 && !fault && !killed && !invalidate) begin
              valid[slot] <= 1;
              victim[slot[7:1]] <= !slot[0];
            end
          end else if (update) begin
            // Write through. A failed B must never make a new value visible.
            if (bus_error) valid[slot] <= 0;
            else begin
              for (integer j = 0; j < 4; j++)
                if (lanes[j]) words[{slot,requested}][8*j +: 8] <= store[8*j +: 8];
              victim[slot[7:1]] <= !slot[0];
            end
          end
        end
        if (invalidate) begin
          valid <= '0;
          // Return the ordered response to the redirected frontend but
          // never publish an old-path fill after FENCE.I.
          if (pending) killed <= 1;
        end
      end
    end
  end
endmodule
