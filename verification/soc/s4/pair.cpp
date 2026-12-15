#include "../../../sim/tb/s1_host.h"
#include <cstdlib>
#include <deque>
#include <utility>
#include <string>

struct Board {
    Vrv32_s1_soc d;
    Memory mem;
    std::string log, keys;
    unsigned irq = 0, consumed = 0, keys_pending = 0;
    Board(const char *name, const std::string &dir) : d(name) {
        auto rom = load((dir+"boot.bin").c_str());
        auto img = load((dir+"chat.img").c_str());
        assert(rom.size() <= 8168 && img.size() > 20);
        rom.resize(8168);
        rom.insert(rom.end(), img.begin(), img.begin()+20);
        for (unsigned i = 0; i < 4; i++) rom.push_back((img.size()-20) >> (8*i));
        std::copy(img.begin()+20, img.end(), mem.ram.begin());
        d.rst = d.rom_load = 1;
        for (unsigned i = 0; i < 2048; ++i) {
            d.rom_index = i; d.rom_word = word(rom, i*4); tick(d);
        }
        d.rom_load = d.rst = 0;
        d.tx_ready = d.key_down = 1;
    }
    void type(const std::string &text) {
        assert(keys.empty() && text.size() <= 240);
        keys = text + "\n";
    }
    void drive(bool up, unsigned session) {
        d.link_up = up;
        d.link_session = session;
        d.key_valid = !keys.empty() && keys_pending < 16;
        if (d.key_valid) {
            ++keys_pending;
            d.key_code = keys[0];
            keys.erase(0,1);
        }
        mem.step(d);
        if (d.dev_commit && d.dev_write && d.dev_addr == S1_INPUT_ACK) {
            assert(keys_pending);
            --keys_pending;
        }
        if (d.trap) ++irq;
        if (d.tx_valid && d.tx_ready) log += char(d.tx_data);
        if (d.dev_commit && d.dev_write && d.dev_addr == S1_COMM_RX_ACK) consumed++;
        assert(!d.result_done);
    }
};

// Bounded flight buffer in each direction. Only accepted bytes travel.
// Commit both transfers after evaluating both boards at the same clock phase.
struct Pipe {
    std::deque<uint8_t> q;
    Bytes trace;
    unsigned accepted = 0, dropped = 0, flips = 0, blocked = 0;
    bool drop = false, hold = false;
    unsigned flip_at = 0;
    void drive(Board &src, Board &dst) {
        src.d.link_tx_ready = !hold && q.size() < 4 && cycles % 5 != 0;
        dst.d.link_rx_valid = !q.empty();
        dst.d.link_rx_data = q.empty() ? 0 : q.front();
    }
    void transfer(Board &src, Board &dst) {
        if (dst.d.link_rx_valid && dst.d.link_rx_ready) q.pop_front();
        if (!src.d.link_tx_valid) return;
        if (!src.d.link_tx_ready) { ++blocked; return; }
        ++accepted;
        uint8_t b = src.d.link_tx_data;
        if (flip_at == accepted) { b ^= 1; ++flips; }
        if (trace.size() < 128) trace.push_back(b);
        if (drop) ++dropped;
        else q.push_back(b);
    }
};

