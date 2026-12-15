#include "bsp.h"
#include "transport.h"

static Transport link;
static uint8_t draft[TEXT_MAX];
static unsigned length;
static bool up;
static volatile bool events;

// Only the foreground owns both FIFOs. Mask level IRQs until service
// completes, so sustained RX cannot starve parsing or outbound ACKs.
uint32_t bsp_trap(uint32_t cause, uint32_t pc, uint32_t tval) {
    (void)tval;
    if (cause != 0x8000000bu) {
        BSP_REG(S1_TEST_RESULT) = 0x80000000u | (cause & 255);
        for (;;) {}
    }
    bsp_sources(0);
    events = true;
    return pc;
}

static void log_byte(uint8_t byte) {
    while (!(BSP_REG(S1_UART_STATUS) & 2)) {}
    BSP_REG(S1_UART_TX) = byte;
}

static void event(uint8_t code) {
    log_byte(code);
    log_byte('\n');
}

static void keyboard(void) {
    uint32_t key = bsp_key();
    if ((key >> 28) != 9) return;
    uint8_t c = key;
    if (c == '\n') {
        if (transport_send(&link, draft, length)) {
            length = 0;
            event('T');
        } else event('!');
    } else if (c == 8) {
        if (length) {
            --length;
            while (length && (draft[length] & 0xc0) == 0x80) --length;
        }
    } else if (length < TEXT_MAX) draft[length++] = c;
    else event('!');
}

static void receive(void) {
    for (unsigned n = 0; n < 16; ++n) {
        uint32_t head = BSP_REG(S1_COMM_RX_HEAD);
        if (!(head >> 31)) break;
        BSP_REG(S1_COMM_RX_ACK) = 1;
        if (BSP_REG(S1_COMM_SESSION) != link.session) break;
        bool busy = link.tx_len != 0;
        transport_receive(&link, head);
        if (busy && !link.tx_len) event('A');
        if (link.rx_len) {
            log_byte('R');
            for (unsigned i = 0; i < link.rx_len; ++i) log_byte(link.rx[i]);
            log_byte('\n');
            link.rx_len = 0;
        }
    }
}

int main(void) {
    events = true;
    bsp_irq_mask(BSP_MEIE);
    bsp_irq_restore(8);
    for (;;) {
        if (events) {
            events = false;
            if (BSP_REG(S1_COMM_STATUS) & 8) BSP_REG(S1_COMM_CLEAR) = 1;
            uint32_t session = BSP_REG(S1_COMM_SESSION);
            if (session != link.session) {
                if (link.tx_len) event('X');
                transport_reset(&link, session);
                event('S');
            }
            bool online = (BSP_REG(S1_COMM_STATUS) & 4) != 0;
            if (online != up) {
                up = online;
                event(up ? 'U' : 'D');
            }
            receive();
            keyboard();
            bsp_sources(BSP_COMM | BSP_KEY);
        }
        // Never spin on a full TX queue. Both peers must keep draining RX.
        if (up && (link.tx_len || link.ack_due || link.cursor < link.end)) {
            uint64_t now = bsp_time();
            for (unsigned i = 0; i < 8; ++i) {
                uint8_t byte;
                if (!(BSP_REG(S1_COMM_STATUS) & 2) ||
                    !transport_transmit(&link, now, &byte)) break;
                BSP_REG(S1_COMM_TX) = byte;
            }
        }
    }
}
