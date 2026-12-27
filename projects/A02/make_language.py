"""Rebuild the English source entry with the same translator used by the collection."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / 'shared'))
from locale_sets.A02 import apply


def build():
    assets = {name: (ROOT / name).read_bytes() for name in ['board.js', 'index.html', 'tasks.json']}
    apply(assets)
    return {name: assets[name] for name in ['en.html', 'en-board.js', 'locale.css']}


if __name__ == '__main__':
    for filename, content in build().items():
        (ROOT / filename).write_bytes(content)
