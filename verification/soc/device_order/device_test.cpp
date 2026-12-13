#include "Vdevice_top.h"
#include <iostream>
#include <stdexcept>
#include <string>

static unsigned cycle = 0;
double sc_time_stamp() { return 2.0 * cycle; }

static void check(bool ok, const char *what) {
    if (!ok) throw std::runtime_error(std::to_string(cycle) + ": " + what);
}

static void step(Vdevice_top &t) {
    t.clk = 1;
    t.eval();
    ++cycle;
    t.clk = 0;
    t.eval();
}

constexpr unsigned page = 0x40000000, ram = 0x80000000;
static unsigned tag(unsigned n) { return ((n & 4095) << 4) | (n & 15); }
static unsigned address(unsigned n) { return page + 4 * ((n * 137) & 1023); }

static void offer(Vdevice_top &t, unsigned n) {
    t.present = 1;
    t.load_tag = tag(n);
    t.test_addr = address(n);
    t.no_dst = n % 7 == 0;
    t.fp = n % 2;
    t.eval();
    check(t.consumed, "AGU not released");
}

static void idle(Vdevice_top &t) {
    t.present = t.reply = t.head_open = t.accept = t.flush = t.collide = 0;
    t.eval();
}

// Inspect the registered request, hold it under backpressure, then consume it.
static void send(Vdevice_top &t, unsigned n) {
    t.head_open = 1;
    t.head_tag = tag(n);
    for (unsigned i = 0; i <= n % 5; ++i) {
        t.accept = i == n % 5;
        t.eval();
        check(t.req_valid && t.bus_addr == address(n) && t.lanes == 15, "request lost or changed");
        step(t);
    }
    check(!t.req_valid, "duplicate offered");
    t.accept = 0;
}

static void respond(Vdevice_top &t, unsigned n) {
    bool collision = n % 2 == 0 && n % 7 && n % 11 == 0;
    t.collide = collision;
    t.word = 0x50000000 + n;
    t.reply = 1;
    t.eval();
    check(t.rsp_ready && bool(t.incoming) == !collision, "response arbitration");
    if (collision) {
        check(!t.cmp_valid, "collision overwrote destination");
        step(t);
        t.reply = t.collide = 0;
        t.eval();
    }
    check(t.cmp_valid && !t.fault && t.cmp_tag == tag(n), "completion identity");
    check(t.cmp_data == t.word && t.cmp_domain == 1 + n % 2 &&
          t.cmp_phys == 16 + (n & 15) && bool(t.written) == (n % 7 != 0), "writeback metadata");
    step(t);
    idle(t);
    check(!t.cmp_valid && !t.req_valid, "duplicate response");
}

int main() {
    Vdevice_top t;
    t.clk = t.error = 0;
    t.rst = 1;
    idle(t);
    step(t);
    t.rst = 0;
    // Fill all slots, younger first. Cross the 12-bit sequence wrap and
    // reuse every complete tag. Present an incorrect sequence before each head.
    for (unsigned base = 0; base < 8192; base += 16) {
        for (int i = 15; i >= 0; --i) {
            offer(t, base + i);
            check(!t.req_valid, "speculative read");
            step(t);
        }
        idle(t);
        for (unsigned n = base; n < base + 16; ++n) {
            t.head_open = 1;
            t.head_tag = tag(n) ^ 16;
            t.eval();
            check(!t.req_valid, "stale sequence accepted");
            step(t);
            send(t, n);
            respond(t, n);
        }
    }
    // Simultaneous pop and capture in different slots.
    offer(t, 1);
    step(t);
    t.head_open = t.accept = 1;
    t.head_tag = tag(1);
    offer(t, 2);
    check(t.req_valid && t.bus_addr == address(1), "concurrent request");
    step(t);
    t.present = t.accept = 0;
    respond(t, 1);
    send(t, 2);
    respond(t, 2);
    // A younger stalled RAM offer already owns the port when the device
    // becomes head. The device waits for its buffered completion to drain.
    offer(t, 3);
    step(t);
    t.test_addr = ram;
    t.load_tag = tag(4);
    t.fp = 0;
    t.eval();
    check(t.req_valid && !t.consumed && t.bus_addr == ram, "RAM offer");
    step(t);
    t.head_tag = tag(3);
    t.head_open = 1;
    t.eval();
    check(t.req_valid && !t.consumed && t.bus_addr == ram, "RAM preempted");
    step(t);
    t.accept = 1;
    t.eval();
    check(t.consumed && t.bus_addr == ram, "held RAM not accepted");
    step(t);
    t.accept = t.present = 0;
    t.reply = 1;
    t.eval();
    check(t.rsp_ready && !t.incoming && !t.req_valid, "RAM response");
    step(t);
    t.reply = 0;
    t.eval();
    check(t.cmp_valid && t.cmp_tag == tag(4) && !t.req_valid, "RAM buffer");
    step(t);
    send(t, 3);
    respond(t, 3);
    // Reset or recover while a younger device request is parked.
    for (bool reset : {false, true}) {
        offer(t, 6);
        step(t);
        t.head_tag = tag(5);
        t.rst = reset;
        t.flush = !reset;
        t.eval();
        check(!t.req_valid, "issued during recovery");
        step(t);
        idle(t);
        t.rst = 0;
        t.head_open = 1;
        t.head_tag = tag(6);
        t.eval();
        check(!t.req_valid, "stale slot survived recovery");
        idle(t);
    }
    t.final();
    std::cout << "PASS cycles=" << cycle << " reverse_order_loads=8192 slots=16"
              << " concurrent=1 RAM_backpressure=1 flush=1 reset=1\n";
}
