"""Build and check a small, reproducible source kit from an explicit public file list."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import stat
import tarfile
import zipfile

from inspect_release import (Scan, norm, digest, require, cleanpath, check_hashes, PII, KEY,
                             PATH_PATTERN, MAX_ITEM, MAX_TOTAL, MAX_N)

ROOT = Path(__file__).resolve().parents[1]
LIST = 'shared/source-files.txt'
REVIEW = 'shared/privacy-fixtures.json'
ACTIONS = {f'.github/workflows/{stem}.yml.example' for stem in ('verify', 'retest')}
BIN = 'bridge/bin/roamloop.cjs'
TERMS = {'LICENSE', 'NOTICE', 'bridge/LICENSE', 'bridge/NOTICE'}
SETTINGS = 'shared/release-settings.json'
HEX = re.compile(r'(?<![a-f0-9])(?:[a-f0-9]{64}|[a-f0-9]{40}|[a-f0-9]{128})(?![a-f0-9])')


def candidates(text):
    """Bind each detection to an exact excerpt, including neighbouring characters."""
    normal = HEX.sub('{digest}', norm(text))
    for kind, regex, source in [('contact', PII, normal), ('credential', KEY, text),
                                ('absolute-path', PATH_PATTERN, normal)]:
        for hit in regex.finditer(source):
            window = source[max(0, hit.start()-24):hit.end()+48]
            yield kind + ':' + digest(window.encode())


class SourceScan(Scan):
    def __init__(self, rules):
        super().__init__(rules)
        self.observed = {}

    def inspect_string(self, text, tag):
        # Always check the local exclusions, even on reviewed negative tests.
        normalized = norm(text)
        require(not any(term in normalized for term in self.terms), 'Local exclusion matched')
        hits = list(candidates(text))
        if hits:
            self.observed.setdefault(tag, []).extend(hits)

    def inspect_files(self, tree):
        for rel, data in tree.items():
            self.inspect_string(rel, 'name')
            if rel in ACTIONS:
                self.inspect_string(data.decode(), 'kit!' + rel)
            else:
                self.scan(rel, data, 'kit!')
        return {key: sorted(value) for key, value in sorted(self.observed.items())}

    def verify(self, tree):
        approved = json.loads(tree[REVIEW])
        seen = self.inspect_files(tree)
        diff = set(seen) | set(approved)
        changed = sorted(name for name in diff if seen.get(name) != approved.get(name))
        require(not changed, 'Review privacy fixtures in ' + ', '.join(changed[:3]))
        return sum(map(len, seen.values()))


def check_name(name):
    require(isinstance(name, str) and name == name.strip() and name, 'Malformed name')
    if name in ACTIONS or name in TERMS or name in {
            'README.md', 'llms.txt', 'projects/A02/LICENSE', 'projects/A02/NOTICE',
            'projects/A02/second-frozen.sha256', 'projects/A02/third-frozen.sha256'}:
        return
    cleanpath(name)
    require(name.startswith(('bridge/', 'projects/', 'studies/definitions/', 'shared/')),
            'Outside the public kit')
    require(not set(name.split('/')).intersection({'dist','node_modules','__pycache__'}),
            'Nested build directory')
    require(Path(name).suffix in {'.py','.cjs','.mjs','.md','.js','.txt','.json','.jsonl',
                                  '.tsv','.html','.css','.pdf','.xlsx'}, 'Unexpected resource type')


def names(body):
    inventory = body.decode().splitlines()
    require(inventory == sorted(inventory) and len(inventory) < MAX_N, 'Check file order')
    require(len({norm(n) for n in inventory}) == len(inventory), 'Duplicate or conflicting name')
    for name in inventory:
        check_name(name)
    required = {LIST, REVIEW, BIN, 'llms.txt', 'bridge/server.json', 'bridge/docs/registry.md',
                'studies/definitions/splice.py', 'studies/definitions/test_splice.py', 'studies/definitions/COMPATIBLE.md', 'studies/definitions/test_readout.py',
                'bridge/NOTICE.md', 'bridge/engine/A09/vendor/LICENSE-yaml.txt', 'bridge/package.json', 'bridge/engine/manifest.json',
                'studies/definitions/report.html', 'studies/definitions/readout.py',
                'studies/definitions/records/compatible/attempts.jsonl',
                'studies/definitions/records/compatible/requests.json',
                'studies/definitions/records/compatible/verdicts.json',
                'projects/A02/cross_retest.py', 'projects/A02/cross.jsonl', 'shared/maintain.py', 'README.md', SETTINGS, *TERMS, *ACTIONS}
    require(required.issubset(inventory), 'Incomplete public file list')
    return inventory


def checked_read(root, rel):
    path = root
    for part in rel.split('/'):
        path = path / part
        require(not path.is_symlink(), 'Links are not part of the kit')
    st = path.stat()
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= MAX_ITEM,
            'Unexpected file type or length')
    raw = path.read_bytes()
    require(len(raw) == st.st_size, 'File changed while reading')
    return raw


def read_tree(root):
    root = Path(root).resolve(strict=True)
    manifest = checked_read(root, LIST)
    tree = {}
    total = 0
    # In the full worktree A10 also supports old internal labels. Use the reviewed
    # public engine for both clients. In detached kits both copies must agree.
    full = (root/'bridge/prepare.py').is_file() and (root/'projects/A09/contract.js').is_file()
    for rel in names(manifest):
        source = rel.replace('projects/A10/', 'bridge/engine/A10/') if full else rel
        data = checked_read(root, source)
        total += len(data)
        require(total <= MAX_TOTAL, 'Source kit too large')
        tree[rel] = data
    require(tree[LIST] == manifest, 'Public file list changed')
    return tree


def index_urls(body):
    """Check this project's restricted llms.txt profile without fetching any links."""
    text = body.decode("utf-8")
    lines = [line for line in text.splitlines() if line.strip()]
    require(len(lines) > 2 and lines[0].startswith('# RoamLoop') and
            lines[1].startswith('> ') and lines[1][2:].strip(), 'Missing title or summary')
    section = None
    sections, urls = set(), []
    for line in lines[2:]:
        if line.startswith('## '):
            require(line[3:].strip() and line not in sections and
                    (not section or len(urls) > start), 'Check index sections')
            sections.add(line)
            section, start = line, len(urls)
        elif section:
            match = re.fullmatch(r'- \[([^\[\]]+)\]\((https://[^<>()\s]+)\)', line)
            require(match and match[1].strip(), 'Expected one complete Markdown file link')
            link = match[2]
            require(link.startswith(('https://roamloop.github.io/', 'https://github.com/roamloop/roamloop/'))
                    or link == 'https://github.com/roamloop/roamloop', 'Unexpected index host')
            require(link not in urls, 'Duplicate index link')
            urls.append(link)
        else:
            require(not line.startswith(('#','- ')) and '](' not in line, 'Index link outside section')
    require(section and len(urls) > start, 'Empty index')
    return urls


