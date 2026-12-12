#include "Vrv32_axil_bridge.h"
#include <iostream>
#include <stdexcept>

static unsigned cycle;
double sc_time_stamp() { return cycle; }
using Bridge = Vrv32_axil_bridge;

static void check(bool ok, const char *why) {
    if (!ok) throw std::runtime_error(why);
}

static void step(Bridge &b) {
    b.clk = 1; b.eval();
    ++cycle;
    b.clk = 0; b.eval();
}

static void reset(Bridge &b) {
    b.clk = 0;
    b.rst = 1;
    b.req_valid = b.req_wen = b.rsp_ready = 0;
    b.req_addr = b.req_wdata = b.req_byte_en = 0;
    b.arready = b.awready = b.wready = b.bvalid = b.rvalid = 0;
    b.bresp = b.rresp = b.rdata = 0;
    b.eval();
    check(!(b.awvalid || b.wvalid || b.arvalid || b.rsp_valid || b.req_ready), "reset");
    step(b);
    b.rst = 0; b.eval();
    check(b.req_ready && !b.rsp_valid && !b.bready && !b.rready, "not idle");
}

static void accept(Bridge &b, bool write, unsigned mask) {
    b.req_valid = 1; b.req_wen = write;
    b.req_addr = 0x40000020; b.req_wdata = 0x13579bdf; b.req_byte_en = mask;
    b.eval();
    check(b.req_ready, "request rejected");
    step(b);
    // A different request must not overwrite the one being serviced.
    b.req_addr = b.req_wdata = b.req_byte_en = 0;
    b.req_wen = !write;
    step(b);
    check(!b.req_ready && !b.rsp_valid, "early completion");
}

static void respond(Bridge &b, bool write, unsigned response) {
    for (int i = 0; i < 3; ++i) {
        check(!b.req_ready && !b.rsp_valid && !b.awvalid && !b.wvalid && !b.arvalid,
              "duplicate or premature transaction");
        check(b.bready == write && b.rready != write, "wrong response channel");
        step(b);
    }
    b.rvalid = !write; b.bvalid = write;
    b.rdata = 0xdeadbeef;
    b.rresp = b.bresp = response;
    step(b);
    b.rvalid = b.bvalid = b.rdata = b.rresp = b.bresp = 0;
    for (int i = 0; i < 3; ++i) {
        check(!b.req_ready && b.rsp_valid && b.rsp_error == (response != 0)
              && b.rsp_rdata == (write ? 0u : 0xdeadbeefu), "response not held");
        step(b);
    }
    b.rsp_ready = 1; b.req_valid = 0;
    step(b);
    check(b.req_ready && !b.rsp_valid, "response not consumed");
    b.rsp_ready = 0;
}

int main() {
    Bridge b;
    reset(b);
    unsigned cases = 0;
    for (unsigned resp : {0u, 2u, 3u}) {
        accept(b, false, 15);
        check(b.arvalid && b.araddr == 0x40000020 && !b.awvalid && !b.wvalid, "AR");
        b.arready = 1; step(b); b.arready = 0;
        respond(b, false, resp);
        ++cases;
        for (unsigned mask = 0; mask <= 15; ++mask) {
            for (int order : {0, 1, 2}) {
                accept(b, true, mask);
                check(b.awvalid && b.wvalid && !b.arvalid, "AW/W");
                check(b.awaddr == 0x40000020 && b.wdata == 0x13579bdf && b.wstrb == mask,
                      "write payload");
                b.awready = order != 2; b.wready = order != 1;
                step(b);
                if (order) {
                    for (int i = 0; i < 3; ++i) {
                        check(b.awvalid == (order == 2) && b.wvalid == (order == 1)
                              && !b.bready && b.awaddr == 0x40000020
                              && b.wdata == 0x13579bdf && b.wstrb == mask, "split write");
                        step(b);
                    }
                    b.awready = b.wready = 1;
                    step(b);
                }
                b.awready = b.wready = 0;
                respond(b, true, resp);
                ++cases;
            }
        }
    }
    // Reset both ends while only AW or only W has been accepted, or R is pending.
    for (int stage : {0, 1, 2}) {
        accept(b, stage != 2, 15);
        b.awready = stage == 0; b.wready = stage == 1; b.arready = stage == 2;
        step(b);
        reset(b);
    }
    std::cout << "PASS bridge transactions=" << cases << " midflight_resets=3\n";
    b.final();
}
