"""Browser smoke + keyboard + cross-checks. Install Playwright in a scratch environment."""
from pathlib import Path
from playwright.sync_api import sync_playwright
from tempfile import TemporaryDirectory
import json,os,sys
ROOT=Path(__file__).resolve().parents[1]
def check(pw,kind,folder):
    engine=getattr(pw,kind)
    kw={'channel':'chrome'}if kind=='chromium'and os.getenv('USE_CHROME')else {}
    browser=engine.launch(**kw)
    errors=[]
    c=browser.new_context(viewport={'width':1440,'height':930},offline=True,accept_downloads=True)
    page=c.new_page();page.set_default_timeout(4000)
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda q:errors.append('external request')if q.url.startswith(('http:','https:'))else None)
    L=page.locator
    page.goto((ROOT/'index.html').as_uri()+'?pair=native')
    assert not errors,errors
    assert '3 / 36'in L('#bars').inner_text()
    assert L('#task').input_value()=='D08'
    assert '500'in L('#truth').inner_text()and'480'in L('#out').inner_text()
    L('#finding').focus();page.keyboard.press('Enter')
    assert '5 / 36'in L('#bars').inner_text()and '3 条仍'in L('#explain').inner_text()
    assert '417'in L('#out').inner_text()and'371'in L('#out').inner_text()
    L('#mask summary').first.click()
    assert '有原表'in L('#maskview').inner_text()
    for w in (360,390,720,1024,1440):
        page.set_viewport_size({'width':w,'height':820})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(kind,w)
    for tab in ['native','shared','trial']:
        L('#conditions button[value="'+tab+'"]').click()
        for split,n in [('holdout',6),('main',12)]:
            L('#subset').select_option(split)
            assert L('#task option').count()==n
            ids=L('#task option').evaluate_all('nodes=>nodes.map(n=>n.value)')
            for i in ids:
                L('#task').select_option(i)
                assert L('#out .output').count()==3
            assert L('#seeds button').count()==3
            L('#seeds button').last.click()
            L('#previous').click();L('#next').click()
            assert L('#task').input_value()==ids[-1]
    L('#conditions button[value=native]').click()
    L('#version').select_option('old')
    with page.expect_download()as download:L('#download').click()
    path=folder/'report.json';download.value.save_as(path)
    j=json.loads(path.read_text())
    assert len(j['records'])==216
    L('#upload').set_input_files(path)
    L('#restore').wait_for()
    assert '3 / 36'in L('#bars').inner_text()
    j['records'].append(j['records'][0]);path.write_text(json.dumps(j))
    L('#upload').set_input_files(path);L('#error').wait_for()
    assert '重复'in L('#error').inner_text()
    j['records'].pop();j['tasks'][0]['name']='<img src=x onerror=alert(1)>'
    path.write_text(json.dumps(j))
    L('#upload').set_input_files(path);L('#error').wait_for(state='hidden')
    L('#task').select_option('D01');assert L('#caseTitle img').count()==0
    L('#restore').click();L('#use').click()
    assert '324'in L('#estimate').inner_text()
    L('#tasks').set_input_files(ROOT/'tasks.json');L('#skill').set_input_files(ROOT/'SKILL.md')
    L('#estimate').filter(has_text='216').wait_for()
    L('#snapshots').select_option('1')
    L('#command').filter(has_text='108').wait_for()
    L('#route').select_option('compatible')
    L('#command').filter(has_text='--max-calls 0').wait_for()
    assert not errors,errors
    print(kind,browser.version,'OK')
    c.close();browser.close()
if __name__=='__main__':
    with TemporaryDirectory() as tmp,sync_playwright()as pw:
        for e in (sys.argv[1:]or['chromium','firefox','webkit']):check(pw,e,Path(tmp))
