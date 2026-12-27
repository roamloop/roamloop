"""Isolated rejection cases and positive controls for the release inspector."""
import base64,json,os,sys,unittest,tempfile,zipfile
from pathlib import Path
from io import BytesIO
from inspect_release import Scan,check_hashes,files,cleanpath,check_inventory,check_site,digest,EXPECTED,NATIVE
from guides import archive

class ReleaseChecks(unittest.TestCase):
    def setUp(self):
        w=tempfile.TemporaryDirectory()
        self.addCleanup(w.cleanup)
        self.root=Path(w.name).resolve()
        self.rules=self.root/'local.txt'
        self.rules.write_text('test-old-handle\nlegacy-location\n')
    def fresh(self):return Scan(self.rules)

    def test_share_links_stay_on_site(self):
        origin='https://example.com'
        def check(link):
            html=('<html lang="en"><title>Topic</title><meta property="og:url" content="'+link+'">'
                  '<meta property="og:image" content="'+origin+'/share/front.png">')
            return self.fresh().targets({'en/topic.html':html.encode(),
                 'index.html':b'<html lang="en"><title>Home</title></html>','share/front.png':b'x'},origin)
        check(origin+'/')
        check(origin+'/en/topic.html')
        for link in (origin+'.example.org/index.html', origin+'/absent', origin+'//index.html',
                     '/index.html',origin+'/%2findex.html',origin+'/../index.html'):
            with self.assertRaises(ValueError):check(link)

    def test_checksums_and_surplus(self):
        tree={'index.html':b'abc','SHA256SUMS':(digest(b'abc')+'  index.html\n').encode()}
        check_hashes(tree)
        for key in ('index.html','other'):
            with self.assertRaises(ValueError):
                check_hashes({**tree,key:b'different'})

    def test_symlink_and_hardlink(self):
        nested=self.root/'in';nested.mkdir()
        link=nested/'copy'
        link.symlink_to(self.rules)
        with self.assertRaises(ValueError):files(nested)
        link.unlink()
        os.link(self.rules,link)
        with self.assertRaises(ValueError):files(nested)

    def test_private_identifiers(self):
        for x in ('TEST-OLD-HANDLE','legacy%2Dlocation', 'test-old-\\u0068andle','legacy-\u200blocation',
                  'test@unit.test','13800000001','file:///tmp/report','/Users/example/output','C:\\Data\\test',
                  'sk-'+'a'*24,'Bearer '+'b'*20,'https://user:password@host.invalid/'):
            with self.assertRaises(ValueError):
                self.fresh().scan('note.md',x.encode())
        self.fresh().scan('hashes.txt',(digest(b'not a phone')+'  data.js').encode())

    def test_png_checks_after_metadata_read(self):
        import struct,zlib
        def chunk(tag,payload):
            return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload))
        head=bytes.fromhex('89504e470d0a1a0a')+chunk(b'IHDR',struct.pack('>2I5B',1,1,8,2,0,0,0))
        pixels=chunk(b'IDAT',zlib.compress(bytes(4)))
        tail=chunk(b'IEND',b'')
        self.fresh().scan('clean.png',head+pixels+tail)
        with self.assertRaises(ValueError):
            self.fresh().scan('tagged.png',head+chunk(b'tEXt',b'Author\x00fixture')+pixels+tail)
        damaged=pixels[:-1]+bytes([pixels[-1]^128])
        with self.assertRaises((SyntaxError,ValueError,OSError)):
            self.fresh().scan('corrupt.png',head+damaged+tail)

    def test_inline_download(self):
        raw=b'read'
        encoded=base64.b64encode(raw)
        html=b'<html lang="en"><title>T</title><a href="a.csv" data-content="'+encoded+b'">Test</a></html>'
        self.fresh().targets({'index.html':html,'a.csv':raw})
        with self.assertRaises(ValueError):
            self.fresh().targets({'index.html':html,'a.csv':b'wrong'})

    def test_inner_filenames_and_nested_content(self):
        for name in ('../other','a/../../b','file:///a','/root','./a','a/.env','a/debug.log','x.db','logs/.DS_Store'):
            with self.assertRaises(ValueError):cleanpath(name)
        doc=archive({'nested.zip':archive({'ui.txt':b'legacy-location'})})
        with self.assertRaises(ValueError):self.fresh().scan('release.zip',doc)
        encoded=base64.b64encode(archive({'title.txt':b'legacy-location','extra':os.urandom(600)}))
        with self.assertRaises(ValueError):
            self.fresh().scan('data.js',b'const binary="'+encoded+b'"')

    def test_bad_links(self):
        for url in ('#wrong','../../lost.txt','%2fabsolute','//localhost/page','file:///a','https://example.invalid/a'):
            txt='<html lang="zh"><title>T</title><img src="'+url+'"></html>'
            with self.assertRaises(ValueError):self.fresh().targets({'today.html':txt.encode()})
        with self.assertRaises(ValueError):self.fresh().targets({'today.css':b'body{background:url("gone.png")}'})
        with self.assertRaises(ValueError):self.fresh().targets({'map.xml':b'<loc>gone.html</loc>'})

    def test_wrong_section_or_locale(self):
        rows=[dict(id=k,slug=k.lower(),family=family,name=['工具','Tool'],zh=f'tools/{k}/index.html',
                  en=f'tools/{k}/'+('index.html?lang=en'if k in NATIVE else 'en.html'))for family,keys in EXPECTED.items() for k in sorted(keys)]
        check_inventory(rows)
        for wrong in (rows[:-1],rows+[rows[0]],rows[1:]+[rows[-1]],
                      [dict(rows[0],family='wrong')]+rows[1:],
                      [dict(rows[0],en=rows[0]['zh'])]+rows[1:]):
            with self.assertRaises(ValueError):check_inventory(wrong)

    def test_archive_must_match_files(self):
        site=self.root/'site';site.mkdir()
        (site/'one').write_text('a')
        zip_path=self.root/'one.zip'
        zip_path.write_bytes(archive({'one':b'b'}))
        with self.assertRaisesRegex(ValueError,'Detached ZIP'):check_site(site,zip_path)

    def test_cover_metadata(self):
        from PIL import Image
        out=BytesIO()
        im=Image.new('RGB',(4,4),'white')
        exif=Image.Exif()
        exif[315]='Example owner'
        im.save(out,'JPEG',exif=exif)
        with self.assertRaises(ValueError):self.fresh().scan('shot.jpg',out.getvalue())

if __name__=='__main__':unittest.main()
