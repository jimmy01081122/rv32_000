#include "Vrv32_s4_comm.h"
#include "s1.h"
#include <cassert>
#include <iostream>

double sc_time_stamp() { return 0; }
int main() {
    Vrv32_s4_comm d;
    auto tick = [&] {
        d.eval(); d.clk = 1; d.eval(); d.clk = 0; d.eval();
        d.dev_commit = 0;
    };
    auto read = [&](unsigned addr) {
        d.dev_addr = addr; d.dev_write = 0; d.eval();
        assert(d.present && !d.fault);
        return d.value;
    };
    auto write = [&](unsigned addr, unsigned val, bool reject = false) {
        d.dev_write = 1; d.dev_addr = addr; d.dev_wdata = val; d.eval();
        assert(d.present && d.fault == reject);
        d.dev_commit = !reject;
        tick();
    };
    d.rst = 1; tick(); d.rst = 0;
    assert(read(S1_COMM_STATUS) == 0x12 && !d.comm_pending);
    assert(!read(S1_COMM_SESSION) && !read(S1_COMM_RX_HEAD));
    d.link_up = 1;
    d.link_session = 42;
    write(S1_COMM_CLEAR, 1);
    assert(d.comm_pending && read(S1_COMM_SESSION) == 42 && read(S1_COMM_STATUS) == 0x1e);
    write(S1_COMM_CLEAR, 1);
    assert(!d.comm_pending && d.link_rx_ready);
    write(S1_COMM_RX_ACK, 1, true);
    write(S1_COMM_TX, 256, true);
    write(S1_COMM_STATUS, 1, true);
    write(S1_COMM_RX_HEAD, 1, true);
    write(S1_COMM_SESSION, 1, true);
    write(S1_COMM_CLEAR, 0, true);
    for (unsigned i = 0; i < 16; ++i) {
        d.link_rx_valid = 1; d.link_rx_data = 128+i;
        assert(d.link_rx_ready);
        write(S1_COMM_TX, i);
        assert(d.link_tx_valid && d.link_tx_data == 0);
    }
    assert(read(S1_COMM_STATUS) == 0x25 && !d.link_rx_ready && d.comm_pending);
    write(S1_COMM_TX, 16, true);
    write(S1_COMM_RX_ACK, 2, true);
    d.dev_addr = S1_COMM_RX_ACK; d.dev_wdata = 1;
    tick();  // No commit, no pop.
    d.link_up = 0;
    d.link_tx_ready = 1;
    tick();
    assert(!d.link_rx_ready && !d.link_tx_valid && read(S1_COMM_STATUS) == 0x29);
    d.link_up = 1;
    d.link_rx_valid = 0;
    d.link_tx_ready = 0;
    tick();
    write(S1_COMM_CLEAR, 1);
    assert(d.comm_pending);
    for (unsigned i = 0; i < 16; ++i) {
        for (int stall = 0; stall < 3; ++stall) {
            assert(read(S1_COMM_RX_HEAD) == 0x80000080+i);
            assert(d.link_tx_valid && d.link_tx_data == i);
            tick();
        }
        d.link_tx_ready = 1;
        write(S1_COMM_RX_ACK, 1);
        d.link_tx_ready = 0;
    }
    assert(!d.comm_pending && read(S1_COMM_STATUS) == 0x16);
    d.link_session++;
    tick();
    assert(d.comm_pending);
    d.link_rx_valid = 1;
    write(S1_COMM_TX, 1);
    d.rst = 1; tick();
    assert(!d.comm_pending && !d.link_rx_ready && !d.link_tx_valid);
    assert(!read(S1_COMM_RX_HEAD));
    std::cout << "PASS COMM full, empty, peek, ACK, stalls, disconnect, session, reset\n";
}
