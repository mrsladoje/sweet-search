"""Flatten the LaTeX of the ANN paper into pandoc-friendly LaTeX for the MDPI Word file.

usage: prep.py DRAFT_DIR OUT_DIR FIG_DIR
Reads main.tex, sections/, tables/ and numbers.tex of DRAFT_DIR. Resolves \\nm numbers, the table wrappers of
sections/tables-results.tex, the paper's macros (\\rr, \\rb, \\loss, \\X, \\us, \\fr, \\sweet, \\TODO), section,
table and figure numbering in MDPI style, lemmas, propositions and proofs (MDPI theorem and proof styles), and \\ref, so that pandoc sees only standard LaTeX. Writes body.tex,
abstract.tex, title.txt and availability.tex (the text of the Availability section, for the Data Availability
Statement) into OUT_DIR; figures are referenced as FIG_DIR/<name>.png.
Characters U+E000..U+E009 are markers that pandoc keeps and assemble.py expands (see the constants below).
"""
import os, re, sys

PAPER, OUT, FIG = sys.argv[1], sys.argv[2], sys.argv[3]

# markers that survive pandoc and are expanded in the docx post-processing (assemble.py has the same list)
LOSS_ON, LOSS_OFF = '\ue000', '\ue001'   # \loss: bold dark red
IV_ON, IV_OFF = '\ue002', '\ue003'       # second line of a table cell (interval or bound), smaller
TODO_ON, TODO_OFF = '\ue004', '\ue005'   # \TODO: red bold on yellow
HEAD = '\ue006'                          # last header row of a table
BOX = '\ue007'                           # paragraph inside the boxed glossary
APP = '\ue008'                           # start of the appendices
AVAIL = '\ue009'                         # the Availability text, repeated after the appendices
THM = '\ue00a'                           # paragraph of a lemma or proposition (MDPI_8.2_theorem)
PRF = '\ue00b'                           # paragraph of a proof (MDPI_8.3_proof)


def read(p):
    with open(os.path.join(PAPER, p), encoding='utf-8') as f:
        return f.read()


def brace(s, i):
    """s[i] == '{'; return the index after the matching '}'."""
    assert s[i] == '{', (s[i:i + 40])
    depth, j = 0, i
    while j < len(s):
        c = s[j]
        if c == '\\':
            j += 2
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise ValueError('unbalanced')


def macro(s, name, nargs, fn, opt=False):
    """Replace \\name{a}{b}... with fn(args)."""
    pat = re.compile(r'\\' + name + r'(?![A-Za-z])')
    out, pos = [], 0
    while True:
        m = pat.search(s, pos)
        if not m:
            break
        j = m.end()
        if opt and j < len(s) and s[j] == '[':
            j = s.index(']', j) + 1
        args = []
        for _ in range(nargs):
            while s[j] in ' \n':
                j += 1
            e = brace(s, j)
            args.append(s[j + 1:e - 1])
            j = e
        out.append(s[pos:m.start()])
        out.append(fn(*args))
        pos = j
    out.append(s[pos:])
    return ''.join(out)


def strip_comments(s):
    return re.sub(r'(?<!\\)%.*', '', s)


# ------------------------------------------------------------------ flatten
main = strip_comments(read('main.tex'))
title = re.search(r'\\title\{(.*?)\}\s*\\author', main, re.S).group(1)
title = re.sub(r'\\\\\s*', ' ', title).strip()
body = main[main.index('\\begin{document}') + 16:main.index('\\end{document}')]
body = body.replace('\\maketitle', '')
body = re.sub(r'\\bibliographystyle\{[^}]*\}|\\bibliography\{[^}]*\}', '', body)
body = body.replace('\\appendix', '\\appendix\n\n' + APP + '\n\n', 1)


def inline(s):
    s = re.sub(r'\\input\{sections/declarations(\.tex)?\}', '', s)  # arXiv back matter; the Word file has its own
    s = re.sub(r'\\input\{(sections/[^}.]+)(\.tex)?\}', lambda m: inline(strip_comments(read(m.group(1) + '.tex'))), s)
    return re.sub(r'\\inputtable\{(tables/[^}]+)\}', lambda m: strip_comments(read(m.group(1))), s)


