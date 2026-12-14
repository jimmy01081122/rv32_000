// All visible LCD content, including artwork, is drawn on RV32.
#include "s1.h"
typedef unsigned int u32;
typedef unsigned short u16;
#define IO(a) (*(volatile u32 *)(a))
#define RGB(c) ((((c) >> 8) & 0xf800) | (((c) >> 5) & 0x7e0) | (((c) >> 3) & 31))
enum { W = 240, H = 320, SKY = RGB(0x10233b), INK = RGB(0xf6f4de),
       MINT = RGB(0x79ead1), SUN = RGB(0xff9356) };

static void box(u16 *fb, int x, int y, int w, int h, u16 color) {
    u32 pair = color | ((u32)color << 16);
    for (int j = 0; j < h; j++) {
        u16 *p = fb + (y + j) * W + x;
        int n = w;
        if (x & 1) { *p++ = color; n--; }
        while (n >= 2) { *(u32 *)p = pair; p += 2; n -= 2; }
        if (n) *p = color;
    }
}

// Five bits per row, MSB on the left. The alphabet follows the banner text.
static const unsigned char font[][7] = {
    {14,17,19,21,25,17,14}, {4,12,4,4,4,4,14}, {14,17,1,6,8,16,31},
    {30,1,1,14,1,1,30}, {2,6,10,18,31,2,2}, {31,16,16,30,1,1,30},
    {14,16,16,30,17,17,14}, {31,1,2,4,8,8,8}, {14,17,17,14,17,17,14},
    {14,17,17,15,1,1,14},
    {14,17,16,16,16,17,14}, {14,17,17,17,17,17,14}, {17,17,17,17,17,17,14},
    {17,25,25,21,19,19,17}, {31,4,4,4,4,4,4}, {31,16,16,30,16,16,31},
    {30,17,17,30,20,18,17}
};
static void glyph(u16 *fb, int x, int y, int symbol, int scale, u16 color) {
    for (int row = 0; row < 7; row++)
        for (int col = 0; col < 5; col++)
            if (font[symbol][row] & (16 >> col))
                box(fb, x + col * scale, y + row * scale, scale, scale, color);
}

static int distance(int a) { return a < 0 ? -a : a; }
static void landscape(u16 *fb) {
    box(fb, 0, 0, W, H, SKY);
    for (int i = 0; i < 7; i++) glyph(fb, 73 + i*14, 27, 10+i, 2, MINT);
    for (int i = 0; i < 4; i++) box(fb, 16 + 5*i, 37 - 3*i, 3, 4 + 3*i, MINT);
    box(fb, 201, 28, 21, 12, INK); // battery outline
    box(fb, 203, 30, 17, 8, SKY);
    box(fb, 205, 32, 12, 4, MINT);
    box(fb, 222, 31, 2, 6, INK);
    for (int i = 0; i < 36; i++) {
        int x = (i * 137 + 11) % 232 + 3;
        int y = (i * 31 + 9) % 61 + 152;
        box(fb, x, y, 2, 2, RGB(0x577795));
        if ((i & 7) == 0) {
            box(fb, x-2, y, 6, 2, INK);
            box(fb, x, y-2, 2, 6, INK);
        }
    }
    for (int i = -14; i <= 14; i++) {
        int r = 1;
        while (r*r + i*i < 196) r++;
        box(fb, 162 - 2*r, 210 + 2*i, 4*r, 2, i < -3 ? RGB(0xffcf79) : SUN);
    }
    // Three ridgelines, a lake and its ripples, quantized to a 2px grid.
    for (int x = 0; x < 120; x++) {
        int a = distance(x - 27), b = distance(x - 97);
        int y = 95 + (a < b ? a : b) + ((x*9 >> 3) & 3);
        if (y < 124) box(fb, x*2, y*2, 2, 248 - y*2, RGB(0x486588));
        if (y < 104) box(fb, x*2, y*2, 2, 6 + (x%4)*2, RGB(0x9db7c2));
        y = 108 + distance(x - 54) / 2 + x%3;
        if (y < 124) box(fb, x*2, y*2, 2, 248 - y*2, RGB(0x33868b));
        y = 106 + (x < 60 ? x : 119-x) / 2 + x%2;
        if (y < 124) box(fb, x*2, y*2, 2, 248 - y*2, RGB(0x185365));
    }
    box(fb, 0, 248, W, 72, RGB(0x236079));
    for (int i = 0; i < 22; i++) {
        box(fb, (i*73)%200, 250 + i*3, 28 - i, 1, RGB(0x438899));
        box(fb, 133 + (i*17)%27, 248 + i*3, 36-i, 2, i<10 ? SUN : RGB(0xd47c60));
    }
    for (int i = 0; i < 16; i++) {
        int x = i < 8 ? 11 + i*10 : 229 - (i-8)*10;
        int h = 34 - (i%8)*4 + (i*13)%21;
        int y = 262 - h + (i%8)*3;
        box(fb,x-2,y,4,320-y,SKY);
        for (int j = 0; j < 24; j++) {
            int r = 1 + (j%8) + j/8;
            box(fb,x-r,y+2*j,2*r,2,SKY);
        }
    }
}

static void paint(int page, int count, int initialize) {
    u16 *fb = (u16 *)(S1_FRAME_BASE + page * W * H * 2);
    if (initialize) landscape(fb);
    box(fb, 16, 55, 208, 88, SKY);
    for (int i = 2; i >= 0; i--) {
        glyph(fb, 21 + i*72, 60, count%10, 11, i == 2 ? MINT : INK);
        count /= 10;
    }
    IO(S1_DISPLAY_SUBMIT) = page;
}
int main(void) {
    int count = 0, page = 0, first = 1;
    paint(0, 0, 1);
    for (;;) {
        u32 e = IO(S1_INPUT_HEAD);
        if (!(e >> 31)) continue;
        IO(S1_INPUT_ACK) = 1;
        if ((e >> 28) != 9) continue;
        switch (e & 255) {
            case 1: count = count == 999 ? 0 : count + 1; break;
            case 2: count = count == 0 ? 999 : count - 1; break;
            case 3: count = 0; break;
            default: continue;
        }
        while (IO(S1_DISPLAY_STATUS) & 4) {}
        page ^= 1;
        paint(page, count, first);
        first = 0;
    }
}
