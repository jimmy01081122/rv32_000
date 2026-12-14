"""Exercise the real HTTP/Verilator path. Allow several minutes on slower hosts."""
from playwright.sync_api import sync_playwright, expect
from pathlib import Path
import os
import zlib

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'),
                                args=['--enable-unsafe-swiftshader'])
    page = browser.new_page()
    page.goto('http://127.0.0.1:3185/')
    page.locator('#live').click()
    page.locator('#pause').click()
    page.keyboard.press('ArrowRight')
    expect(page.locator('#status')).to_have_text('已暫停')
    page.locator('#pause').click()
    with Path('build/soc/s2/frames.rgb565').open('rb') as source:
        for i in range(2):
            crc = f'{zlib.crc32(source.read(153600)):08X}'
            expect(page.locator('#frames')).to_have_text(str(i+1), timeout=360000)
            expect(page.locator('#crc')).to_have_text(crc)
            print('PASS streamed frame',i,crc,flush=True)
    page.locator('#fast').click()
    expect(page.locator('#frames')).to_have_text('1')
    browser.close()
