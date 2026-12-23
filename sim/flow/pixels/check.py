"""Offline browser checks on the bundled pixel inspector."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

page = Path(__file__).resolve().parents[3]/'build/soc/pixels/rv32-pixels.html'
with sync_playwright() as engine:
    browser = engine.chromium.launch(executable_path=shutil.which('chromium'))
    p = browser.new_page(offline=True)
    errors = []
    p.on('pageerror', lambda exc: errors.append(str(exc)))
    p.set_content(page.read_text())
    p.wait_for_selector('#viewer', timeout=5000)
    for width in (320, 375, 768, 901, 1080, 1360):
        p.set_viewport_size(dict(width=width, height=900))
        p.evaluate("""() => {
          const click = (sel,i=0) => document.querySelectorAll(sel)[i].click()
          for(const [k,word] of ['010EA023','00F51023','00F61023'].entries()){
            click('.sample',k)
            if(!document.getElementById('art').textContent.includes(word)) throw Error('word')
            let t=0
            for(let s=0;s<7;s++){
              click('.step',s)
              const now=Number(document.getElementById('time').textContent.replace(/[^0-9]/g,''))
              if(now<=t) throw Error('clock')
              t=now
              if(document.documentElement.scrollWidth>innerWidth) throw Error('overflow')
              for(const e of document.querySelectorAll('.fields div,.sample,.step,.fact,.lanes>div'))
                if(e.scrollWidth>e.clientWidth+1) throw Error([innerWidth,k,s,e.textContent].join(' '))
            }
          }
        }""")
    p.locator('.sample').first.click()
    p.locator('#lcd').focus()
    p.keyboard.press('ArrowRight')
    p.locator('.step').nth(2).click()
    assert '0x80118B06' in p.locator('#facts').inner_text()
    p.locator('.step').nth(5).click()
    assert '高 16' in p.locator('#art').inner_text()
    p.locator('#lcd').click(position=dict(x=0.5, y=0.5))
    assert p.locator('#coord').inner_text() == '(0, 0)'
    p.locator('.sample').nth(1).click()
    original = p.locator('#lcd').evaluate('e=>e.toDataURL()')
    p.locator('#isolate').click()
    assert original != p.locator('#lcd').evaluate('e=>e.toDataURL()')
    p.locator('.step').nth(3).click()
    assert 'WSTRB 1100' in p.locator('#art').inner_text()
    p.locator('#replay').click()
    p.wait_for_function("document.querySelector('#replay').textContent.includes('LCD')", timeout=7000)
    p.wait_for_function("!document.querySelector('#target').hidden", timeout=5000)
    assert original == p.locator('#lcd').evaluate('e=>e.toDataURL()')
    p.locator('#play').click()
    p.wait_for_function("document.querySelector('#layer').textContent.startsWith('05')", timeout=5000)
    p.locator('#play').click()
    assert '5137A223' in p.locator('#art').inner_text()
    assert not errors, errors
    browser.close()
    print('PASS seven stages, three stores, six widths, pixel selection, scope and playback')