body = inline(body)

# table wrappers of sections/tables-results.tex: \newcommand{\name}[n]{% body}
wrappers = {}
tr = strip_comments(read('sections/tables-results.tex'))
for m in re.finditer(r'\\newcommand\{\\(\w+)\}\[(\d)\]\{', tr):
    e = brace(tr, m.end() - 1)
    wrappers[m.group(1)] = (int(m.group(2)), tr[m.end():e - 1])
for name, (n, tpl) in wrappers.items():
    def expand(*args, tpl=tpl):
        x = tpl
        for k, v in enumerate(args, 1):
            x = x.replace('#' + str(k), v)
        return inline(x)
    body = macro(body, name, n, expand)

# ------------------------------------------------------------------ numbers
nt = read('numbers.tex')
nums = {}
for m in re.finditer(r'\\defnum\{([^}]*)\}\{', nt):
    nums[m.group(1)] = nt[m.end():brace(nt, m.end() - 1) - 1]
missing = set()


def nm(k):
    if k not in nums:
        missing.add(k)
        return TODO_ON + '??' + k + '??' + TODO_OFF
    return nums[k]


body = macro(body, 'nm', 1, nm)
title = macro(title, 'nm', 1, nm)

# ------------------------------------------------------------------ macros of main.tex
body = macro(body, 'rr', 3, lambda a, b, c: a + IV_ON + '[' + b + ', ' + c + ']' + IV_OFF)
body = macro(body, 'rb', 2, lambda a, b: a + IV_ON + '≥ ' + b + IV_OFF)
body = macro(body, 'loss', 1, lambda a: LOSS_ON + a + LOSS_OFF)
body = macro(body, 'rotatebox', 2, lambda a, b: b)  # rotated column heads: upright in Word
body = re.sub(r'\\,\{\\tiny\s*(\([^{}]*\))\}', lambda m: IV_ON + m.group(1) + IV_OFF, body)  # '91 (1.000)': share on a second, smaller line
body = macro(body, 'TODO', 1, lambda a: TODO_ON + '[TODO: ' + a + ']' + TODO_OFF)
body = re.sub(r'\\sweet(?![A-Za-z])(\{\})?', 'sweet-ANN', body)
body = re.sub(r'\\fr(?![A-Za-z])(\{\})?', 'f', body)
body = re.sub(r'\\us(?![A-Za-z])(\{\})?', 'µs', body)
body = re.sub(r'\\X(?![A-Za-z])(\{\})?', '×', body)
body = body.replace('\\allowbreak', '').replace('\\raggedright', '').replace('\\par}', '}')
body = re.sub(r'\\(cmidrule)(\([^)]*\))?\{[^}]*\}', '', body)
body = re.sub(r'\\addlinespace(\[[^]]*\])?', '', body)
body = re.sub(r'\\setlength\{?\\[a-z]+\}?\{[^}]*\}', '', body)
body = re.sub(r'\\(vspace|hspace)\*?\{[^}]*\}', '', body)
body = re.sub(r'\\(scriptsize|small|footnotesize|centering|noindent|FloatBarrier)(?![A-Za-z])', '', body)
body = re.sub(r'\\begin\{small\}|\\end\{small\}', '', body)
for sym, ch in [('\\ast', '*'), ('\\dagger', '†'), ('\\ddagger', '‡')]:
    body = body.replace('$^' + sym + '$', '\\textsuperscript{' + ch + '}').replace('$^{' + sym + '}$', '\\textsuperscript{' + ch + '}')
