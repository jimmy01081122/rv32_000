"""Bundle the verified first frame for offline use."""
from base64 import b64encode
from pathlib import Path

src = Path(__file__).resolve().parent
out = src.parents[2]/'build/soc/pixels'
out.mkdir(parents=True, exist_ok=True)
payload = b64encode((src/'frame.json.gz').read_bytes()).decode('ascii')
page = (src/'index.html').read_text().replace('__RECORD__', payload)
app = '\n'.join((src/name).read_text() for name in ('view.js', 'cpu.js', 'arch.js', 'units.js'))
page = page.replace('/*__VIEW__*/', app)
(out/'rv32-pixels.html').write_text(page)
