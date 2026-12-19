"""Exercise the standalone replay with local Chromium and Playwright."""
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright

page_path = Path(__file__).resolve().parents[2]/'build/soc/flow/rv32-trace.html'
with sync_playwright() as engine:
    browser = engine.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page(offline=True)
    errors = []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.set_content(page_path.read_text())
    for width in (320, 375, 768, 960, 1081, 1360):
        page.set_viewport_size({'width': width, 'height': 900})
        page.evaluate("""() => {
          const click = (sel,i=0) => document.querySelectorAll(sel)[i].click()
          const read = sel => document.querySelector(sel)?.textContent
          for(const [i,byte] of ['E4','BD','A0'].entries()) {
            click('#bytes button',i)
            for(const [m,count] of [20,9,9].entries()) {
              click('.tabs button',m)
              for(let k=0;k<count;k++){
                click('.node',k)
                const check = (ok,name) => {
                  if(!ok) throw Error([innerWidth,byte,m,k,name].join(' '))
                }
                check(document.querySelectorAll('.node').length===count,'count')
                check(document.querySelectorAll('.node[aria-current=true]').length===1 &&
                      +document.querySelector('.node[aria-current=true]').dataset.id===k,'selection')
                check(read('#step').endsWith('/ '+count),'progress')
                check(read('.meter')?.startsWith(!m && k<3?'HOST':'C '),'clock')
                check(read('mark')===(!m && k>=17?undefined:byte),'packet')
                if(m) {
                  check(read('.snippet').includes(m===1?'0x800003D4':'0x800002E8'),'PC')
                  check(document.querySelectorAll('.fifo span').length===16,'slots')
                  if(k===5) check(read('.fifo .selected')===byte,'FIFO')
                } else if(k===19) check(read('#facts').includes('158.82'),'duration')
                check(document.documentElement.scrollWidth<=innerWidth,'width')
                for(const e of document.querySelectorAll('.bits>div,.sub,.snippet,.lane,.tabs,.fifo'))
                  check(e.scrollWidth<=e.clientWidth+1 || !e.clientWidth,e.className)
              }
            }
          }
        }""")
    page.locator('.tabs button').first.click()
    page.locator('.node').nth(10).click()
    page.locator('.outline').click()
    assert page.locator('.bits').is_visible()
    page.keyboard.press('ArrowRight')
    assert page.locator('#seek').input_value() == '1'
    page.locator('.outline').click()
    assert page.locator('#seek').input_value() == '10'
    page.locator('#play').click()
    page.wait_for_function("document.querySelector('#seek').value === '11'", timeout=5000)
    page.locator('#play').click()
    assert not page.locator('body.playing').count()
    assert not errors, errors
    browser.close()
    print('PASS 3 bytes × 38 steps × 6 widths, navigation, playback')
