#pragma once
#include <stdint.h>
#include "s1.h"

#define BSP_REG(addr) (*(volatile uint32_t *)(addr))
#define BSP_TIME_HZ 100000000u
#define BSP_MTIE (1u << 7)
#define BSP_MEIE (1u << 11)
#define BSP_KEY 1u
#define BSP_FRAME 2u
#define BSP_COMM 4u

static inline uint64_t bsp_time(void) {
    uint32_t hi, lo;
    do {
        hi = BSP_REG(S1_TIMER_TIME_HI);
        lo = BSP_REG(S1_TIMER_TIME_LO);
    } while (hi != BSP_REG(S1_TIMER_TIME_HI));
    return ((uint64_t)hi << 32) | lo;
}

static inline void bsp_alarm(uint64_t deadline) {
    // RV32 split write. Never expose a deadline earlier than both old and new.
    BSP_REG(S1_TIMER_CMP_LO) = UINT32_MAX;
    BSP_REG(S1_TIMER_CMP_HI) = deadline >> 32;
    BSP_REG(S1_TIMER_CMP_LO) = (uint32_t)deadline;
}

static inline void bsp_irq_mask(uint32_t mask) {
    __asm__ volatile ("csrw mie, %0" :: "r"(mask) : "memory");
}

static inline uint32_t bsp_irq_save(void) {
    uint32_t status;
    __asm__ volatile ("csrrci %0, mstatus, 8" : "=r"(status) :: "memory");
    return status & 8;
}

static inline void bsp_irq_restore(uint32_t saved) {
    if (saved) __asm__ volatile ("csrsi mstatus, 8" ::: "memory");
    else __asm__ volatile ("csrci mstatus, 8" ::: "memory");
}

static inline void bsp_sources(uint32_t sources) {
    BSP_REG(S1_IRQ_ENABLE) = sources;
}

static inline uint32_t bsp_active(void) {
    return BSP_REG(S1_IRQ_PENDING) & BSP_REG(S1_IRQ_ENABLE);
}

// One consumer only. Reading INPUT.HEAD never pops an event.
static inline uint32_t bsp_key(void) {
    uint32_t event = BSP_REG(S1_INPUT_HEAD);
    if (event >> 31) BSP_REG(S1_INPUT_ACK) = 1;
    return event;
}

static inline uint32_t bsp_frame_ack(void) {
    BSP_REG(S1_IRQ_CLEAR) = BSP_FRAME;
    return BSP_REG(S1_DISPLAY_FRAMES);
}

// Application hook. Return the original PC for IRQs. Only a recognized
// synchronous exception may explicitly change the resume address.
uint32_t bsp_trap(uint32_t cause, uint32_t pc, uint32_t tval);
