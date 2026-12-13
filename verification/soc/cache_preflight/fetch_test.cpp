// Ordered pin-level scoreboard. Compare PC, instruction, fault and fetch epoch.
#include "Vfetch_top.h"
#include <cstdint>
#include <deque>
#include <iostream>
#include <random>
#include <stdexcept>

struct Entry {
    uint32_t addr, word, generation;
    bool error;
};

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vfetch_top dut;
    std::mt19937 random(0x52463332);
    std::deque<Entry> pending, expected;
    uint32_t pc = 0x80000000, generation = 0;
    unsigned accepted = 0, dropped = 0, redirects = 0, decoded = 0, faults = 0;
    unsigned concurrent = 0, stalled = 0, old_faults = 0, full = 0, wrapped = 0;
    bool held = false, recovering = false;
    Entry offer{};
    dut.clk = 0;
    dut.rst = 1;
    dut.eval();
    dut.clk = 1;
    dut.eval();
    dut.rst = 0;
    for (int cycle = 0; cycle < 100000; ++cycle) {
        auto require = [cycle](bool ok, const char *message) {
            if (!ok) throw std::runtime_error(std::to_string(cycle) + ": " + message);
        };
        // Hold responses across an entire 4-bit epoch wrap. The first four
        // requests occupy every slot and must never reach decode.
        bool burst = (cycle >= 4 && cycle < 20);
        dut.clk = 0;
        dut.run = !recovering;
        dut.redirect = burst || (cycle >= 30 && random() % 11 == 0);
        dut.target = 0x80000000 + (random() % 65536) * 4;
        dut.req_ready = cycle < 20 || random() % 3 != 0;
        dut.rsp_valid = cycle >= 20 && !pending.empty() && random() % 4 != 0;
        dut.rsp_error = dut.rsp_valid && pending.front().error;
        dut.rsp_word = dut.rsp_valid ? pending.front().word : 0;
        dut.decode_ready = random() % 3 != 0;
        dut.eval();

        require(dut.epoch == (generation & 15), "wrong fetch epoch");
        require(dut.rsp_ready, "unexpected response stall");
        require(bool(dut.decode_valid) == (dut.run && !expected.empty()), "decode occupancy");
        if (dut.decode_valid) {
            const Entry &e = expected.front();
            require(dut.pc == e.addr && dut.insn == e.word, "PC or instruction mismatch");
            require(dut.decoded_epoch == (e.generation & 15), "decoded epoch mismatch");
            require(dut.fault == e.error, "fault mismatch");
            if (e.error) require(dut.tval == e.addr && dut.cause == 1, "fault metadata");
            if (dut.decode_ready && !dut.redirect) {
                ++decoded;
                faults += e.error;
                expected.pop_front();
            }
        }
        if (held) require(dut.req_valid && dut.addr == offer.addr, "stalled offer changed");
        if (dut.req_valid && !held) {
            require(dut.addr == pc, "wrong request address");
            // Unique ADDI payloads distinguish repeated requests to the same address.
            offer = {pc, ((accepted & 4095u) << 20) | 0x13u, generation, random() % 19 == 0};
        }
        held = dut.req_valid && !dut.req_ready;
        if (dut.redirect) {
            expected.clear();
            ++generation;
            ++redirects;
            stalled += held;
            concurrent += dut.req_valid && dut.req_ready && dut.rsp_valid;
            pc = dut.target;
        }
        recovering = dut.redirect;
        if (dut.rsp_valid) {
            const Entry &e = pending.front();
            if (e.generation == generation) expected.push_back(e);
            else {
                ++dropped;
                old_faults += e.error;
                wrapped += generation - e.generation >= 16;
            }
            pending.pop_front();
        }
        if (dut.req_valid && dut.req_ready) {
            pending.push_back(offer);
            ++accepted;
            if (offer.generation == generation) pc += 4;
        }
        require(pending.size() <= 4, "fetch credit exceeded");
        full += pending.size() == 4;
        dut.clk = 1;
        dut.eval();
    }
    dut.final();
    std::cout << "cycles=100000 accepted=" << accepted << " dropped=" << dropped
              << " decoded=" << decoded << " redirects=" << redirects
              << " full=" << full << " redirect_with_both_handshakes=" << concurrent
              << " redirect_while_stalled=" << stalled << " live_faults=" << faults
              << " discarded_faults=" << old_faults << " wrap_discards=" << wrapped << '\n';
    return !(decoded && concurrent && stalled && faults && old_faults && full && wrapped >= 4);
}
