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
    # Inspect the same recorded store in the map and the CPU view.
    assert p.locator('#plane .block').count() == 10
    p.locator('[data-block="cpu"]').click()
    assert p.locator('#plane .block').count() == 12
    p.locator('[data-block="rat"]').click()
    assert 'P37' in p.locator('#mapSummary').inner_text()
    p.locator('#openUnit').click()
    body = p.locator('#unitBody')
    for value in ('P15', 'P37', 'P31', 'P9', '0x80118B04', '0xFC8AFC8A'):
        assert value in body.inner_text()
    p.locator('#back').click()
    assert '待發射' in body.inner_text() and '0x80118B04' not in body.inner_text()
    p.locator('#mapTab').click()
    p.locator('#eventSeek').focus()
    p.keyboard.press('Home')
    p.locator('#bigger').click()
    assert p.locator('#fit').inner_text() == '125%'
    p.locator('#fit').click()
    p.locator('#mapNext').click()
    p.locator('#inspect').click()
    assert p.locator('#cpuTime').inner_text() == 'C 849,278'
    p.locator('#mapTab').click()
    assert p.locator('#eventSeek').input_value() == '1'
    p.locator('#mapPlay').click()
    p.wait_for_function("document.querySelector('#eventSeek').value === '2'", timeout=5000)
    p.locator('#mapPlay').click()
    p.locator('#eventSeek').focus()
    p.keyboard.press('End')
    assert '0xFC8A' in p.locator('#mapSummary').inner_text()
    assert p.locator('#plane .signal').count() == 1
    p.locator('#inspect').click()
    assert '0xFC8A' in p.locator('#art').inner_text()
    p.locator('#coreTab').click()
    # CPU events share the pixel selection with the previous seven-step view.
    p.locator('#cpuSteps button').nth(2).click()
    assert 'P37' in p.locator('#signals').inner_text()
    assert 'P9' in p.locator('#signals').inner_text()
    p.locator('#cpuSteps button').nth(4).click()
    assert p.locator('#cpuTime').inner_text() == 'C 849,281'
    assert p.locator('#slots button').count() == 11
    assert '0xF807' in p.locator('#headInfo').inner_text()
    p.locator('#slots button').first.click()
    assert p.locator('#cpuTime').inner_text() == 'C 849,285'
    p.locator('#ahead').click()
    assert '0xF818' in p.locator('#headInfo').inner_text()
    p.locator('#cycle').focus()
    p.keyboard.press('End')
    assert p.locator('#cpuTime').inner_text() == 'C 849,309'
    assert '0xF8A1' in p.locator('#headInfo').inner_text()
    p.locator('#ahead').click()
    assert '5137A223' in p.locator('#art').inner_text()
    p.locator('#coreTab').click()
    p.locator('#runCpu').click()
    p.wait_for_function("document.querySelector('#cycle').value === '1'", timeout=3000)
    p.locator('#runCpu').click()
    p.locator('.sample').last.click()
    assert '未命中' in p.locator('#reason').inner_text()
    assert p.locator('#cycle').get_attribute('max') == '21'
    p.locator('#unitTab').click()
    p.locator('#iqPanel').click()
    p.locator('#waitCase').click()
    assert p.locator('#coord').inner_text() == '(73, 253)'
    assert p.locator('#unitStamp').inner_text() == '等候發射'
    assert '派發至發射 4 拍' in body.inner_text()
    assert p.locator('#slots button').count() == 16
    for _ in range(3):
        p.locator('#ahead').click()
    assert p.locator('#unitStamp').inner_text() == '本拍發射'
    p.locator('#aguPanel').click()
    assert '0x40000000 + 1284 = 0x40000504' in body.inner_text()
    for k, mask in enumerate(('1111', '1100', '0011')):
        p.locator('.sample').nth(k).click()
        assert '位址核對相符' in body.inner_text() and 'WSTRB' not in body.inner_text()
        p.locator('#cpuSteps button').nth(5).click()
        assert 'WSTRB ' + mask in body.inner_text()
    p.locator('#aluPanel').click()
    assert p.locator('#cycle').is_hidden()
    p.locator('#carryExample').click()
    assert p.locator('#aluResult strong').inner_text() == '0x00000010'
    assert p.locator('.sliceCell code').nth(2).inner_text() == '1'
    p.locator('#aluOp').select_option('SUB')
    assert p.locator('#aluResult strong').inner_text() == '0x0000000E'
    p.locator('#aluA').fill('invalid')
    assert p.locator('#aluA').get_attribute('aria-invalid') == 'true'
    assert not p.locator('#aluResult').inner_text()
    p.locator('#loadValues').click()
    assert p.locator('#aluA').get_attribute('aria-invalid') == 'false'
    for width in (320, 375, 768, 901, 1080, 1360):
        p.set_viewport_size(dict(width=width, height=900))
        p.evaluate("""() => {
          const click = (sel,i=0) => document.querySelectorAll(sel)[i].click()
          click('#mapTab')
          for(let k=0;k<4;k++){
            click('.sample',k)
            click('#inside')
            const seek=document.getElementById('eventSeek')
            for(let i=0;i<=Number(seek.max);i++){
              seek.value=i
              seek.dispatchEvent(new Event('input'))
              if(document.documentElement.scrollWidth>innerWidth) throw Error('map overflow')
              if(!document.querySelector('#plane .hot')) throw Error('no active node')
              if(document.querySelector('#mapSummary').innerText.includes('undefined')) throw Error('readout')
              for(const e of document.querySelectorAll('#plane .block'))
                if(e.scrollWidth>e.clientWidth+1 || e.scrollHeight>e.clientHeight+1)
                  throw Error([innerWidth,'block',e.innerText].join(' '))
            }
          }
          click('#unitTab')
          for(const tab of ['rat','iq','agu','alu']){
            click('#'+tab+'Panel')
            if(tab==='iq') click('#waitCase')
            if(tab==='agu') click('#cpuSteps button',5)
            if(document.documentElement.scrollWidth>innerWidth) throw Error(tab+' overflow')
            for(const e of document.querySelectorAll('#units code,#unitTabs button'))
              if(e.scrollWidth>e.clientWidth+1 && e.clientWidth)
                throw Error([innerWidth,tab,e.textContent].join(' '))
          }
          click('#coreTab')
          for(let k=0;k<5;k++){
            if(k<4) click('.sample',k)
            else {
              const c=document.getElementById('lcd'),r=c.getBoundingClientRect()
              c.dispatchEvent(new MouseEvent('click',{clientX:r.right-.01,clientY:r.bottom-.01}))
            }
            const range=document.querySelector('#cycle')
            const length=Number(range.max)
            if(length!==[32,11,10,21,54][k]) throw Error('wrong lifetime')
            for(let i=0;i<=length;i++){
              range.value=i
              range.dispatchEvent(new Event('input'))
              if(document.documentElement.scrollWidth>innerWidth) throw Error('CPU overflow')
              if(document.querySelectorAll('#cpuSteps [aria-current=true]').length!==1)
                throw Error('stage')
              for(const e of document.querySelectorAll('#slots button,.sample,.cpuStep,#signals .fact'))
                if(e.scrollWidth>e.clientWidth+1) throw Error([innerWidth,k,i,e.textContent].join(' '))
            }
          }
          click('#displayTab')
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
    print('PASS SoC map, components, CPU cycle navigation, ROB, seven stages, three stores, six widths, pixel selection, scope and playback')
