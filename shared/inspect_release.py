"""Offline checks for a detached site or nested project distribution. Never print private matches."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path,PurePosixPath
from html.parser import HTMLParser
from urllib.parse import unquote,urlsplit,parse_qs
from html import unescape
from io import BytesIO
from hashlib import sha256
import argparse,base64,collections,json,os,posixpath,re,stat,unicodedata,zipfile,sys
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
RULES=HERE.parent/'.ops/exclude-terms.txt'
BLOCK_NAMES=re.compile(r'(?:^\.|~$|\.map$|\.bak$|\.log$|^node_modules$|^__pycache__$|\.pem$|\.p12$|\.key$|\.sqlite[0-9]*$|\.db$|^id_rsa$|^credentials|^secrets|^private[-_]?key|^token\.json)',re.I)
PATH_PATTERN=re.compile(r'(?<![a-zA-Z0-9])(?:[A-Za-z]:[\\/](?![/])(?=[a-zA-Z0-9_])|/(?:home|Users|root|workspace|mnt|private|var/folders|tmp|Volumes|data/user)/|file:///|~/[.]?(?:ssh|aws|config|local|cache)/)',re.I)
PII=re.compile(r'(?:[a-zA-Z0-9_.%+-]{1,90}@(?!(?:example\.(?:com|org|net)|example\.invalid)\b)[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.[A-Za-z]{2,16}\b)|(?<![\da-zA-Z])(?:(?:\+?86[- ]?)?1[3-9]\d[- ]?\d{4}[- ]?\d{4}|\+1[-. ]?\d{3}[-. ]\d{3}[-. ]\d{4}|[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[012])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx])(?![\da-zA-Z])')
KEY=re.compile(r"""(?:-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|(?<![a-zA-Z0-9])(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA|ASIA|AIza)[a-zA-Z0-9_\-]{15,}|(?i:bearer [a-zA-Z0-9._~+/-]{15,}|(?:api[_-]?key|access[_-]?token|secret|password|passwd|private[_-]?key|auth[_-]?token)["']?\s*[:=]\s*["'][^\s"'<>]{12,}|https?://[^/\s:@]+:[^/\s@]+@))""")
BASE64=re.compile(r"""(?<![a-zA-Z0-9+/])([a-zA-Z0-9+/]{384,}={0,2})(?![a-zA-Z0-9+/])""")
META_EXT={'.xml','.rels','.svg','.xhtml'}
MAX_TOTAL=256*1024*1024
MAX_ITEM=16*1024*1024
MAX_N=10000
EXPECTED={
 'tools':{'A01','A05','A07','A09','A10','A13','C01'},
 'work':{'A02','A03','A04','A17'},'body':{'B01','B04'},'people':{'A16','A22','B05'}}
NATIVE={'A07','A09','A17','A22'}
def check_inventory(rows):
    require(len(rows)==16 and len({r['id']for r in rows})==16,'Need the 16 different tools')
    groups={family:{r['id']for r in rows if r['family']==family}for family in EXPECTED}
    require(groups==EXPECTED,'Tool family mismatch')
    require(len(set(r['slug']for r in rows))==len(rows),'Duplicate slug')
    for r in rows:
        key=r['id'];base='tools/'+key+'/'
        require(r['zh']==base+'index.html' and r['en']==base+('index.html?lang=en'if key in NATIVE else 'en.html'),'Wrong locale route '+key)
        require(re.fullmatch('[a-z][a-z0-9-]*',r['slug']) and len(r['name'])==2,'Malformed entry')


def require(ok,label):
    if not ok:raise ValueError(label)

def digest(b):
    return sha256(b).hexdigest()

def norm(text):
    return unicodedata.normalize('NFKC',text).replace('\u200b','').replace('\ufeff','').casefold()

def files(folder):
    root=folder.resolve(strict=True)
    require(folder.is_dir() and not folder.is_symlink(),'Unsafe folder')
    out={};total=0
    for f in sorted(root.rglob('*')):
        rel=f.relative_to(root).as_posix()
        require(not f.is_symlink() and f.resolve().is_relative_to(root),'Symlink or path outside site')
        if f.is_dir():continue
        require(f.is_file() and f.stat().st_nlink==1 and f.stat().st_size<=MAX_ITEM,'Unsafe or large file')
        total+=f.stat().st_size
        require(total<=MAX_TOTAL and len(out)<MAX_N,'Directory budget exceeded')
        out[rel]=f.read_bytes()
    require(out,'Folder empty')
    return out

def cleanpath(path):
    if path=='_rels/.rels':return
    require(path and '\\' not in path and not path.startswith('/') and not re.search(r'[:\x00-\x1f]',path)
        and all(p and p not in ('..','.') and not BLOCK_NAMES.search(p) for p in path.split('/')),'Unapproved file or member')

class References(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[];self.embed=[];self.ids=set();self.lang='';self.tokens=set();self.title=False
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag=='html':self.lang=d.get('lang','')
        if tag=='title':self.title=True
        if d.get('id'):
            require(d['id']not in self.ids,'Duplicate HTML id '+d['id'])
            self.ids.add(d['id'])
        if d.get('data-line'):self.tokens.add(d['data-line'])
        for field in ('href','src','poster','data-path','action','formaction','data-src','xlink:href'):
            if field in d:self.links.append((d[field],tag))
        if d.get('srcset'):
            self.links.extend((part.strip().split()[0],tag)for part in d['srcset'].split(',') if part.strip())
        if tag=='base':raise ValueError('Absolute base not allowed')
        if tag=='meta' and d.get('http-equiv','').lower()=='refresh':
            self.links.append((re.split('url=',d.get('content',''),flags=re.I)[-1],'navigation'))
        if d.get('property') in ('og:image','og:url') or d.get('name')=='twitter:image':self.links.append((d.get('content',''),'share'))
        for x in ('data-local','data-content'):
            if x in d:self.embed.append((d['href'],d[x]))

def check_hashes(tree):
    require('SHA256SUMS'in tree,'No inventory')
    index={}
    for line in tree['SHA256SUMS'].decode().splitlines():
        require(re.fullmatch(r'[0-9a-f]{64}  [^\\]+',line),'Bad inventory row')
        h,rel=line.split('  ',1)
        require(rel not in index,'Duplicate inventory path')
        index[rel]=h
    require(index=={k:digest(b)for k,b in tree.items()if k!='SHA256SUMS'},'Inventory differs from files')

class Scan:
    def __init__(self,terms=RULES):
        # Detached source kits have no private word list. Static site checks still
        # require a non-empty list at RULES unless explicitly passed another path.
        if terms is None:
            self.terms=()
        else:
            self.terms=[norm(t.strip())for t in terms.read_text('utf8').splitlines()if t.strip()]
            require(self.terms,'Missing identity rules')
        self.count=collections.Counter()
        self.total=0;self.touched=set();self.external=set();self.info={}
        self.reasons=[];self.files_seen={}
    def inspect_string(self,s,tag):
        if tag.endswith('!projects/A02/test_delivery.py'):
            s=s.replace("'API_KEY':'CLOUD_TEST_ONLY'","'demo credential placeholder'")
        if tag.endswith('!shared/test_transport.py'):
            s=s.replace("http://localhost@remote.test","invalid host literal").replace("https://user:pass@test.invalid","invalid host literal")
            s=s.replace("'LOCAL_API_KEY':'local-only-001'","'local placeholder'").replace("'Bearer local-only-001'","'mock header'")
        text=norm(s)
        for term in self.terms:
            if term in text:raise ValueError('Private identifier found in '+tag)
        # Decimal sequences inside a verified checksum are not fields.
        text=re.sub(r'(?<![a-f0-9])(?:[a-f0-9]{64}|[a-f0-9]{40}|[a-f0-9]{128})(?![a-f0-9])','{digest}',text)
        for name,reg in [('personal contact',PII),('credential',KEY),('absolute path',PATH_PATTERN)]:
            m=reg.search(s if name=='credential' else text)
            if m:raise ValueError('Possible '+name+' in '+tag+' at character '+str(m.start()))
    def members(self,blob,tag,depth):
        require(depth<6,'Archive too deep')
        result={}
        with zipfile.ZipFile(BytesIO(blob))as z:
            require(not z.comment, 'Unexpected archive comment in '+tag)
            for ent in z.infolist():
                n=ent.filename
                cleanpath(n.rstrip('/'))
                require(not ent.flag_bits&1 and not stat.S_ISLNK(ent.external_attr>>16)
                    and ent.file_size<=MAX_ITEM and not ent.comment,'Unapproved archive member in '+tag)
                if ent.is_dir():continue
                require(n not in result and self.total+ent.file_size<=MAX_TOTAL and len(result)<MAX_N,'Archive exceeds bounds')
                data=z.read(ent)
                result[n]=data
                self.scan(n,data,tag+'!',depth+1)
        require(result,'Empty archive')
        return result

    def pdf(self,b,tag):
        from pypdf import PdfReader
        doc=PdfReader(BytesIO(b))
        require(not doc.is_encrypted,'Encrypted attachment')
        root=doc.trailer['/Root']
        require(not any(k in root for k in ('/OpenAction','/AA','/AF','/AcroForm','/Metadata')),'Unexpected PDF action or data')
        if '/Names' in root:
            require(not any(k in root['/Names']for k in ('/JavaScript','/EmbeddedFiles')),'Attached PDF resource')
        meta=doc.metadata or {}
        require(not meta.get('/Author') and meta.get('/Creator','') in ('','Local document lab'),'Unreviewed document author')
        self.inspect_string(str(meta),tag)
        require(len(doc.pages)<=200,'Too many pages')
        for page in doc.pages:
            self.count['pdf_pages']+=1
            require(not page.get('/Annots') and not page.get('/AA'),'Unexpected PDF annotation')
            self.inspect_string(page.extract_text(),tag)
        self.count['pdf']+=1

    def scan(self,name,b,prefix='',depth=0):
        cleanpath(name)
        tag=prefix+name;self.inspect_string(name,'path')
        require(depth<9 and len(b)<=MAX_ITEM,'Oversized resource')
        self.total+=len(b)
        self.count['checked']+=1
        require(self.count['checked']<=MAX_N and self.total<=MAX_TOTAL,'Inspection resource budget reached')
        ext=Path(name).suffix.lower()
        sha=digest(b)
        if (sha,ext)in self.touched:
            self.count['identical']+=1
            return
        self.touched.add((sha,ext))
        if b.startswith(b'%PDF-'):
            self.pdf(b,tag)
            return
        if ext=='.pdf':raise ValueError('Not a PDF')
        if b.startswith(b'PK\x03\x04'):
            members=self.members(b,tag,depth)
            if ext=='.xlsx':
                require('[Content_Types].xml'in members and 'xl/workbook.xml'in members,'Missing workbook members')
                require(all('/externalLinks/'not in q and 'vbaProject'not in q for q in members),'Unreviewed spreadsheet feature')
                self.count['workbooks']+=1
            elif 'SHA256SUMS' in members:check_hashes(members)
            self.count['archives']+=1
            return
        require(ext not in ('.zip','.xlsx'),'Invalid archive '+tag)
        if ext in ('.png','.jpeg','.jpg','.webp'):
            from PIL import Image
            with Image.open(BytesIO(b))as im:
                require(not im.getexif() and not set(im.info).intersection({'exif','xmp','comment','Description','Author','Title','XML:com.adobe.xmp'}),'Image metadata')
                require(im.width*im.height<42000000 and im.format in {'JPEG','PNG','WEBP'},'Bad illustration')
            # getexif() may consume PNG chunks. Verify from a newly opened stream.
            with Image.open(BytesIO(b)) as original:
                original.verify()
            self.count['images']+=1
            return
        if ext=='.webm':
            require(b.startswith(bytes.fromhex('1a45dfa3')),'Unknown WebM')
            self.inspect_string(b.decode('utf8','ignore'),tag)
            self.count['review_video']+=1
            return
        s=b.decode('utf8')
        require('\0'not in s,'Control character')
        if ext in META_EXT:
            obj=ET.fromstring(b)
            if ext=='.rels':
                require(not any(item.attrib.get('TargetMode')=='External'for item in obj.iter()),'External relationship')
            for item in obj.iter():
                if item.tag.split('}')[-1]in ('creator','lastModifiedBy','author'):
                    require(not (item.text or '').strip(),'Author metadata '+tag)
            self.inspect_string(' '.join(obj.itertext()),tag)
        if ext=='.json':json.loads(s)
        if name=='pdf/viewer.js':
            require(sha=='665adcecd78a9bacf332c887e220ca5d0b039e1e8ce805022a89fcbe34467fcf','PDF vendor changed. Recheck the version and contents.')
            doc=json.loads(s.split(' = ',1)[1].strip().rstrip(';'))
            require(set(doc)=={'version','maps','modules'} and doc['version']=='6.5.438' and set(doc['modules'])=={'pdf','pdf.worker'},'Unreviewed PDF components')
            for label,group in [('map',doc['maps']),('module',doc['modules'])]:
                for key,v in group.items():
                    self.inspect_string(key,tag)
                    raw=base64.b64decode(v,validate=True)
                    require(len(raw)<=MAX_ITEM,'Vendor payload too large')
                    # Fixed, separately checked upstream distribution. Fonts are binary.
                    self.count['pdf_vendor_'+label]+=1
                    text=raw.decode('utf8','ignore')
                    require(not any(t in norm(text) for t in self.terms),'Local term in vendor payload')
            return
        def nested(m):
            raw=base64.b64decode(m[1],validate=True)
            suffix='zip'if raw.startswith(b'PK\x03\x04')else 'pdf'if raw.startswith(b'%PDF-')else 'json'if raw.startswith((b'{',b'['))else 'xml'if raw.startswith(b'<?xml')else ''
            if not suffix:return m[0]
            if raw.startswith(b'PK\x03\x04')and b'[Content_Types].xml'in raw:suffix='xlsx'
            self.count['embedded']+=1
            self.scan('embedded.'+suffix,raw,tag+'!',depth+1)
            return '{checked-inline-file}'
        if ext in ('.js','.html'):
            s=BASE64.sub(nested,s)
        self.inspect_string(s,tag)
        if any(ch in s for ch in ['%','&','\\u']):
            decoded=re.sub(r'\\u([0-9A-Fa-f]{4})',lambda m:chr(int(m[1],16)),unescape(unquote(s)))
            if decoded!=s:self.inspect_string(decoded,tag)
        if ext=='.md':
            self.external.update(u.rstrip('.,;')for u in re.findall(r'https?://[A-Za-z0-9_.-]+\.[A-Za-z]{2,}(?:/[^\s)"<>`]*)?',s))

    def targets(self,tree,origin=''):
        pages={}
        urls=[]
        for name,data in tree.items():
            suffix=Path(name).suffix
            if suffix=='.html':
                page=References()
                page.feed(data.decode())
                require(page.title and page.lang in ('zh','zh-CN','zh-Hans','en'),'Missing title or language '+name)
                pages[name]=page
                urls.extend((name,url,tag)for url,tag in page.links)
                for url,inline in page.embed:
                    dest=posixpath.normpath(posixpath.join(posixpath.dirname(name),url))
                    require(tree.get(dest)==base64.b64decode(inline,validate=True),'Download differs from file '+name)
                    self.count['byte_matched']+=1
            if suffix=='.css':
                css=data.decode()
                for hit in re.finditer(r"""(?:url\(\s*|@import\s+)(?:"([^"]+)"|'([^']+)'|([^'")\s]+))""",css,re.I):
                    url=next(g for g in hit.groups()if g is not None)
                    if url.startswith('data:image/svg+xml,'):
                        svg=unquote(url.split(',',1)[1])
                        doc=ET.fromstring(svg)
                        require(all(e.tag.split('}')[-1]in ('svg','path','polyline')and all(not k.startswith('on')and not k.endswith('href')for k in e.attrib) for e in doc.iter()),'Unexpected CSS image')
                        self.count['inline_icons']+=1
                    else:urls.append((name,url,'css'))
            if suffix=='.xml':
                for e in ET.fromstring(data).iter():
                    if e.tag.split('}')[-1]in ('link','loc'):urls.append((name,e.text,'feed'))
            if suffix=='.svg':
                for e in ET.fromstring(data).iter():
                    require(e.tag.split('}')[-1]not in ('script','foreignObject'),'Unsafe SVG element')
                    for attr,v in e.attrib.items():
                        if attr.endswith('href'):urls.append((name,v,'svg'))
        for name,url,tag in urls:
            require(url and isinstance(url,str),'Empty reference '+name)
            if url=='data:,':continue
            rooted=False
            if origin and tag in ('feed','share'):
                prefix=origin.rstrip('/')+'/'
                if url==origin.rstrip('/') or url.startswith(prefix):
                    rooted=True
                    url=url[len(prefix):] or 'index.html'
            u=urlsplit(url)
            if u.scheme=='https' and tag=='a':
                require(not (u.username or u.password),'Credential in reference')
                self.external.add(url)
                continue
            require(not u.netloc and not u.scheme and not unquote(u.path).startswith('/') and '\\' not in unquote(u.path),'Outside collection '+name)
            path=unquote(u.path)
            if path.endswith('/'):path+='index.html'
            dest=posixpath.normpath(posixpath.join('' if rooted else posixpath.dirname(name),path)) if path else name
            require(dest in tree,f'Missing target {name} -> {dest}')
            if u.fragment:
                frag=unquote(u.fragment)
                if dest in pages:
                    pg=pages[dest]
                    anchor=frag in pg.ids|pg.tokens
                    if dest.startswith('tools/A22/'):
                        anchor=anchor or 'tools/A22/packs/'+frag+'.zip'in tree
                    if dest.startswith('tools/A09/'):anchor=anchor or frag in ('trials','examples')
                    require(anchor,'Missing anchor '+dest+'#'+frag)
            self.count['relative_links']+=1
        self.count['html']=len(pages)
        return pages

    def inspect(self,tree,package=False,draft=False):
        if not package:
            check_hashes(tree)
        for path,data in tree.items():
            self.scan(path,data)
        if package:
            return self.report()
        config=json.loads(tree['collection.json'])
        site=config.get('origin','')
        if site and not draft:
            require(site=='https://roamloop.github.io' and config.get('organization')=='roamloop'
                    and config.get('name')=={'en':'RoamLoop','zh':'漫游回路'}
                    and config.get('project_license')=='Apache-2.0','Unrecognized release identity')
            require(digest(tree.get('LICENSE',b''))=='cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'
                    and b'RoamLoop' in tree.get('NOTICE',b''),'Incomplete site license')
        pages=self.targets(tree,site)
        check_inventory(config['tools'])
        require(set(n.split('/')[1]for n in tree if n.startswith('tools/'))==set.union(*EXPECTED.values()),'Unexpected tool directory')
        for lang,home in [('en','en.html'),('zh','index.html')]:
            require(home in pages and pages[home].lang.startswith(lang),'Missing root locale '+lang)
            require(pages[home].tokens=={'all','tools','body','people','work'},'Wrong set of lines')
            hrefs={ref.split('#')[0] for ref,tag in pages[home].links if tag=='a'}
            for r in config['tools']:
                entry=r[lang]
                rel=entry.split('?')[0]
                require(rel in pages and any(urlsplit(url).path==rel and
                    parse_qs(urlsplit(url).query).get('lang',[])==parse_qs(urlsplit(entry).query).get('lang',[]) for url in hrefs),'Unlinked module '+rel)
                detail=r['slug']+('.en.html' if lang=='en' else '.html')
                require(detail in pages and pages[detail].lang.startswith(lang) and
                        'kits/'+r['slug']+'.zip' in tree,'Missing bilingual case or kit '+detail)
                require(any(urlsplit(url).path==rel and parse_qs(urlsplit(url).query).get('lang',[])==
                    parse_qs(urlsplit(entry).query).get('lang',[]) for url,tag in pages[detail].links if tag=='a'),'Missing step from detail to tool '+rel)
                if not(draft or '?'in entry):
                    require(pages[rel].lang.startswith(lang),'Untranslated page '+rel)
                self.count['tool_entrances']+=1
        require(self.count['tool_entrances']==32,'Missing entrance')
        require(all(not name.endswith(('.webm','.mp4','.mov','.log','.mkv')) for name in tree),'Test recording in public distribution')
        return self.report()

    def report(self):
        return {'counts':dict(self.count),'reference_urls':sorted(self.external),'bytes_checked':self.total}

def check_site(folder,z=None,draft=False):
    tree=files(folder)
    if z is not None:
        require(z.is_file() and not z.is_symlink() and z.stat().st_size<=MAX_TOTAL,'Unknown site zip')
        with zipfile.ZipFile(z)as archive:
            require(not archive.comment and sorted(archive.namelist())==sorted(tree),'ZIP contains missing or unexpected files')
            for item in archive.infolist():
                require(not item.comment and not stat.S_ISLNK(item.external_attr>>16) and
                   item.file_size==len(tree[item.filename]) and archive.read(item)==tree[item.filename],'Detached ZIP differs')
    return Scan().inspect(tree,draft=draft)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('site',type=Path)
    p.add_argument('--zip',type=Path)
    p.add_argument('--draft',action='store_true')
    p.add_argument('--all',action='store_true',help='Include all 16 standalone packages, portal parity and offline tests')
    p.add_argument('--packages',type=Path,help='Parent folder containing project dist directories')
    p.add_argument('--static-only',action='store_true',help='Omit source tests from --all')
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    require(not(a.draft and a.all),'A draft cannot be a complete release')
    if a.all:
        from distribution import inspect_all
        result=inspect_all(a.site.resolve(),a.zip,a.packages,not a.static_only)
    else:
        result=check_site(a.site,a.zip,a.draft)
    report=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if a.report:
        with a.report.open('x',encoding='utf8')as f:f.write(report)
    print(report,end='')