int main(int argc, char **argv) {
    const std::string path = argv[0];
    const auto dir = path.substr(0, path.find_last_of('/')+1);
    Board a("A", dir), b("B", dir);
    cycles = 0;
    Pipe ab, ba;
    bool up = true;
    unsigned session = 1;
    auto step = [&]() {
        ab.drive(a,b); ba.drive(b,a);
        a.drive(up, session); b.drive(up, session);
        ab.transfer(a,b); ba.transfer(b,a);
        a.d.clk = b.d.clk = 1;
        a.d.eval(); b.d.eval();
        a.d.clk = b.d.clk = 0;
        a.d.eval(); b.d.eval();
        ++cycles;
    };
    auto run = [&](unsigned n) { while (n--) step(); };
    auto until = [&](auto done, unsigned budget = 400000) {
        while (!done() && budget) { step(); --budget; }
        if (!done()) {
            std::cerr << "timeout " << cycles << " A [" << a.log << "] B [" << b.log
                      << "] bytes " << ab.accepted << "/" << ba.accepted << "\n";
            std::exit(1);
        }
    };
    auto check = [&](const char *name, std::string x, std::string y) {
        until([&]{ return a.log.size() >= x.size() && b.log.size() >= y.size(); });
        run(2500);
        if (a.log != x || b.log != y) {
            std::cerr << name << " A [" << a.log << "] B [" << b.log << "]\n";
            std::exit(1);
        }
        a.log.clear(); b.log.clear();
        std::cout << "PASS " << name << " cycle=" << cycles << std::endl;
    };
    until([&]{ return a.log == "S\nU\n" && b.log == a.log; }, 700000);
    check("two ROM boots", "S\nU\n", "S\nU\n");
    if (argc == 2 && std::string(argv[1]) == "--chat") {
        std::string line;
        while (std::getline(std::cin, line)) {
            if (line.size() < 3 || line.size() > 242 || line[1] != ' ' ||
                (line[0] != 'A' && line[0] != 'B') || line.find('\b') != std::string::npos) {
                std::cerr << "Expected A or B, a space, then 1..240 bytes of text\n";
                return 2;
            }
            Board &src = line[0] == 'A' ? a : b;
            Board &dst = line[0] == 'A' ? b : a;
            src.type(line.substr(2));
            until([&]{ return src.log == "T\nA\n" && !dst.log.empty() &&
                               dst.log.back() == '\n'; }, 1200000);
            assert(dst.log == "R" + line.substr(2) + "\n");
            std::cout << (line[0] == 'A' ? "B" : "A") << " received "
                      << dst.log.substr(1) << std::flush;
            src.log.clear(); dst.log.clear();
        }
        return 0;
    }
    assert(argc == 1);
    a.type("Hello B"); b.type("你好 A");
    check("duplex UTF-8", "T\nR你好 A\nA\n", "T\nRHello B\nA\n");

    const Bytes stale = ab.trace;

    // Drop the complete return path for less than one retry interval.
    ba.drop = true;
    a.type("once");
    until([&]{ return b.log == "Ronce\n"; });
    run(20000);
    assert(ba.dropped >= 16 && a.log == "T\n");
    ba.drop = false;
    check("lost ACK, one delivery", "T\nA\n", "Ronce\n");

    ab.flip_at = ab.accepted + 12;
    a.type("checksum");
    check("corrupt DATA, retry", "T\nA\n", "Rchecksum\n");
    assert(ab.flips == 1);

    unsigned start = ba.accepted;
    b.type("reconnect");
    until([&]{ return ba.accepted == start + 7; });
    up = false;
    ab.q.clear(); ba.q.clear();
    check("cut mid-frame", "D\n", "T\nD\n");
    up = true;
    check("same session", "U\nRreconnect\n", "U\nA\n");

    // Pause B to fill RX and the flight queue, stalling A.
    b.d.pause_fetch = 1;
    start = ab.accepted;
    a.type("backpressure");
    run(35000);
    assert(ab.accepted-start == 20 && ab.q.size() == 4 && !b.d.link_rx_ready);
    b.d.pause_fetch = 0;
    check("RX backpressure", "T\nA\n", "Rbackpressure\n");

    // A full local TX FIFO must resume without losing the held byte.
    ab.hold = true;
    a.type("held");
    run(28000);
    assert(a.d.link_tx_valid && a.log == "T\n" && b.log.empty());
    ab.hold = false;
    check("TX backpressure", "T\nA\n", "Rheld\n");
    // Reset B alone while A awaits an ACK. Reset B's external memory
    // transactions with the processor, preserving the preloaded image.
    ba.drop = true;
    a.type("uncertain");
    until([&]{ return b.log == "Runcertain\n"; });
    run(10000);
    assert(a.log == "T\n");
    a.log.clear(); b.log.clear();
    b.d.rst = 1;
    session++;
    up = false;
    run(4);
    Memory fresh;
    fresh.ram.swap(b.mem.ram);
    b.mem = std::move(fresh);
    ab.q.clear(); ba.q.clear();
    ba.drop = false;
    b.d.rst = 0;
    until([&]{ return b.log == "S\n"; }, 700000);
    check("peer reset cancels pending DATA", "X\nS\nD\n", "S\n");

    up = true;
    check("new session", "U\n", "U\n");
    // Replay the DATA and ACK from session 1. Neither may affect sequence 1.
    for (uint8_t byte : stale) {
        until([&]{ return ab.q.size() < 4; });
        ab.q.push_back(byte);
    }
    run(15000);
    assert(a.log.empty() && b.log.empty());
    b.type("new");
    check("old packets rejected, new traffic works", "Rnew\n", "T\nA\n");
    std::string full;
    for (int i = 0; i < 80; ++i) full += "訊";
    assert(full.size() == 240);
    a.type(full);
    until([&]{ return a.log == "T\nA\n"; }, 1200000);
    check("240-byte UTF-8 input and delivery", "T\nA\n", "R" + full + "\n");
    b.type("new");
    check("same text, distinct sequence", "Rnew\n", "T\nA\n");
    assert(a.irq && b.irq && a.consumed && b.consumed && ab.blocked && ba.blocked);
    std::cout << "bytes=" << ab.accepted << "/" << ba.accepted
              << " dropped=" << ba.dropped << " IRQ=" << a.irq << "/" << b.irq << std::endl;
}