def check_identity(tree):
    links = index_urls(tree['llms.txt'])
    repo = 'https://github.com/roamloop/roamloop/blob/HEAD/'
    for target in ('bridge/README.md','bridge/server.json','projects/A02/CROSS.en.md',
                   'studies/definitions/COMPATIBLE.md'):
        require(repo + target in links and target in tree, 'Missing index source')
    require(digest(tree['LICENSE']) == 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30',
            'Apache license text changed')
    for name in ('LICENSE','NOTICE'):
        require(tree[name] == tree['bridge/'+name] and tree[name].strip(), 'Missing or inconsistent '+name)
    metadata = json.loads(tree[SETTINGS])
    org = metadata.get('organization')
    npm = json.loads(tree['bridge/package.json'])
    server = json.loads(tree['bridge/server.json'])
    require(server.get('name') == npm.get('mcpName') == 'io.github.roamloop/roamloop' and
            server.get('$schema') == 'https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json'
            and server.get('version') == npm.get('version') and npm.get('private') is True
            and server.get('websiteUrl') == metadata.get('origin')
            and server.get('repository') == {'url':'https://github.com/roamloop/roamloop',
                                            'source':'github','subfolder':'bridge'}
            and npm.get('repository') == {'url':'git+https://github.com/roamloop/roamloop.git',
                                          'type':'git', 'directory':'bridge'}
            and server.get('packages') == [{'registryType':'npm','identifier':npm['name'],
                'version':npm['version'],'runtimeHint':'npx',
                'packageArguments':[{'type':'positional','value':'mcp'}],
                'transport':{'type':'stdio'}}] and not server.get('remotes'),
            'Check registry identity, version, or stdio arguments')
    require(org == 'roamloop' and metadata.get('origin') == 'https://roamloop.github.io'
            and metadata.get('license') == npm.get('license') == 'Apache-2.0'
            and metadata.get('en') == 'RoamLoop' and metadata.get('zh') == '漫游回路'
            and npm.get('name') == 'roamloop-local' and npm.get('bin') == {org: BIN.removeprefix('bridge/')},
            'Distribution metadata has drifted')


