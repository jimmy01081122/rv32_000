#include "Vrv32_s1_soc.h"
#include "s1.h"
#include <algorithm>
#include <cassert>
#include <fstream>
#include <iostream>
#include <vector>

static unsigned cycles;
double sc_time_stamp() { return cycles * 2.0; }
using Bytes = std::vector<unsigned char>;
static Bytes load(const char *name) {
    std::ifstream f(name, std::ios::binary);
    assert(f.good());
    return Bytes(std::istreambuf_iterator<char>(f), {});
}
static unsigned word(const Bytes &v, size_t off) {
    unsigned x = 0;
    for (int j = 0; j < 4; j++) x |= unsigned(v.at(off + j)) << (8*j);
    return x;
}
static void tick(Vrv32_s1_soc &d) {
    d.eval(); d.clk = 1; d.eval(); d.clk = 0; d.eval(); cycles++;
}

struct Memory {
    Bytes ram = Bytes(S1_DATA_END - S1_APP_BASE);
    unsigned addr = 0, beats = 0, writes = 0, reads = 0, bursts = 0;
    unsigned payload = 0, mask = 0;
    bool aw = false, w = false;
    void step(Vrv32_s1_soc &d) {
        d.m_arready = !beats && cycles % 5 != 0;
        d.m_awready = !aw && cycles % 3 == 1;
        d.m_wready = !w && cycles % 4 == 2;
        d.m_rvalid = beats && cycles % 7 != 1;
        d.m_rlast = beats == 1;
        d.m_rdata = beats ? word(ram, addr - S1_APP_BASE) : 0;
        d.m_bvalid = aw && w && cycles % 3;
        d.eval();
        if (d.m_arvalid && d.m_arready) {
            assert(!aw && !w && !beats && d.m_arsize == 2 && d.m_arburst == 1);
            addr = d.m_araddr;
            assert(!(addr & 3) && addr >= S1_APP_BASE && addr < S1_DATA_END);
            beats = d.m_arlen + 1;
            if (beats != 1) {
                assert(beats == 8 && !(addr & 31) && addr >= S1_FRAME_BASE && addr + 32 <= S1_FRAME_END);
                bursts++;
            } else reads++;
        }
        if (d.m_rvalid && d.m_rready) { beats--; addr += 4; }
        if (d.m_awvalid && d.m_awready) {
            assert(!beats && d.m_awlen == 0 && d.m_awsize == 2 && d.m_awburst == 1);
            aw = true; addr = d.m_awaddr;
            assert(!(addr & 3) && addr >= S1_APP_BASE && addr < S1_DATA_END);
        }
        if (d.m_wvalid && d.m_wready) {
            assert(d.m_wlast);
            w = true; payload = d.m_wdata; mask = d.m_wstrb;
        }
        if (d.m_bvalid && d.m_bready) {
            for (int j = 0; j < 4; ++j)
                if ((mask >> j) & 1) ram.at(addr - S1_APP_BASE + j) = payload >> (8*j);
            writes++; aw = w = false;
        }
    }
};

int main(int argc, char **argv) {
    assert(argc == 2);
    std::string mode = argv[1], console;
    Vrv32_s1_soc d;
    Memory mem;
    Bytes app = load("hello.bin");
    std::copy(app.begin(), app.end(), mem.ram.begin());
    d.rst = 1; tick(d); tick(d);
    d.rst = 0;
    unsigned traps = 0, reads = 0, writes = 0;
    while (cycles < 200000) {
        d.tx_ready = cycles > 5000 && cycles % 5 == 1;
        mem.step(d);
        if (d.tx_valid && d.tx_ready) console += char(d.tx_data);
        if (d.trap) traps++;
        if (d.read_fire) reads++;
        if (d.write_fire) writes++;
        if (d.result_done) {
            std::cerr << mode << " cycles=" << cycles << " result=" << std::hex << d.test_result
                      << std::dec << " traps=" << traps << " AR=" << reads << " AW=" << writes
                      << " console=" << console << std::endl;
            assert(d.test_result == 0x80000000 && traps == 3);
            assert(console == "RV32 mobile SoC ready\n");
            assert(writes == console.size() + 3);
            std::cout << "PASS " << mode << "\n";
            return 0;
        }
        tick(d);
    }
    std::cerr << "timeout pc=" << std::hex << d.pc << " traps=" << traps << " tx=" << console << "\n";
    return 1;
}
