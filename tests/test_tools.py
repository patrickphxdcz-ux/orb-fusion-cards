"""Offline checks using only published card data. No PM3 or serial connection."""
import importlib.util
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'


class TestTools(unittest.TestCase):
    def test_editor_samples(self):
        html = (TOOLS / 'orb-editor.html').read_text(encoding='utf8')
        samples = json.loads(re.search(r'^const samples=(.+)$', html, re.M)[1])
        self.assertEqual(len(samples), len({s['uid'] for s in samples}))
        self.assertTrue(samples)
        for sample in samples:
            path = ROOT / 'data' / 'verified' / (sample['uid'] + '.json')
            card = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(card['name'], sample['name'])
            pages = ''.join(card['pages'][f'{n:02X}'] for n in range(45))
            self.assertEqual(bytes.fromhex(pages), bytes.fromhex(sample['hex']))

    def test_pm3_roundtrip(self):
        spec = importlib.util.spec_from_file_location('orb_server', TOOLS / 'pm3-web' / 'server.py')
        server = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'winreg': unittest.mock.Mock()}):
            spec.loader.exec_module(server)
        raw = bytes(range(180))
        dump = server.dump(raw)
        self.assertEqual(len(dump), 236)
        self.assertEqual(dump[11], 44)
        self.assertEqual(dump[56:], raw)
        lines = ['Loaded 236 bytes'] + [
            f'{p}/0x{p:02X} | {raw[p*4:p*4+4].hex(" ").upper()} |' for p in range(45)]
        self.assertTrue(server.verified(lines, raw))
        self.assertFalse(server.verified(lines[:-1], raw))
        self.assertFalse(server.verified(lines, bytes(180)))
        self.assertFalse(server.verified(lines + ['[!!] failed to set FPGA mode'], raw))
        server.log('0 | 12 | Rdr | 30 04 26 EE | ok | READBLOCK(4)')
        server.log('13 | 25 | Tag | 42 41 4E 44 | ok |')
        self.assertEqual([f[2] for f in server.state['frames']], ['Rdr', 'Tag'])
