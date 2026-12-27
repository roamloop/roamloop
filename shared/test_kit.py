"""Checks on fabricated source trees. No network, no project files modified."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import kit


class KitTests(unittest.TestCase):
    def test_index(self):
        url = 'https://roamloop.github.io/collection.json'
        body = f'# RoamLoop\n\n> Test\n\nOffline\n\n## Sources\n\n- [Index]({url})'
        self.assertEqual(kit.index_urls(body.encode()), [url])
        for damaged in [body + ' trailing text', body.replace('> ', ''), body + '\n## Empty',
                        body.replace('## Sources', ''), body + '\n' + body.splitlines()[-1],
                        body.replace('github.io/', 'github.io.invalid/'), '', '# RoamLoop\n> Test\nx']:
            with self.subTest(sample=damaged), self.assertRaises(ValueError):
                kit.index_urls(damaged.encode())

    def test_names(self):
        for name in ['.ops/records.json','projects/../other.py','bridge/dist/private.md',
                     'projects/.env','README.md\n','shared/a.sql','bridge/link\\a.js',
                     '.github/workflows/push.yml','shared/keys.pem']:
            with self.assertRaises(ValueError):
                kit.check_name(name)
        kit.check_name('shared/manual_retest.py')
        kit.check_name('.github/workflows/verify.yml.example')

    def test_archive(self):
        one = {'README.md': b'First', kit.BIN: b'Hello'}
        two = {**one,'README.md': b'Other'}
        blob = kit.archive(one)
        self.assertEqual(blob,kit.archive(dict(reversed(list(one.items())))))
        self.assertIn('sha256', kit.check_archive(blob,one))
        for invalid in [two,{**one,'shared/extra.py':b'new'}]:
            with self.assertRaises(ValueError):
                kit.check_archive(blob,invalid)

    def test_private_and_encoded(self):
        with TemporaryDirectory() as folder:
            rules = Path(folder)/'private'
            rules.write_text('former-identity\n')
            for text in ['former%2Didentity','forMer-IdEntity','former-iden\\u0074ity',
                         'sk-'+'z'*32, 'x'+'@unexpected.invalid', '/Us'+'ers/sample-directory']:
                with self.assertRaises(ValueError):
                    kit.SourceScan(rules).verify({'README.md':text.encode(), kit.REVIEW:b'{}'})

    def test_detect_more_even_in_a_reviewed_file(self):
        with TemporaryDirectory() as folder:
            rules = Path(folder)/'private'
            rules.write_text('former-identity')
            line = ('credential = ' + 'sk-'+'m'*31).encode()
            first = {'shared/example.py':line}
            hits = kit.SourceScan(rules).inspect_files(first)
            self.assertTrue(hits)
            accepted = json.dumps(hits).encode()
            kit.SourceScan(rules).verify({**first,kit.REVIEW:accepted})
            with self.assertRaises(ValueError):
                kit.SourceScan(rules).verify({'shared/example.py':line+b'\n'+line,kit.REVIEW:accepted})

    def test_detached_check_still_rejects_generic_secrets(self):
        scan = kit.SourceScan(None)
        with self.assertRaises(ValueError):
            scan.verify({'README.md': ('sk-'+'y'*29).encode(), kit.REVIEW: b'{}'})
        self.assertEqual(kit.SourceScan(None).verify({kit.REVIEW:b'{}'}), 0)

    def test_link_in_parent(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'shared').mkdir()
            (root/'shared/ok.py').write_bytes(b'x')
            (root/'bridge').symlink_to(root/'shared', target_is_directory=True)
            with self.assertRaises(ValueError):
                kit.checked_read(root,'bridge/ok.py')


if __name__ == '__main__':
    unittest.main()
