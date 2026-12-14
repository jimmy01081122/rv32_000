#include "../../../sim/tb/s1_host.h"

int main(int argc, char **argv) {
    assert(argc == 2);
    const bool scan = std::string(argv[1]) == "scan";
    Vrv32_s1_soc d;
    Memory mem;
    auto rom = load("boot.bin"), img = load(scan ? "scan.img" : "probe.img");
    assert(rom.size() <= 8168 && img.size() > 20);
    rom.resize(8168);
    rom.insert(rom.end(), img.begin(), img.begin()+20);
    for (int j = 0; j < 4; ++j) rom.push_back((img.size()-20) >> (8*j));
    std::copy(img.begin()+20, img.end(), mem.ram.begin());
    d.rst = d.rom_load = 1;
    for (unsigned i = 0; i < 2048; ++i) {
        d.rom_index = i; d.rom_word = word(rom, i*4); tick(d);
    }
    d.rst = d.rom_load = 0;
    d.tx_ready = d.key_down = 1;
    unsigned sent = 0, acks = 0, tx = 0, traps = 0, pixels = 0, clears = 0;
    unsigned tx_cycle = 0, frame_cycle = 0, sent_pc = 0;
    while (cycles < (scan ? 4100000u : 700000u)) {
        d.key_valid = 0;
        mem.step(d);
        if (d.trap) {
            assert(!d.retire);
            ++traps;
            std::cerr << "trap " << traps << " cycle " << cycles << " pc 0x"
                      << std::hex << d.retired_pc << std::dec << "\n";
            if (traps == 5) {
                assert(tx_cycle);
                std::cout << "key during UART write to trap: " << cycles-tx_cycle << " cycles\n";
            }
            if (traps == 9) {
                assert(frame_cycle);
                std::cout << "last pixel to trap: " << cycles-frame_cycle << " cycles\n";
            }
        }
        if (d.retire) sent_pc = d.retired_pc;
        bool write = d.dev_commit && d.dev_write;
        if ((write && d.dev_addr == S1_UART_TX) ||
            (!sent && d.read_fire && d.dev_addr == S1_IRQ_PENDING) ||
            (d.read_fire && d.dev_addr == S1_IRQ_CLEAR)) {
            assert(sent < 3);
            d.key_valid = 1;
            d.key_code = 42 + sent++;
            if (d.dev_addr == S1_UART_TX) tx_cycle = cycles;
        }
        if (write && d.dev_addr == S1_INPUT_ACK) acks++;
        if (write && d.dev_addr == S1_IRQ_CLEAR) clears++;
        if (d.tx_valid && d.tx_ready) {
            assert(d.tx_data == 'K');
            tx++;
        }
        if (d.pixel_valid) {
            assert(scan && !d.pixel && d.frame_start == (pixels % 76800 == 0));
            if (++pixels == 76800) frame_cycle = cycles;
        }
        if (d.result_done) {
            std::cerr << "result 0x" << std::hex << d.test_result << std::dec
                      << " line " << (d.test_result & 0x7fffffff) << "\n";
            assert(d.test_result == 0x80000000 && tx == 1 && sent == 3 && acks == 3);
            assert(traps == (scan ? 9u : 8u) && clears == unsigned(scan));
            if (scan) assert(frame_cycle && mem.bursts >= 4800);
            std::cout << "PASS " << argv[1] << " traps=" << traps << " keys=" << acks
                      << " TX=" << tx << " frame ACK=" << clears << " cycles=" << cycles << "\n";
            return 0;
        }
        tick(d);
    }
    std::cerr << "timeout last pc 0x" << std::hex << sent_pc << std::dec
              << " sent=" << sent << " acks=" << acks << " traps=" << traps << "\n";
    return 1;
}
