import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cards


class TestCards(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.record = json.loads(next((cards.ROOT/'data'/'verified').glob('*.json')).read_text(encoding='utf8'))
        root = patch.object(cards, 'ROOT', self.root)
        root.start()
        self.addCleanup(root.stop)
        for g in cards.GROUPS:
            (self.root/'data'/g).mkdir(parents=True)
        self.pages = self.record['pages']
        self.uid = self.record['uid']
        self.raw = bytes.fromhex(' '.join(self.pages[k] for k in sorted(self.pages)))

    def send(self, path):
        args = SimpleNamespace(path=path, name=self.record['name'], edition='未知',
                               source='other', issue=1, after_write=[])
        cards.submit(args, cards.catalogue())

    def test_full_not_indexed_until_review(self):
        f = self.root/'card.bin'
        f.write_bytes(self.raw)
        self.send(f)
        g = cards.catalogue()
        self.assertEqual(g['unverified'][self.uid]['pages'], self.pages)
        self.assertNotIn(self.uid, cards.index(g))
        with self.assertRaises(ValueError):
            self.send(f)
        cards.promote(self.uid, g)
        self.assertIn(self.uid, cards.index(cards.catalogue()))
        self.assertFalse(cards.catalogue()['unverified'])
        with self.assertRaises(ValueError):
            self.send(f)

    def test_partial_and_mobile(self):
        f = self.root/'input.txt'
        f.write_text('\n'.join('[ {} ] Addr. {} : DATA'.format(self.pages[k].replace(' ', ':'), k)
                               for k in sorted(self.pages)[:11]), encoding='utf8')
        self.send(f)
        cards.promote(self.uid, cards.catalogue())
        g = cards.catalogue()
        self.assertFalse(g['verified'])
        self.assertEqual(len(g['partial'][self.uid]['pages']), 11)

    def test_reads_overlap_and_conflict(self):
        def block(i):
            return '> 发送字节: 30:%02X\n> 结果: %s\n' % (i, ':'.join(
                '%02X' % x for x in self.raw[4*i:4*i+16]))
        text = ''.join(block(i) for i in list(range(0, 44, 4))+[41])
        self.assertEqual(cards.parse_pages(text), self.pages)
        with self.assertRaises(ValueError):
            cards.parse_pages(text+'00  FF FF FF FF')

    def test_validation(self):
        for page, value in [('00', '00 00 00 00'), ('04', '00 00 00 00'),
                            ('0A', 'AA'), ('2B', '01 02 03 04'), ('2D', '00 00 00 00')]:
            record = dict(self.record, pages={**self.pages, page: value})
            with self.assertRaises(ValueError):
                cards.validate(record, 'unverified')
        with self.assertRaises(ValueError):
            cards.validate(dict(self.record, status='verified'), 'unverified')
        with self.assertRaises(ValueError):
            cards.unique([('00', 'a'), ('00', 'a')])

    def test_duplicate_across_directories(self):
        for directory in ['verified', 'unverified']:
            path = self.root/'data'/directory/(self.uid+'.json')
            path.write_text(json.dumps(self.record), encoding='utf8')
        with self.assertRaises(ValueError):
            cards.catalogue()
