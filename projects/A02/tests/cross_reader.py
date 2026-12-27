"""Exercise the bilingual report offline. Pass --root to check a detached build."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parents[1]


def run(browser, root, tmp):
    errors = []
    ctx = browser.new_context(offline=True, accept_downloads=True)
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: errors.append('unexpected external traffic')
            if r.url.startswith(('http:', 'https:')) else None)
    page.set_default_timeout(4000)
    loc = page.locator

    def fits():
        for w in (320, 375, 390, 720, 1024, 1440):
            page.set_viewport_size({'width': w, 'height': 880})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), w

    def check_language():
        swap = loc('#language, #standalone-language a[lang], #collection-rail a[lang]')
        before = loc('html').get_attribute('lang')
        with page.expect_navigation(wait_until='load'):
            swap.click()
        assert loc('html').get_attribute('lang') != before

    for lang in ('index', 'en'):
        page.goto((root / (lang + '.html')).as_uri())
        assert not errors, errors
        assert loc('#conditions button').count() == 5
        assert loc('#conditions [value=gpt]').get_attribute('aria-pressed') == 'true'
        for pair in ('sonnet', 'gpt'):
            loc(f'#conditions [value={pair}]').click()
            for split, n in (('main', 12), ('holdout', 6)):
                loc('#subset').select_option(split)
                assert loc('#task option').count() == n
                loc('#cohort').select_option('original')
                assert loc('#points .point').count() == 2
                assert loc('#gains .gain').count() == 2
                assert loc('#rawCounts tbody tr').count() == 12
                assert loc('#bars .row').count() == 6
                assert loc('#bars .bar b').count() == (36 if split == 'main' else 13)*6
                original=[int(x.split('/')[0])for x in loc('#bars .row strong').all_text_contents()]
                expected4={'gpt':{'main':[21,27,20,34,36,36],'holdout':[13]*6},
                           'sonnet':{'main':[6,17,21,12,16,16],'holdout':[7,9,11,11,9,10]}}
                assert original == expected4[pair][split]
                loc('#cohort').select_option('six')
                assert loc('#points .point').count() == 3
                assert loc('#plot .dot').count() == 3
                assert loc('#gains .gain').count() == 3
                for metric in ('gain','bare','full','short'):
                    loc('#metric').select_option(metric)
                    assert loc('#plot .isolated').count() == int(pair=='sonnet')
                    assert loc('#plot .trace').get_attribute('d').count('L')==(1 if pair=='sonnet' else 2)
                    loc('#points button[value=third]').click()
                    assert loc('#version').input_value()=='third'
                    assert loc('#plot g[data-v=third]').get_attribute('class').endswith('selected')
                    assert ('Astra' if pair=='gpt' else 'Opus') in loc('#caseNote').inner_text()
                    assert loc('#points .reference').count() == int(pair=='sonnet')
                assert loc('#mask').is_hidden()
                assert loc('#bars .row').count() == 9
                blocks = page.evaluate('i => window.A02_COHORT.pairs[i[0]][i[1]].common_blocks',[pair, split])
                assert loc('#bars .bar b').count() == blocks * 9
                loc('#coverage').evaluate('el => el.open = true')
                assert loc('#rawCounts tbody tr').count() == 18
                for line in loc('#rawCounts tbody tr').all():
                    _, _, score, missing, excluded, common = line.locator('td').all_text_contents()
                    received = int(score.split('/')[1])
                    assert received + int(missing) == n * 3
                    assert received - int(excluded) == int(common) == blocks
                loc('#method').evaluate('el => el.open = true')
                loc('#resources').evaluate('el => el.open = true')
                assert 'third_party_compatible' in loc('#design').inner_text()
                assert 'max_tokens 128' in loc('#design').inner_text()
                assert loc('#fees tbody tr').count() == 9
                fits()
                assert loc('#explain button').count()==2
                loc('#explain button').last.click()
                assert loc('#version').input_value()=='third'
                if split=='main' and pair=='sonnet':
                    assert loc('#task').input_value()=='D12'
                    assert '2,4' in loc('#truth').inner_text()
                loc('#explain button').first.focus()
                page.keyboard.press('Enter')
                assert page.evaluate('document.activeElement.id') == 'tasktitle'
                if loc('#misses button').count():
                    loc('#misses button').click()
                with page.expect_download() as event:
                    loc('#download').click()
                dst = tmp / f'{pair}-{split}-{lang}.json'
                event.value.save_as(dst)
                report = json.loads(dst.read_text(encoding='utf8'))
                assert report['source'] == 'third_party_compatible'
                rows = report['records']
                assert len(rows) == blocks * 9
                assert len({r['model_returned'] for r in rows}) == 3
                assert all('cached_tokens' in r and not r['settings']['seed_sent'] for r in rows)
                assert all(r['endpoint_ref'] == 'A02-2026-12-26' for r in rows)
                expected = [sum(r['passed'] for r in rows if r['version'] == version and r['arm'] == arm)
                            for version in ('old', 'new', 'third') for arm in ('bare', 'full', 'short')]
                actual = [int(s.split('/')[0]) for s in loc('#bars .row strong').all_text_contents()]
                assert actual == expected
                loc('#task').select_option('H05' if split == 'holdout' else 'D08')
                loc('#version').select_option('third')
                loc('#seeds button').last.click()
                old_text = loc('#out pre').all_text_contents()
                check_language()
                assert loc('#task').input_value() == ('H05' if split == 'holdout' else 'D08')
                assert loc('#version').input_value() == 'third'
                assert loc('#metric').input_value()=='short'
                assert loc('#seeds button').last.get_attribute('aria-pressed') == 'true'
                assert loc('#out pre').all_text_contents() == old_text
                assert loc(f'#conditions [value={pair}]').get_attribute('aria-pressed') == 'true'
                check_language()
        loc('#upload').set_input_files(dst)
        loc('#restore').wait_for()
        assert loc('#gains .gain').count()==3
        assert loc('#cohort').input_value()=='six'
        assert loc('#subset').input_value()=='holdout'
        assert ('random seed' if lang == 'en' else '随机种子') in loc('#detailLine').inner_text()
        report['records'][0]['response']='tampered'
        dst.write_text(json.dumps(report))
        loc('#upload').set_input_files(dst)
        loc('#error').wait_for()
        loc('#restore').click()
        loc('#conditions button[value=native]').click()
        loc('#subset').select_option('main')
        assert '3 / 36' in loc('#bars').inner_text()
        loc('#finding').click()
        assert '417' in loc('#out').inner_text()
    assert not errors, errors
    ctx.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=BASE)
    p.add_argument('browsers', nargs='*')
    a = p.parse_args()
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        for kind in (a.browsers or ['chromium', 'firefox', 'webkit']):
            opts = {'channel': 'chrome'} if kind == 'chromium' and os.getenv('USE_CHROME') else {}
            b = getattr(pw, kind).launch(**opts)
            run(b, a.root.resolve(), Path(tmp))
            print(kind, b.version, 'ok')
            b.close()