body = body.replace('$\\times$', '×')
# powers of ten in p-values as text with a superscript (Word and LibreOffice render them alike)
sup = lambda e: '\\textsuperscript{' + e.replace('-', '−') + '}'
body = re.sub(r'\$<\s*10\^\{(-?\d+)\}\$', lambda m: '<10' + sup(m.group(1)), body)
body = re.sub(r'\$([\d.]+)\\times\s*10\^\{(-?\d+)\}\$', lambda m: m.group(1) + '×10' + sup(m.group(2)), body)
# \paragraph{X} -> bold run-in heading
body = macro(body, 'paragraph', 1, lambda a: '\n\n\\textbf{' + a + '} ')
# the boxed glossary (Units and notation): mark its paragraphs, keep the line break as a paragraph break
m = re.search(r'\\begin\{center\}\s*\\fbox\{\\begin\{minipage\}\{[^}]*\}(.*?)\\end\{minipage\}\}\s*\\end\{center\}', body, re.S)
if m:
    parts = [p.strip() for p in re.split(r'\\\\\[[^]]*\]|\\\\', m.group(1)) if p.strip()]
    body = body[:m.start()] + '\n\n' + '\n\n'.join(BOX + p for p in parts) + '\n\n' + body[m.end():]


# mark the last header row of every table (the row before the first \midrule)
def mark_head(t):
    out, pos = [], 0
    for m in re.finditer(r'\\toprule(.*?)\\midrule', t, re.S):
        seg = m.group(1)
        k = seg.rfind('\\\\', 0, len(seg.rstrip()) - 2)
        cut = m.start(1) + (k + 2 if k >= 0 else 0)
        out.append(t[pos:cut]); out.append(HEAD); pos = cut
    out.append(t[pos:])
    return ''.join(out)


# a table float with two tabulars (Table of the mechanism, parts a and b) -> two floats, the caption on the first
def split_tables(t):
    def one(m):
        env = m.group(0)
        tabs = list(re.finditer(r'\\begin\{(tabular|tabularx)\}', env))
        if len(tabs) < 2:
            return env
        k = tabs[1].start()
        return env[:k] + '\\end{table}\n\n\\begin{table}\n' + env[k:]
    return re.sub(r'\\begin\{table\}.*?\\end\{table\}', one, t, flags=re.S)


body = split_tables(body)
body = mark_head(body)

# ------------------------------------------------------------------ abstract
m = re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}', body, re.S)
abstract = m.group(1)
body = body[:m.start()] + body[m.end():]

# ------------------------------------------------------------------ lemmas, propositions and proofs (amsthm)
# One shared counter, as in main.tex and as MDPI asks (Lemma 1, Proposition 2). Their labels resolve to the number.
thm_labels = {}
thm_n = 0


def thm_env(m):
    global thm_n
    thm_n += 1
    kind, name, text = m.group(1), m.group(2), m.group(3)
    lab = re.search(r'\\label\{([^}]*)\}', text)
    if lab:
        thm_labels[lab.group(1)] = str(thm_n)
        text = text.replace(lab.group(0), '')
    head = '\\textbf{%s %d}' % (kind.capitalize(), thm_n) + (' (%s)' % name if name else '') + '\\textbf{.} '
    paras = [p.strip() for p in re.split(r'\n\s*\n', text.strip()) if p.strip()]
    return '\n\n' + '\n\n'.join(THM + (head if i == 0 else '') + p for i, p in enumerate(paras)) + '\n\n'


body = re.sub(r'\\begin\{(lemma|proposition)\}(?:\[([^\]]*)\])?(.*?)\\end\{\1\}', thm_env, body, flags=re.S)


def proof_env(m):
    paras = [p.strip() for p in re.split(r'\n\s*\n', m.group(1).strip()) if p.strip()]
    paras[-1] += ' $\\square$'
    return '\n\n' + '\n\n'.join(PRF + ('\\textit{Proof.} ' if i == 0 else '') + p for i, p in enumerate(paras)) + '\n\n'


body = re.sub(r'\\begin\{proof\}(.*?)\\end\{proof\}', proof_env, body, flags=re.S)

# ------------------------------------------------------------------ numbering (MDPI: 1. / 1.1. / Appendix A / A.1 / Table A1)
labels = {}
sec = sub = subsub = 0
appendix = False
tab = fig = 0
env = []
last = None
tok = re.compile(r'\\(section|subsection|subsubsection)\*?\{|' + APP + r'|'
                 r'\\begin\{(table|figure|longtable)\}|\\end\{(table|figure|longtable)\}|'
                 r'\\caption\{|\\label\{([^}]*)\}')
