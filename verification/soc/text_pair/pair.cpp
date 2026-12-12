#include "Vtext_node.h"
#include "sim_mem.h"
#include "fixed_time_memory.h"
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>

static unsigned tick;
double sc_time_stamp() { return 2.0 * tick; }

constexpr uint32_t TX = 0x40000000, RX = TX + 0x100;
constexpr size_t slots = 64;
enum class Mode { normal, stalled, cut, corrupt };

static void check(bool ok, const char *reason) {
    if (!ok) throw std::runtime_error(reason);
}

struct Node {
    Vtext_node cpu;
    SimMemory ram;
    FixedTimePort fetch{1, 1, 4};
    std::string tx, rx, console;
    bool address = false, data = false, write_rsp = false, read_rsp = false;
    uint32_t addr = 0, word = 0, mask = 0, result = 0;
    unsigned due = 0, aw_first = 0, w_first = 0, together = 0;
    int status = -1;

    Node(const char *name, const char *file) : cpu(name) {
        uint32_t entry = 0;
        check(ram.load_elf(file, entry) && entry == SimMemory::RAM_BASE, "bad ELF");
    }
    ~Node() { cpu.final(); }

    uint32_t read(uint32_t a) {
        if (a >= RX && a < RX + 4*slots && !(a & 3)) {
            size_t index = (a - RX) / 4;
            return index < rx.size() ? 0x100u | uint8_t(rx[index]) : 0;
        }
        check(a >= SimMemory::RAM_BASE && a < SimMemory::RAM_BASE + SimMemory::RAM_SIZE,
              "unmapped read");
        return ram.read32(a);
    }

    void write() {
        check(mask == 15, "unexpected strobe");
        if (addr == TX) {
            check(tx.size() < slots && word < 256, "invalid TX");
            tx += char(word);
        } else if (addr == SimMemory::SIM_PUTC) {
            console += char(word);
        } else if (addr == SimMemory::SIM_EXIT) {
            check(status < 0 && word <= 1, "invalid exit");
            status = int(word);
        } else {
            throw std::runtime_error("unmapped write");
        }
    }

    void step(bool stalled) {
        auto &c = cpu;
        c.clk = 0;
        c.rst = tick < 10;
        c.imem_req_ready = fetch.ready(tick);
        c.imem_rsp_valid = fetch.valid(tick);
        c.imem_rsp_rdata = c.imem_rsp_valid ? fetch.front().data : 0;
        c.arready = !read_rsp && (!stalled || tick % 4 == 1);
        // Alternate which half of each write is deliberately held back.
        bool addr_first = ((aw_first + w_first) % 2 == 0);
        c.awready = !address && !write_rsp && (!stalled || addr_first || data);
        c.wready = !data && !write_rsp && (!stalled || !addr_first || address);
        c.rvalid = read_rsp && tick >= due;
        c.bvalid = write_rsp && tick >= due;
        c.rdata = result;
        c.rresp = c.bresp = 0;
        c.eval();
        if (!c.rst) {
            if (c.imem_rsp_valid && c.imem_rsp_ready) fetch.consume(tick);
            if (c.imem_req_valid && c.imem_req_ready)
                fetch.accept(tick, ram.read32(c.imem_req_addr));
            if (c.rvalid && c.rready) read_rsp = false;
            if (c.bvalid && c.bready) write_rsp = false;
            if (c.arvalid && c.arready) {
                check(!address && !data && !write_rsp && c.arprot == 1, "read overlap");
                result = read(c.araddr);
                read_rsp = true;
                due = tick + (stalled ? 5 : 1);
            }
            const bool aw = c.awvalid && c.awready, w = c.wvalid && c.wready;
            if (!address && !data) {
                if (aw && w) ++together;
                else if (aw) ++aw_first;
                else if (w) ++w_first;
            }
            if (aw) {
                check(c.awprot == 1, "unexpected AWPROT");
                address = true;
                addr = c.awaddr;
            }
            if (w) {
                data = true;
                word = c.wdata;
                mask = c.wstrb;
            }
            if (address && data) {
                check(!read_rsp && !write_rsp, "write overlap");
                write();
                address = data = false;
                write_rsp = true;
                due = tick + (stalled ? 3 : 1);
            }
        }
        c.clk = 1;
        c.eval();
        check(!c.trap && !Verilated::gotFinish(), "unexpected trap or simulator stop");
    }

    bool done() const {
        return status >= 0 && !write_rsp && !read_rsp && !address && !data;
    }
};

int main(int argc, char **argv) try {
    check(argc == 4, "usage: pair A.elf B.elf normal|stalled|cut|corrupt");
    const std::string option = argv[3];
    const Mode mode = option == "normal" ? Mode::normal :
                      option == "stalled" ? Mode::stalled :
                      option == "cut" ? Mode::cut :
                      option == "corrupt" ? Mode::corrupt :
                      throw std::runtime_error("invalid mode");
    Node a("A", argv[1]), b("B", argv[2]);
    const std::string question = "A: Hello B!", reply = "B: Hello A!";
    for (tick = 0; tick < 20000; ++tick) {
        a.step(mode == Mode::stalled);
        b.step(mode == Mode::stalled);
        // Transfer only after both edges. No host-generated replies.
        if (mode != Mode::cut && b.rx.size() < a.tx.size()) {
            char byte = a.tx[b.rx.size()];
            if (mode == Mode::corrupt && b.rx.empty()) byte ^= 1;
            b.rx += byte;
        }
        if (a.rx.size() < b.tx.size()) a.rx += b.tx[a.rx.size()];
        if (a.done() && b.done()) break;
    }
    check(a.tx == question + '\0', "wrong request");
    if (mode == Mode::cut || mode == Mode::corrupt) {
        check(tick == 20000 && a.status < 0 && b.tx.empty() && a.console.empty()
              && b.console.empty(), "unexpected reply");
        check(mode == Mode::cut ? b.status < 0 : b.status == 1, "negative control failed");
    } else {
        check(tick < 20000 && a.status == 0 && b.status == 0, "firmware failure or timeout");
        check(b.tx == reply + '\0' && a.console == reply && b.console == question,
              "message mismatch");
        for (const Node *n : {&a, &b})
            check(mode == Mode::stalled ? n->aw_first && n->w_first : n->together > 0,
                  "missing write channel coverage");
    }
    std::cout << "PASS " << option << " tick=" << tick << " A_received=[" << a.console
              << "] B_received=[" << b.console << "] A_status=" << a.status
              << " B_status=" << b.status << "\n";
    return 0;
} catch (const std::exception &error) {
    std::cerr << "FAIL tick=" << tick << " " << error.what() << "\n";
    return 1;
}
