// Collect bus side effects and actual retirement values independently.
#include "Vtext_node.h"
#include "fixed_time_memory.h"
#include "sim_mem.h"
#include <deque>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

static unsigned tick;
double sc_time_stamp() { return 2.0 * tick; }

static void check(bool ok, const char *reason) {
    if (!ok) throw std::runtime_error(reason);
}

int main(int argc, char **argv) try {
    check(argc == 3, "usage: fifo program.elf fast|slow");
    const bool slow = std::string(argv[2]) == "slow";
    check(slow || std::string(argv[2]) == "fast", "bad timing");
    constexpr uint32_t port = 0x40000000;
    SimMemory ram;
    uint32_t entry = 0;
    check(ram.load_elf(argv[1], entry) && entry == SimMemory::RAM_BASE, "bad ELF");
    FixedTimePort fetch{1, 1, 4};
    Vtext_node c;
    std::deque<uint32_t> fifo{17, 34};
    std::vector<uint32_t> loads, offsets;
    std::string bus;
    bool read = false, write = false, aw = false, w = false, exit_seen = false, done = false;
    uint32_t addr = 0, data = 0, resp = 0, reported = 0;
    unsigned due = 0, blocked = 0, forwarded = 0, divider = 0, first_ar = 0, last_retire = 0;
    for (tick = 0; tick < 512 && !done; ++tick) {
        c.clk = 0;
        c.rst = tick < 10;
        c.imem_req_ready = fetch.ready(tick);
        c.imem_rsp_valid = fetch.valid(tick);
        c.imem_rsp_rdata = c.imem_rsp_valid ? fetch.front().data : 0;
        c.arready = !read && !write && (!slow || tick % 4 == 1);
        c.awready = !aw && !write && (!slow || w);
        c.wready = !w && !write;
        c.rvalid = read && tick >= due;
        c.bvalid = write && tick >= due;
        c.rdata = resp;
        c.rresp = c.bresp = 0;
        c.eval();
        if (!c.rst) {
            blocked = c.blocked ? blocked + 1 : 0;
            forwarded += c.forwarding;
            if (c.imem_rsp_valid && c.imem_rsp_ready) fetch.consume(tick);
            if (c.imem_req_valid && c.imem_req_ready)
                fetch.accept(tick, ram.read32(c.imem_req_addr));
            if (c.rvalid && c.rready) read = false;
            if (c.bvalid && c.bready) write = false;
            if (c.arvalid && c.arready) {
                check(!aw && !w && !write && !read && !exit_seen, "invalid AR");
                if (!first_ar) first_ar = tick;
                if (c.araddr == port) {
                    check(!fifo.empty(), "empty FIFO");
                    resp = fifo.front();
                    fifo.pop_front();
                    bus += 'R';
                } else {
                    check(c.araddr == entry, "unknown read");
                    resp = ram.read32(entry);
                    bus += 'M';
                }
                read = true;
                due = tick + (slow ? 5 : 1);
            }
            if (c.awvalid && c.awready) {
                aw = true;
                addr = c.awaddr;
            }
            if (c.wvalid && c.wready) {
                check(c.wstrb == 15, "partial write");
                w = true;
                data = c.wdata;
            }
            if (aw && w) {
                check(!write && !read && !exit_seen, "invalid write");
                if (addr == port) {
                    check(data == 99, "unexpected FIFO payload");
                    fifo.push_back(data);
                    bus += 'W';
                } else {
                    check(addr == SimMemory::SIM_EXIT, "unknown write");
                    exit_seen = true;
                    reported = data;
                }
                write = true;
                aw = w = false;
                due = tick + (slow ? 3 : 1);
            }
        }
        c.clk = 1;
        c.eval();
        check(!c.trap && !Verilated::gotFinish(), "trap or simulation stopped");
        if (!c.rst && c.retired) {
            last_retire = tick;
            offsets.push_back(c.retire_pc - entry);
            check(c.retire_insn == ram.read32(c.retire_pc), "retired word mismatch");
            if (c.retire_pc == entry + 12) {
                check(c.retire_result == 5, "DIVU result");
                divider = tick;
            }
            if ((c.retire_insn & 127) == 3) loads.push_back(c.retire_result);
            if ((c.retire_insn & 127) == 35 && exit_seen) {
                check(!read && !write && !loads.empty() && reported == loads.back(), "exit mismatch");
                done = true;
            }
        }
    }
    c.final();
    check(divider && (done || (blocked >= 400 && last_retire + 400 < tick)), "unexplained timeout");
    std::cout << "{\"done\":" << done << ",\"bus\":\"" << bus << "\",\"loads\":[";
    for (size_t i = 0; i < loads.size(); ++i) std::cout << (i ? "," : "") << loads[i];
    std::cout << "],\"retired_offsets\":[";
    for (size_t i = 0; i < offsets.size(); ++i) std::cout << (i ? "," : "") << offsets[i];
    std::cout << "],\"forwarded\":" << forwarded << ",\"blocked_tail\":" << blocked
              << ",\"div_retire\":" << divider << ",\"first_ar\":" << first_ar
              << ",\"last_retire\":" << last_retire << "}\n";
    return 0;
} catch (const std::exception &e) {
    std::cerr << "tick=" << tick << " " << e.what() << "\n";
    return 1;
}
