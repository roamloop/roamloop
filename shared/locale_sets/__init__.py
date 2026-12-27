"""Localize presentation resources at build time. Never translate user documents, keys or exports."""
from __future__ import annotations
import re

def rewrite(source,substitutions,label='string'):
    for rule in substitutions:
        original,new=rule[:2]
        n=source.count(original)
        if n<1 or (len(rule)>2 and n!=rule[2]):
            raise ValueError(f'Locale source drift in {label} near {original[:55]!r} ({n} matches)')
        source=source.replace(original,new)
    return source

def page(assets,rules,extra=None,theme='',script_names=()):
    """Generate a parallel HTML entry. JS logic and data that carry no copy stay shared."""
    text=assets['index.html'].decode('utf8')
    text,n=re.subn(r'(<html\b[^>]*lang=")zh(?:-CN|-Hans)?"',r'\1en"',text,count=1)
    if n!=1:raise ValueError('Missing locale marker in page shell')
    text=rewrite(text,rules,'index.html')
    for name in script_names:
        anchor='src="'+name+'"'
        rel='en-'+name
        if anchor not in text or rel not in assets:raise ValueError('Missing localized script '+rel)
        text=text.replace(anchor,'src="'+rel+'"')
    if extra:
        for name,substitutions in extra.items():
            rel='en-'+name
            if rel in assets or 'src="'+name+'"'not in text:raise ValueError('Unexpected script '+rel)
            assets[rel]=rewrite(assets[name].decode('utf-8'),substitutions,name).encode('utf-8')
            text=text.replace('src="'+name+'"','src="'+rel+'"')
    if theme:
        assets['locale.css']=theme.encode()
        text=text.replace('</head>','<link rel="stylesheet" href="locale.css"></head>')
    assets['en.html']=text.encode('utf8')
