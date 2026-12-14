#include "Vrv32_s1_input.h"
#include "s1.h"
#include <cassert>
#include <iostream>

double sc_time_stamp() { return 0; }
int main() {
    Vrv32_s1_input d;
    auto tick = [&]() {
        d.eval(); d.clk = 1; d.eval(); d.clk = 0; d.eval();
        d.key_valid = 0; d.dev_commit = 0;
    };
    auto read_reg = [&](unsigned addr, unsigned v) {
        d.dev_addr = addr; d.dev_write = 0; d.eval();
        assert(d.present && !d.fault && d.value == v);
        tick();
    };
    auto write_reg = [&](unsigned addr, bool fault) {
        d.dev_addr = addr; d.dev_write = 1; d.dev_wdata = 1; d.eval();
        assert(d.present && d.fault == fault);
        d.dev_commit = !fault; tick();
    };
    auto key = [&](unsigned code) {
        d.key_valid = 1; d.key_down = code & 1; d.key_code = code;
    };
    d.rst = 1; tick(); d.rst = 0;
    key(0); write_reg(S1_INPUT_ACK, true);
    for (unsigned i = 1; i < 16; i++) { key(i); tick(); }
    key(90); write_reg(S1_INPUT_CLEAR, false);
    read_reg(S1_INPUT_STATUS, 7);
    write_reg(S1_INPUT_CLEAR, false);
    read_reg(S1_INPUT_STATUS, 3);
    for (unsigned i = 0; i <= 16; i++) {
        unsigned expected = (i & 1 ? 0x90000000 : 0xa0000000) | i;
        read_reg(S1_INPUT_HEAD, expected);
        read_reg(S1_INPUT_HEAD, expected);
        if (!i) key(16);
        write_reg(S1_INPUT_ACK, false);
    }
    read_reg(S1_INPUT_STATUS, 0);
    read_reg(S1_INPUT_HEAD, 0);
    std::cout << "PASS input ordering, press/release, full, ack and overflow races\n";
}
