"""Render a portable replay from a validated recording, with no network assets."""
import argparse
import json
from pathlib import Path

src = Path(__file__).resolve().parent
out = src.parents[1]/'build/soc/flow'
parser = argparse.ArgumentParser()
parser.add_argument('trace', type=Path, nargs='?', default=src/'trace.json')
args = parser.parse_args()
data = json.dumps(json.loads(args.trace.read_text()), ensure_ascii=False, separators=(',', ':'))
page = (src/'index.html').read_text().replace('__TRACE_JSON__', data.replace('<', r'\u003c'))
page = page.replace('/*__APP__*/', (src/'view.js').read_text())
out.mkdir(parents=True, exist_ok=True)
(out/'rv32-trace.html').write_text(page)
