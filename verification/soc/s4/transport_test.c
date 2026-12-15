#include "transport.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>

static unsigned drain(Transport *t, uint64_t now, uint8_t *p) {
    unsigned n = 0;
    uint8_t byte;
    while (transport_transmit(t, now, &byte)) {
        assert(n < WIRE_MAX);
        p[n++] = byte;
    }
    return n;
}

static void feed(Transport *t, const uint8_t *p, unsigned n) {
    while (n--) transport_receive(t, *p++);
}

int main(void) {
    Transport a = {0}, b = {0};
    uint8_t wire[WIRE_MAX], ack[WIRE_MAX], text[TEXT_MAX];
    // Independent CRC-32/ISO-HDLC vector for DATA(1,1,"Hi").
    const uint8_t golden[] = {0xc0,0x11,1,0,0,0,1,0,0,0,2,72,105,0x17,0x7b,0xdb,0xdd,0x84,0xc0};
    transport_reset(&a, 1);
    transport_reset(&b, 1);
    assert(!transport_send(&a, text, 0) && !transport_send(&a, text, TEXT_MAX+1));
    assert(transport_send(&a, (const uint8_t *)"Hi", 2));
    assert(!transport_send(&a, (const uint8_t *)"x", 1));
    unsigned n = drain(&a, 0, wire);
    assert(n == sizeof golden && !memcmp(wire, golden, n));
    for (unsigned i = 1; i < n-1; ++i) {
        for (unsigned bit = 1; bit <= 128; bit *= 2) {
            wire[i] ^= bit;
            feed(&b, wire, n);
            assert(!b.rx_len && !b.ack_due);
            wire[i] ^= bit;
        }
    }
    for (unsigned i = 0; i < RAW_MAX+1; ++i) transport_receive(&b, 0x11);
    feed(&b, wire, n);
    assert(b.rx_len == 2 && !memcmp(b.rx, "Hi", 2));
    unsigned m = drain(&b, 0, ack);
    assert(m && !drain(&a, a.deadline-1, wire));
    assert(drain(&a, a.deadline, wire) == n);
    feed(&b, wire, n);
    assert(b.rx_next == 2 && drain(&b, 0, ack) == m);
    feed(&a, ack, m);
    assert(!a.tx_len && a.tx_next == 2);

    // A full inbox withholds ACK. A duplicate ACK cannot retire a later send.
    memset(text, 0xdb, sizeof text);
    assert(transport_send(&a, text, TEXT_MAX));
    n = drain(&a, 1, wire);
    feed(&a, ack, m);
    feed(&b, wire, n);
    assert(a.tx_len && !b.ack_due && b.rx_len == 2);
    b.rx_len = 0;
    feed(&b, wire, n);
    assert(b.rx_len == TEXT_MAX && !memcmp(b.rx, text, TEXT_MAX));

    // Reset both endpoints to the new session, inject a complete old frame
    // and an old ACK for the same sequence, then cut 241 different prefixes.
    for (unsigned cut = 0; cut <= TEXT_MAX; ++cut) {
        transport_reset(&a, 0xdbc0u);
        transport_reset(&b, 0xdbc0u);
        feed(&b, golden, sizeof golden);
        assert(!b.rx_len && !b.ack_due);
        for (unsigned i = 0; i < TEXT_MAX; ++i) text[i] = i + cut;
        assert(transport_send(&a, text, TEXT_MAX));
        n = drain(&a, UINT64_MAX-12, wire);
        feed(&a, ack, m);
        assert(a.tx_len && !drain(&a, a.deadline-1, ack));
        feed(&b, wire, cut);
        feed(&b, wire, n);
        assert(b.rx_len == TEXT_MAX && !memcmp(b.rx, text, TEXT_MAX));
        b.rx_len = 0;
        feed(&b, wire, n);
        assert(!b.rx_len && b.ack_due == 1);
    }
    transport_reset(&a, 1);
    transport_reset(&b, 1);
    a.tx_next = b.rx_next = UINT32_MAX;
    assert(transport_send(&a, text, 1));
    n = drain(&a, 0, wire);
    feed(&b, wire, n);
    m = drain(&b, 0, ack);
    feed(&a, ack, m);
    assert(!a.tx_next && !a.tx_len && !transport_send(&a, text, 1));
    puts("PASS wire vector, corruption, retry, busy receiver, session, truncation and wrap");
}
