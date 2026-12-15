#include "transport.h"

enum { DATA = 0x11, ACK = 0x12, END = 0xc0, ESC = 0xdb, ESC_END = 0xdc, ESC_ESC = 0xdd };

static uint32_t crc32(const uint8_t *p, unsigned n) {
    uint32_t x = UINT32_MAX;
    while (n--) {
        x ^= *p++;
        for (unsigned i = 0; i < 8; ++i)
            x = (x >> 1) ^ ((0u - (x & 1)) & 0xedb88320u);
    }
    return ~x;
}

static void put32(uint8_t *p, uint32_t x) {
    for (unsigned i = 0; i < 4; ++i) p[i] = x >> (8*i);
}

static uint32_t get32(const uint8_t *p) {
    uint32_t x = 0;
    for (unsigned i = 0; i < 4; ++i) x |= (uint32_t)p[i] << (8*i);
    return x;
}

static void copy_bytes(uint8_t *dst, const uint8_t *src, unsigned n) {
    for (unsigned i = 0; i < n; ++i) dst[i] = src[i];
}

void transport_reset(Transport *t, uint32_t session) {
    t->session = session;
    t->tx_next = t->rx_next = 1;
    t->ack_due = t->tx_len = t->rx_len = 0;
    t->used = t->cursor = t->end = 0;
    t->escaped = t->discard = t->waiting = false;
}

bool transport_send(Transport *t, const uint8_t *text, unsigned len) {
    if (!t->session || !t->tx_next || t->tx_len || !len || len > TEXT_MAX) return false;
    copy_bytes(t->tx, text, len);
    t->tx_len = len;
    t->waiting = false;
    return true;
}

static void accept_frame(Transport *t) {
    const uint8_t *p = t->raw;
    if (!t->session || t->used < 14 || t->used != 14u + p[9]) return;
    if (get32(p+1) != t->session || crc32(p, t->used-4) != get32(p+t->used-4)) return;
    const uint32_t seq = get32(p+5);
    if (!seq) return;
    if (p[0] == ACK && !p[9] && seq == t->tx_next && t->tx_len && t->waiting) {
        t->tx_len = 0;
        t->waiting = false;
        ++t->tx_next;  // Never reuse a sequence after wrap in this session.
    }
    if (p[0] != DATA || !p[9]) return;
    if (seq == t->rx_next && !t->rx_len) {
        copy_bytes(t->rx, p+10, p[9]);
        t->rx_len = p[9];
        ++t->rx_next;
    }
    // A duplicate is safe to acknowledge, even if the application is busy.
    if (seq == t->rx_next-1) t->ack_due = seq;
}

void transport_receive(Transport *t, uint8_t byte) {
    if (byte == END) {
        if (!t->discard && !t->escaped) accept_frame(t);
        t->used = 0;
        t->discard = t->escaped = false;
        return;
    }
    if (t->discard) return;
    if (t->escaped) {
        t->escaped = false;
        if (byte == ESC_END) byte = END;
        else if (byte == ESC_ESC) byte = ESC;
        else { t->discard = true; return; }
    } else if (byte == ESC) {
        t->escaped = true;
        return;
    }
    if (t->used < RAW_MAX) t->raw[t->used++] = byte;
    else t->discard = true;
}

static void encode(Transport *t, bool ack) {
    uint8_t raw[RAW_MAX];
    unsigned n = ack ? 0 : t->tx_len;
    t->wire_seq = ack ? 0 : t->tx_next;
    raw[0] = ack ? ACK : DATA;
    put32(raw+1, t->session);
    put32(raw+5, ack ? t->ack_due : t->tx_next);
    raw[9] = n;
    copy_bytes(raw+10, t->tx, n);
    put32(raw+10+n, crc32(raw, 10+n));
    t->cursor = t->end = 0;
    t->wire[t->end++] = END;  // A cut frame cannot absorb the next retry.
    for (unsigned i = 0; i < 14+n; ++i) {
        uint8_t b = raw[i];
        if (b == END || b == ESC) {
            t->wire[t->end++] = ESC;
            b = b == END ? ESC_END : ESC_ESC;
        }
        t->wire[t->end++] = b;
    }
    t->wire[t->end++] = END;
}

bool transport_transmit(Transport *t, uint64_t now, uint8_t *byte) {
    if (t->cursor == t->end) {
        if (t->ack_due) {
            encode(t, true);
            t->ack_due = 0;
        } else {
            if (!t->tx_len || (t->waiting && (int64_t)(now-t->deadline) < 0)) return false;
            encode(t, false);
        }
    }
    *byte = t->wire[t->cursor++];
    if (t->cursor == t->end && t->tx_len &&
        t->wire_seq == t->tx_next) {
        t->waiting = true;
        t->deadline = now + 100000u + 2000u*t->tx_len;
    }
    return true;
}
