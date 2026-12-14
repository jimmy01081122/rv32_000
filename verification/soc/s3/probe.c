#include "bsp.h"

#define CSR(name) ({ uint32_t v; __asm__ volatile ("csrr %0, " #name : "=r"(v)); v; })
#define CHECK(test) do { if (!(test)) finish(__LINE__); } while (0)
extern unsigned priority_probe(void);
extern void fault_probe(void);
extern char resume_probe[], fault_load[];
static volatile unsigned keys, timers, frames, faults;

static _Noreturn void finish(unsigned code) {
    bsp_irq_restore(0);
    BSP_REG(S1_TEST_RESULT) = 0x80000000u | code;
    for (;;) {}
}

uint32_t bsp_trap(uint32_t cause, uint32_t pc, uint32_t tval) {
    CHECK((CSR(mstatus) & 0x1888) == 0x1880);
    CHECK(!(pc & 3));
    if (cause == 5) {
        // The read was already in flight when the key arrived.
        CHECK(pc == (uint32_t)fault_load && tval == S1_IRQ_CLEAR);
        CHECK(keys == 2 && !faults && (CSR(mip) & BSP_MEIE));
        faults++;
        return pc + 4;
    }
    CHECK(tval == 0);
    if (cause == 0x8000000bu) {
        unsigned active = bsp_active();
        if (active == BSP_KEY) {
            CHECK(keys < 3);
            if (!keys) {
                CHECK(!timers && pc == (uint32_t)resume_probe);
                CHECK((CSR(mip) & BSP_MTIE) != 0);
            }
            if (keys == 2) CHECK(faults == 1);
            CHECK(bsp_key() == 0x9000002au + keys);
            keys++;
        } else {
            CHECK(active == BSP_FRAME && keys == 3 && !frames);
            frames = bsp_frame_ack();
            CHECK(frames == 1 && !(BSP_REG(S1_DISPLAY_STATUS) & 0x18));
        }
    } else {
        CHECK(cause == 0x80000007u && (CSR(mip) & BSP_MTIE));
        if (!timers) CHECK(keys == 1 && pc == (uint32_t)resume_probe);
        bsp_alarm(UINT64_MAX);
        timers++;
    }
    return pc;
}

int main(void) {
    CHECK(!CSR(mie) && !CSR(mip) && !(CSR(mstatus) & 8));
    CHECK(!keys && !timers && !frames && !faults);
    // Host injects the first key while all source masks are clear.
    while (!(BSP_REG(S1_IRQ_PENDING) & BSP_KEY)) {}
    CHECK(!CSR(mip));
    bsp_sources(BSP_KEY | BSP_FRAME);
    bsp_alarm(0);
    __asm__ volatile ("csrw mip, zero");
    CHECK(CSR(mip) == (BSP_MTIE | BSP_MEIE));
    bsp_irq_mask(UINT32_MAX);
    CHECK(CSR(mie) == (BSP_MTIE | BSP_MEIE));
    CHECK(priority_probe() == 71);
    CHECK(keys == 1 && timers == 1 && !CSR(mip));
    CHECK((CSR(mstatus) & 0x88) == 0x88);

    // MTIP must stay observable when individually masked.
    bsp_irq_mask(BSP_MEIE);
    bsp_alarm(bsp_time() + 400);
    while (!(CSR(mip) & BSP_MTIE)) {}
    CHECK(timers == 1);
    bsp_irq_mask(BSP_MTIE | BSP_MEIE);
    CHECK(timers == 2);
    unsigned saved = bsp_irq_save();
    CHECK(saved && !bsp_irq_save());
    bsp_alarm(0);
    CHECK(timers == 2);
    bsp_irq_restore(saved);
    CHECK(timers == 3);

    // Interrupt a side-effecting TX write. The host checks exactly one byte.
    BSP_REG(S1_UART_TX) = 'K';
    while (keys < 2) {}
    fault_probe();
    CHECK(keys == 3 && faults == 1);

    // Take an asynchronous tick in a loop with live registers and branches.
    bsp_alarm(bsp_time() + 800);
    volatile unsigned sum = 0;
    for (unsigned i = 0; i < 400; ++i) sum += i;
    CHECK(sum == 79800 && timers == 4);
    CHECK(!bsp_active() && !CSR(mip));
#ifdef SCAN
    BSP_REG(S1_DISPLAY_SUBMIT) = 0;
    while (!frames) {}
    CHECK(frames == 1 && !bsp_active());
#endif
    finish(0);
}
