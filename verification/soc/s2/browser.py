"""Test the built single file, without external assets or an RTL server."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import zlib

out = Path('build/soc/s2')
frames = (out / 'frames.rgb565').read_bytes()
assert len(frames) == 153600 * 5
hashes = [f'{zlib.crc32(frames[i:i+153600]):08X}' for i in range(0, len(frames), 153600)]
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'),
                                args=['--enable-unsafe-swiftshader'])
    page = browser.new_page(viewport={'width': 1360, 'height': 840})
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.set_content((out / 'rv32-handset.html').read_text())
    crc = page.locator('#crc')
    expect(crc).to_have_text(hashes[0])
    stage = page.locator('#stage canvas')
    expect(stage).to_be_visible()
    page.screenshot(path=out / 'desktop.png')
    rect = stage.bounding_box()
    page.mouse.click(rect['x']+rect['width']*.5+rect['height']*.125, rect['y']+rect['height']*.83)
    expect(crc).to_have_text(hashes[1])
    page.mouse.move(rect['x']+100, rect['y']+200)
    page.mouse.down()
    page.mouse.move(rect['x']+280, rect['y']+210, steps=5)
    page.mouse.up()
    page.locator('#center').click()
    page.locator('#pause').click()
    page.keyboard.press('ArrowRight')
    expect(crc).to_have_text(hashes[1])
    expect(page.locator('#queue')).to_contain_text('2 / 16')
    page.locator('#pause').click()
    expect(crc).to_have_text(hashes[2])
    page.locator('#screen').click()
    expect(page.locator('#lcd')).to_be_visible()
    with page.expect_download() as download:
        page.locator('#save').click()
    assert download.value.path().read_bytes() == frames[307200:460800]
    page.keyboard.press('c')
    expect(crc).to_have_text(hashes[0])
    page.locator('#model').click()
    page.locator('#replay').click()
    for i, digest in enumerate(hashes):
        expect(page.locator('#frames')).to_have_text(str(i+1))
        expect(crc).to_have_text(digest)
    expect(page.locator('#status')).to_have_text('重播完成')
    page.locator('#fast').click()
    for width in [320, 390, 721, 900, 1280]:
        page.set_viewport_size({'width':width,'height':844})
        assert page.evaluate('document.body.scrollWidth <= innerWidth'), width
        if width == 390:
            page.locator('[data-code="1"]').click()
            expect(crc).to_have_text(hashes[1])
            page.screenshot(path=out / 'mobile.png', full_page=True)
    page.locator('#reset').click()
    expect(crc).to_have_text(hashes[0])
    assert not errors, errors
    print('PASS WebGL, device key, orbit, keyboard, pause, raw download, replay and responsive UI')
    browser.close()
