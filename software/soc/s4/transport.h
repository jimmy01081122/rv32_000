#pragma once
#include <stdint.h>
#include <stdbool.h>

#define TEXT_MAX 240
#define RAW_MAX (10 + TEXT_MAX + 4)
#define WIRE_MAX (2 + 2 * RAW_MAX)

// One unacknowledged frame per direction. Zero-initialize before first use.
typedef struct {
    uint32_t session, tx_next, rx_next, ack_due;
    uint32_t wire_seq;
    uint64_t deadline;
    uint8_t tx[TEXT_MAX], rx[TEXT_MAX], tx_len, rx_len;
    uint8_t raw[RAW_MAX], wire[WIRE_MAX];
    unsigned used, cursor, end;
    bool escaped, discard, waiting;
} Transport;

void transport_reset(Transport *t, uint32_t session);
bool transport_send(Transport *t, const uint8_t *text, unsigned len);
void transport_receive(Transport *t, uint8_t byte);
// Call only when the hardware can accept the returned byte.
bool transport_transmit(Transport *t, uint64_t now, uint8_t *byte);