out, pos = [], 0
for m in tok.finditer(body):
    if m.start() < pos:
        continue
    out.append(body[pos:m.start()])
    pos = m.end()
    g = m.group(0)
    if m.group(1):
        e = brace(body, m.end() - 1)
        ttl = body[m.end():e - 1]
        pos = e
        kind = m.group(1)
        if kind == 'section':
            sec += 1; sub = subsub = 0
            num = chr(64 + sec) if appendix else str(sec)
            last = ('Appendix ' + num) if appendix else num
            out.append('\\section*{' + (('Appendix ' + num + '. ') if appendix else (num + '. ')) + ttl + '}')
        elif kind == 'subsection':
            sub += 1; subsub = 0
            num = (chr(64 + sec) if appendix else str(sec)) + '.' + str(sub)
            last = ('Appendix ' + num) if appendix else num
            out.append('\\subsection*{' + num + '. ' + ttl + '}')
        else:
            subsub += 1
            num = (chr(64 + sec) if appendix else str(sec)) + '.' + str(sub) + '.' + str(subsub)
            last = num
            out.append('\\subsubsection*{' + num + '. ' + ttl + '}')
    elif g == APP:
        appendix = True; sec = 0; tab = fig = 0
        out.append(g)
    elif m.group(2):
        env.append(m.group(2)); out.append(g)
    elif m.group(3):
        env.pop(); out.append(g)
    elif g.startswith('\\caption'):
        if env[-1] == 'figure':
            fig += 1; n = ('A' if appendix else '') + str(fig); name = 'Figure ' + n
        else:
            tab += 1; n = ('A' if appendix else '') + str(tab); name = 'Table ' + n
        last = n
        out.append('\\caption{\\textbf{' + name + '.} ')
    else:
        labels[m.group(4)] = last  # resolved as text below; pandoc gets no label
out.append(body[pos:])
body = ''.join(out)
labels.update(thm_labels)

unresolved = set()


def ref(k):
    if k not in labels:
        unresolved.add(k)
        return TODO_ON + '??' + TODO_OFF
    v = labels[k]
    return v.replace('Appendix ', '') if k.startswith('app:') else v  # the text already says "Appendix~\ref{...}"


body = macro(body, 'ref', 1, ref)
abstract = macro(abstract, 'ref', 1, ref)
for x in ('sweet', 'fr', 'us', 'X', 'nm', 'rr', 'rb', 'loss', 'TODO', 'inputtable', 'input', 'ref'):  # every macro resolved
    assert not re.search(r'\\' + x + r'(?![A-Za-z])', abstract + body), x

# figures -> PNG
body = re.sub(r'\\includegraphics\[([^\]]*)\]\{figures/([^}.]+)\.pdf\}',
              lambda m: '\\includegraphics[' + m.group(1) + ']{' + os.path.join(FIG, m.group(2) + '.png') + '}', body)

# the Availability section, for the Data Availability Statement of the back matter
m = re.search(r'\\subsection\*\{[\d.]+ Availability\}(.*?)(?=\\section\*|\\appendix|' + APP + ')', body, re.S)
availability = m.group(1).strip() if m else ''

# the Availability text again after the appendices, behind a marker, so that citeproc numbers its citations as in the
# body; assemble.py moves it into the Data Availability Statement
body = body + '\n\n' + AVAIL + '\n\n' + availability + '\n'
for name, txt in [('body.tex', body), ('abstract.tex', abstract), ('availability.tex', availability), ('title.txt', title)]:
    with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
        f.write(txt)

print('missing numbers:', sorted(missing))
print('unresolved refs:', sorted(unresolved))
print('labels:', len(labels), '; main text sections', max(int(v) for v in labels.values() if v and v.isdigit()),
      '; appendix tables', tab, 'figures', fig)
if missing or unresolved:
    sys.exit(1)
