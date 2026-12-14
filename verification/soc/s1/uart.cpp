#include "Vrv32_s1_uart.h"
#include "s1.h"
#include <cassert>
#include <iostream>

static Vrv32_s1_uart &device() { static Vrv32_s1_uart dut; return dut; }
double sc_time_stamp() { return 0; }
static void tick() {
    auto &d = device();
    d.eval(); d.clk = 1; d.eval(); d.clk = 0; d.eval();
    d.rx_valid = 0; d.dev_commit = 0;
}
static void command(unsigned a, unsigned v, bool fail = false) {
    auto &d = device();
    d.dev_write = 1; d.dev_addr = a; d.dev_wdata = v; d.eval();
    assert(d.dev_present && d.dev_error == fail);
    d.dev_commit = !d.dev_error;
    tick();
}
static void check(unsigned a, unsigned v) {
    auto &d = device();
    d.dev_addr = a; d.dev_write = 0; d.eval();
    assert(d.dev_present && !d.dev_error && d.dev_rdata == v);
    tick();
}
static void inject(unsigned b) { device().rx_valid = 1; device().rx_data = b; }
int main() {
    auto &d = device();
    d.rst = 1; tick(); d.rst = 0;
    check(S1_UART_STATUS, 10);
    check(S1_UART_RX_HEAD, 0);
    inject(0); command(S1_UART_RX_ACK, 1, true);
    for (int i = 1; i < 16; ++i) { inject(i); tick(); }
    inject(16); command(S1_UART_CLEAR, 1);
    check(S1_UART_STATUS, 15);
    command(S1_UART_CLEAR, 1);
    command(S1_UART_RX_ACK, 0, true);
    for (unsigned i = 0; i < 17; ++i) {
        check(S1_UART_RX_HEAD, 0x80000000 | i);
        check(S1_UART_RX_HEAD, 0x80000000 | i);
        if (!i) inject(16);
        command(S1_UART_RX_ACK, 1);
    }
    check(S1_UART_STATUS, 10);
    command(S1_UART_TX, 256, true);
    for (unsigned i = 0; i < 16; ++i) command(S1_UART_TX, i);
    check(S1_UART_STATUS, 0);
    command(S1_UART_TX, 17, true);
    for (unsigned i = 0; i < 16; ++i) {
        assert(d.tx_valid && d.tx_data == i);
        d.tx_ready = 1;
        if (!i) command(S1_UART_TX, 99, true);
        else tick();
    }
    check(S1_UART_STATUS, 10);
    std::cout << "PASS UART peek/ack, wrap, full, overflow, races and TX backpressure\n";
}
