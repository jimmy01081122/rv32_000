// All three clients request continuously. The return path must use the
// captured grant even after request inputs change.
#include "Vrv32_s1_axi.h"
#include <cassert>
#include <iostream>

double sc_time_stamp() { return 0; }
int main() {
    Vrv32_s1_axi d;
    auto tick = [&]() { d.eval(); d.clk = 1; d.eval(); d.clk = 0; d.eval(); };
    d.i_line = d.d_line = 0;
    d.rst = 1; tick(); d.rst = 0;
    d.i_req = d.d_req = d.dma_req = 1;
    d.i_addr = 0x80000004;
    d.d_addr = 0x80150000;
    d.dma_addr = 0x80100000;
    d.d_data = 0x11223344;
    d.d_mask = 12;
    for (unsigned round = 0; round < 24; round++) {
        d.d_write = round % 2;
        for (int client = 0; client < 3; client++) {
            d.eval();
            assert(d.i_take == (client == 0) && d.d_take == (client == 1)
                   && d.dma_take == (client == 2));
            tick();
            assert(!d.i_take && !d.d_take && !d.dma_take);
            unsigned resp = (round / 2) % 3;
            if (resp) resp++;
            if (client == 1 && d.d_write) {
                d.d_data = ~d.d_data;
                bool aw = false, w = false;
                for (int i = 0; i < 5; ++i) {
                    d.m_awready = i == 1 + (round % 3);
                    d.m_wready = i == 3 - (round % 3);
                    if (aw && w) break;
                    assert(d.m_awvalid == !aw && d.m_wvalid == !w);
                    assert(d.m_awaddr == d.d_addr && d.m_wdata == 0x11223344);
                    assert(d.m_wstrb == 12 && d.m_wlast && !d.d_done);
                    aw |= d.m_awready; w |= d.m_wready;
                    tick();
                }
                d.d_data = 0x11223344;
                d.m_awready = d.m_wready = 0;
                assert(aw && w && d.m_bready);
                tick();
                d.m_bresp = resp; d.m_bvalid = 1; d.eval();
                assert(d.d_done && d.error == (resp != 0) && !d.i_done && !d.dma_valid);
                tick(); d.m_bvalid = 0;
            } else {
                unsigned len = client == 2 ? 7 : 0;
                unsigned addr = client == 0 ? d.i_addr : client == 1 ? d.d_addr : d.dma_addr;
                for (int i = 0; i < 3; i++) {
                    assert(d.m_arvalid && d.m_arlen == len && d.m_araddr == addr);
                    tick();
                }
                d.m_arready = 1; tick(); d.m_arready = 0;
                for (unsigned i = 0; i <= len; ++i) {
                    assert(d.m_rready);
                    tick();
                    d.m_rvalid = 1; d.m_rlast = i == len;
                    d.m_rresp = i == len ? resp : 0;
                    d.m_rdata = i + 1; d.eval();
                    assert(d.i_done == (client == 0) && d.d_done == (client == 1)
                           && d.dma_valid == (client == 2));
                    assert(d.error == (d.m_rresp != 0));
                    assert(d.data == (d.error ? 0 : i + 1));
                    tick(); d.m_rvalid = 0;
                }
            }
        }
    }
    std::cout << "PASS AXI4 72 grants, AW/W ordering, stalled reads and per-owner errors\n";
}
