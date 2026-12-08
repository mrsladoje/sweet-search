"""Adapt refs.bib for the MDPI CSL (pandoc --citeproc).

usage: bibfix.py IN.bib OUT.bib
- booktitle without a leading 'Proceedings of the' (the CSL adds 'In Proceedings of the')
- \\url in howpublished -> url field (dropped from howpublished when the entry already has a url)
- 'accessed YYYY-MM-DD' in a note -> urldate (MDPI prints '(accessed on D Month YYYY)')
- an arXiv preprint (@misc with eprint, no journal) -> @article in journal 'arXiv' with pages 'arXiv:<id>' (MDPI style)
- @misc with a url and no eprint -> @online (the CSL prints 'Available online: URL')
"""
import re, sys

s = open(sys.argv[1], encoding='utf-8').read()
s = re.sub(r'^\s*%.*$', '', s, flags=re.M)
s = re.sub(r'(booktitle\s*=\s*\{)Proceedings of the ', r'\1', s)
out = []
for e in re.split(r'(?=^@)', s, flags=re.M):
    m = re.search(r'howpublished\s*=\s*\{(.*)\},?\s*$', e, re.M)
    if m and '\\url{' in m.group(1):
        url = re.search(r'\\url\{([^}]*)\}', m.group(1)).group(1)
        rest = re.sub(r',?\s*\\url\{[^}]*\}', '', m.group(1)).strip(' ,')
        has_url = re.search(r'^\s*url\s*=', e, re.M)
        repl = ('howpublished = {%s},' % rest if rest else '') + ('' if has_url else ('\n  ' if rest else '') + 'url = {%s},' % url)
        e = e[:m.start()] + repl + e[m.end():]
    m = re.search(r'[Aa]ccessed (\d{4}-\d{2}-\d{2})', e)
    if m and 'urldate' not in e:
        e = re.sub(r';?\s*[Aa]ccessed \d{4}-\d{2}-\d{2}\.?', '', e)
        e = e.rstrip().rstrip('}').rstrip().rstrip(',') + ',\n  urldate = {%s}\n}\n\n' % m.group(1)
    e = re.sub(r'note\s*=\s*\{\s*\},?\n?', '', e)
    if e.startswith('@misc') and 'eprint' in e and not re.search(r'^\s*(journal|booktitle)\s*=', e, re.M):
        ep = re.search(r'eprint\s*=\s*\{([^}]*)\}', e).group(1)
        e = '@article' + e[5:]
        e = e.rstrip().rstrip('}').rstrip().rstrip(',') + ',\n  journal = {arXiv},\n  pages = {arXiv:%s}\n}\n\n' % ep
    if e.startswith('@misc') and re.search(r'^\s*url\s*=', e, re.M) and 'eprint' not in e:
        e = '@online' + e[5:]
    out.append(e)
open(sys.argv[2], 'w', encoding='utf-8').write(''.join(out))