def inspect_tree(root, tree):
    check_identity(tree)
    require(set(names(tree[LIST])) == set(tree), 'Inventory mismatch')
    prefix = 'bridge/engine/'
    engine = {path[len(prefix):]: digest(body) for path, body in tree.items()
              if path.startswith(prefix) and path != prefix+'manifest.json'}
    require(engine == json.loads(tree[prefix+'manifest.json']), 'Engine changed')
    for key, data in tree.items():
        if key.startswith('projects/A10/'):
            require(data == tree[key.replace('projects/A10/', prefix+'A10/')], 'A10 differs')
    rules = Path(root)/'.ops/exclude-terms.txt'
    local = rules.is_file()
    require(local or not (Path(root)/'bridge/prepare.py').is_file(), 'Missing identity rules in full worktree')
    scan = SourceScan(rules if local else None)
    exceptions = scan.verify(tree)
    return dict(files=len(tree), engines=len(engine), bytes=sum(map(len, tree.values())),
                check_scope='generic+local' if local else 'generic',
                reviewed_matches=exceptions, workbooks=scan.count['workbooks'],
                distinct_pdf=scan.count['pdf'])


def check_root(root):
    return inspect_tree(root, read_tree(root))


def check_npm(root, body):
    require(len(body) <= MAX_ITEM, 'Oversized npm archive')
    tree = read_tree(root)
    check_identity(tree)
    expected = {p.removeprefix('bridge/'): b for p,b in tree.items() if p.startswith('bridge/')}
    found = {}
    with tarfile.open(fileobj=BytesIO(body), mode='r:gz') as archive:
        for entry in archive:
            rel = entry.name.removeprefix('package/')
            require(entry.name == 'package/' + rel and entry.isfile() and rel in expected
                    and rel not in found and entry.size == len(expected[rel]), 'Unexpected npm member')
            require(not entry.uname and not entry.gname and not (entry.mode & 0o6000), 'Unexpected owner data')
            require(rel != BIN.removeprefix('bridge/') or entry.mode & 0o111, 'Missing CLI execute bit')
            found[rel] = archive.extractfile(entry).read()
    require(found == expected, 'Packed npm sources differ')
    return dict(files=len(found), bytes=len(body), sha256=digest(body))


def archive(tree):
    entries = dict(tree)
    entries['SHA256SUMS'] = ''.join(f'{digest(b)}  {p}\n' for p,b in sorted(tree.items())).encode()
    stream = BytesIO()
    with zipfile.ZipFile(stream, 'w') as out:
        for name, data in sorted(entries.items()):
            entry = zipfile.ZipInfo(name, date_time=(2026,12,26,0,0,0))
            entry.create_system = 3
            entry.external_attr = (0o100755 if name == BIN else 0o100644)<<16
            out.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return stream.getvalue()


def check_archive(blob, tree):
    require(len(blob) <= MAX_TOTAL, 'Oversized source archive')
    with zipfile.ZipFile(BytesIO(blob)) as z:
        require(not z.comment and z.namelist() == sorted([*tree, 'SHA256SUMS']), 'Unexpected file set')
        actual = {}
        for item in z.infolist():
            expected = 0o100755 if item.filename == BIN else 0o100644
            require(not (item.comment or item.extra) and item.external_attr>>16 == expected
                    and item.file_size <= MAX_ITEM, 'Unexpected file metadata')
            if item.filename != 'SHA256SUMS':
                require(item.file_size == len(tree[item.filename]), 'File length mismatch')
            actual[item.filename] = z.read(item)
    check_hashes(actual)
    del actual['SHA256SUMS']
    require(actual == tree, 'Archive differs from selected files')
    return dict(archive_bytes=len(blob), sha256=digest(blob))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--output', type=Path, help='Create a new source ZIP. Existing files are never replaced.')
    group.add_argument('--check', type=Path, help='Compare a ZIP with the current public files.')
    args = parser.parse_args()
    tree = read_tree(ROOT)
    stats = inspect_tree(ROOT, tree)
    if args.check:
        require(args.check.stat().st_size <= MAX_TOTAL, 'Oversized archive')
        stats.update(check_archive(args.check.read_bytes(), tree))
    elif args.output:
        blob = archive(tree)
        stats.update(check_archive(blob, tree))
        require(blob == archive(tree), 'Second build differs')
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open('xb') as f:
            f.write(blob)
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    main()
