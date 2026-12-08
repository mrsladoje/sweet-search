"""Flatten the MaxSim paper LaTeX into pandoc-friendly files for the MDPI Word build.

usage: prep.py PAPER_DIR OUT_DIR FIG_DIR

Resolves \\nm numbers (numbers.tex), the paper's own macros, the MDPI numbering of sections,
tables, figures and deviation items, and every \\ref, so pandoc sees only standard LaTeX.
Writes into OUT_DIR:
  body.tex          the main text, the appendices and \\cite commands for citeproc
  abstract.tex      the abstract
  availability.tex  the Availability paragraph (the Data Availability Statement), citations as URLs
  labels.json       label -> printed number (assemble.py uses it for the back matter)
  abstract.txt      the abstract as plain text (word count)
The LaTeX is the source of truth: nothing here adds or changes wording, except the MDPI forms of
headings, captions and cross-references.
"""
import json, os, re, sys

PAPER, OUT, FIG = sys.argv[1], sys.argv[2], sys.argv[3]

# markers that survive pandoc and are expanded in the docx post-processing (assemble.py)
LOSS_ON, LOSS_OFF = '\ue000', '\ue001'
IV_ON, IV_OFF = '\ue002', '\ue003'
TODO_ON, TODO_OFF = '\ue004', '\ue005'
HEAD = '\ue006'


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
        args = []
        if opt and j < len(s) and s[j] == '[':
            j = s.index(']', j) + 1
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
body = main[main.index('\\begin{document}') + 16:main.index('\\end{document}')]
body = body.replace('\\maketitle', '')
body = re.sub(r'\\bibliographystyle\{[^}]*\}|\\bibliography\{[^}]*\}', '', body)


def inline(s):
    s = re.sub(r'\\input\{sections/declarations(\.tex)?\}', '', s)  # arXiv back matter; the Word file has its own
    s = re.sub(r'\\input\{(sections/[^}]+)\}', lambda m: inline(strip_comments(read(m.group(1) + '.tex'))), s)
    return re.sub(r'\\inputtable\{(tables/[^}]+)\}', lambda m: strip_comments(read(m.group(1))), s)


body = inline(body)
# the appendix's own counter and macro definitions
body = re.sub(r'\\newcounter\{dev\}', '', body)
body = re.sub(r'\\newcommand\{\\dev\}\[1\]\{[^\n]*\n', '\n', body)

# ------------------------------------------------------------------ numbers
NT = read('numbers.tex')
nums = {}
for m in re.finditer(r'\\defnum\{([^}]*)\}\{', NT):
    nums[m.group(1)] = NT[m.end():brace(NT, m.end() - 1) - 1]
missing = set()


def nm(k):
    if k not in nums:
        missing.add(k)
        return TODO_ON + '??' + k + '??' + TODO_OFF
    return nums[k]


body = macro(body, 'nm', 1, nm)

# ------------------------------------------------------------------ macros
body = macro(body, 'rr', 3, lambda a, b, c: a + IV_ON + '[' + b + ', ' + c + ']' + IV_OFF)
body = macro(body, 'loss', 1, lambda a: LOSS_ON + a + LOSS_OFF)
body = macro(body, 'TODO', 1, lambda a: TODO_ON + '[TODO: ' + a + ']' + TODO_OFF)
body = macro(body, 'nolinkurl', 1, lambda a: '\\texttt{' + a + '}')
body = re.sub(r'\\sweet(?![A-Za-z])(\{\})?', 'sweet-maxsim', body)
body = re.sub(r'\\benchname(?![A-Za-z])(\{\})?', 'LIRK-Bench', body)
# data labels: previously examined, post hoc
body = re.sub(r'\\pe(?![A-Za-z])(\{\})?', '\\\\textsuperscript{∘}', body)
body = re.sub(r'\\ph(?![A-Za-z])(\{\})?', '\\\\textsuperscript{♯}', body)
body = body.replace('\\cmark', '✓').replace('\\xmark', '×')
body = re.sub(r'\\addlinespace(\[[^]]*\])?', '', body)
body = re.sub(r'\\setlength\{?\\[a-z]+\}?\{[^}]*\}', '', body)
body = re.sub(r'\\setlength\\[a-z]+\{[^}]*\}', '', body)
body = re.sub(r'\\addtocounter\{[^}]*\}\{[^}]*\}', '', body)
body = re.sub(r'\\(scriptsize|small|footnotesize|centering|noindent|FloatBarrier)(?![A-Za-z])', '', body)
body = re.sub(r'\\begin\{small\}|\\end\{small\}', '', body)
# superscript marks written in math ($^\\S$, $^\\diamond$): text superscripts (math fonts lack the glyphs)
body = re.sub(r'\$\^\{?\\(S|diamond)\}?\$', lambda m: '\\textsuperscript{' + {'S': '§', 'diamond': '◊'}[m.group(1)] + '}', body)
body = body.replace('$\\diamond$', '◊').replace('\\diamond', '◊')
# a lone < or > in math is text in Word (LibreOffice draws a lone math relation with a wrong glyph)
SIMPLE = {'>': '>', '<': '<'}


def simple_math(m):
    return SIMPLE.get(m.group(1).strip(), m.group(0))


assert '\\$' not in body
body = re.sub(r'\$([^$]*)\$', simple_math, body)   # pairs the dollars from left to right


# inside tables a signed number in math is plain text, as in the first Word version (its tables had
# text numbers): one font size per table, and the column widths count it
def table_numbers(m):
    return re.sub(r'\$([+-]?\d[\d.,]*)\$', r'\1', m.group(0))


body = re.sub(r'\\begin\{(tabular|longtable)\}.*?\\end\{\1\}', table_numbers, body, flags=re.S)
# tabularx and >{...} column specs: plain tabular with p{} columns
body = re.sub(r'>\{\\raggedright\\arraybackslash\}', '', body)
body = re.sub(r'\\begin\{tabularx\}\{\\linewidth\}\{([^}]*)\}',
              lambda m: '\\begin{tabular}{' + m.group(1).replace('X', 'p{0.4\\linewidth}') + '}', body)
body = body.replace('\\end{tabularx}', '\\end{tabular}')
body = re.sub(r'\\cmidrule\([lr]*\)\{[^}]*\}', '', body)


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


# longtable: drop the repeated head copy (pandoc would print both)
body = re.sub(r'\\toprule[^\n]*\n[^\n]*\n\\midrule\s*\\endfirsthead', '', body)
body = mark_head(body)
for sym, ch in [('\\ast', '*'), ('\\dagger', '†'), ('\\ddagger', '‡')]:
    body = body.replace('$^' + sym + '$', '\\textsuperscript{' + ch + '}').replace('$^{' + sym + '}$', '\\textsuperscript{' + ch + '}')
    body = body.replace('$' + sym + '$', ch)
body = body.replace('$\\times$', '×')
body = body.replace('\\S{}', '§').replace('$\\S$', '§')
body = re.sub(r'\\S(?![A-Za-z])', '§', body)
# description list -> itemize with bold labels
body = body.replace('\\begin{description}', '\\begin{itemize}').replace('\\end{description}', '\\end{itemize}')
body = re.sub(r'\\item\[([^\]]*)\]', r'\\item \\textbf{\1}', body)
# \paragraph{X} -> bold run-in
body = macro(body, 'paragraph', 1, lambda a: '\n\n\\textbf{' + a + '} ')

# ------------------------------------------------------------------ abstract
m = re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}', body, re.S)
abstract = m.group(1).replace('\\noindent', '')
body = body[:m.start()] + body[m.end():]

# ------------------------------------------------------------------ numbering (MDPI: "1.", "1.1.", "Appendix A.", Table A1)
labels = {}
# deviation items: \dev{label} prints the running number of the item
ndev = [0]


def dev(lab):
    ndev[0] += 1
    labels[lab] = str(ndev[0])
    return str(ndev[0])


body = macro(body, 'dev', 1, dev)
# numbered equations: \label{eq:x} in a display prints its number as a tag (LaTeX numbers them 1, 2, ...)
neq = [0]


def eqlabel(m):
    neq[0] += 1
    labels[m.group(1)] = str(neq[0])
    return '\\qquad (' + str(neq[0]) + ')'


body = re.sub(r'\\label\{(eq:[^}]*)\}', eqlabel, body)


def split_align(m):
    # Word: one display equation per row, without the alignment marks of align
    rows = [r.replace('&', '').strip() for r in re.split(r'\\\\\s*\n', m.group(1)) if r.strip()]
    return '\n'.join('\\[' + r + '\\]' for r in rows)


body = re.sub(r'\\begin\{align\}(.*?)\\end\{align\}', split_align, body, flags=re.S)
sec = sub = subsub = 0
appendix = False
tab = fig = 0
env, last = [], None
ntab_main = nfig_main = 0
tok = re.compile(r'\\(section|subsection|subsubsection)\*?\{|\\appendix(?![A-Za-z])|'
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
        title = body[m.end():e - 1]
        pos = e
        kind = m.group(1)
        if kind == 'section':
            sec += 1
            sub = subsub = 0
            num = chr(64 + sec) if appendix else str(sec)
            last = ('Appendix ' + num) if appendix else num
            out.append('\\section*{' + (('Appendix ' + num + '. ') if appendix else (num + '. ')) + title + '}')
        elif kind == 'subsection':
            sub += 1
            subsub = 0
            num = (chr(64 + sec) if appendix else str(sec)) + '.' + str(sub)
            last = ('Appendix ' + num) if appendix else num
            out.append('\\subsection*{' + num + '. ' + title + '}')
        else:
            subsub += 1
            num = (chr(64 + sec) if appendix else str(sec)) + '.' + str(sub) + '.' + str(subsub)
            last = num
            out.append('\\subsubsection*{' + num + '. ' + title + '}')
    elif g.startswith('\\appendix'):
        appendix = True
        sec = 0
        ntab_main, nfig_main = tab, fig
    elif m.group(2):
        env.append(m.group(2))
        out.append(g)
    elif m.group(3):
        env.pop()
        out.append(g)
    elif g.startswith('\\caption'):
        if env[-1] == 'figure':
            fig += 1
            n = ('A' if appendix else '') + str(fig if not appendix else fig - nfig_main)
            name = 'Figure ' + n
        else:
            tab += 1
            n = ('A' if appendix else '') + str(tab if not appendix else tab - ntab_main)
            name = 'Table ' + n
        last = n
        out.append('\\caption{\\textbf{' + name + '.} ')
    else:
        labels[m.group(4)] = last
out.append(body[pos:])
body = ''.join(out)

unresolved = set()


def ref(k):
    if k not in labels:
        unresolved.add(k)
        return '??'
    v = labels[k]
    # "Appendix~\ref{app:x}" in the text already says Appendix
    return v.replace('Appendix ', '') if k.startswith('app:') else v


body = macro(body, 'ref', 1, ref)
abstract = macro(abstract, 'ref', 1, ref)

# figures -> PNG
body = re.sub(r'\\includegraphics\[([^\]]*)\]\{figures/([^}.]+)\.pdf\}',
              lambda m: '\\includegraphics[' + m.group(1) + ']{' + os.path.join(FIG, m.group(2) + '.png') + '}', body)

# ------------------------------------------------------------------ the Availability paragraph (Data Availability Statement)
m = re.search(r'\\textbf\{Availability\.\}\s*(.*?)(?=\n\s*\n|\\section|\\appendix|$)', body, re.S)
availability = m.group(1).strip()
bib = read('refs.bib') + '\n' + read('refs-own.bib')


def url_of(keys):
    urls = []
    for k in keys.split(','):
        e = bib[bib.index('{' + k.strip() + ','):]
        e = e[:e.index('\n}')]
        u = re.search(r'\\url\{([^}]*)\}|url\s*=\s*\{([^}]*)\}', e)
        urls.append(u.group(1) or u.group(2))
    return '(\\url{' + '}; \\url{'.join(urls) + '})'


availability = macro(availability, 'cite', 1, url_of)
availability = availability.replace('~(', ' (')

for name, txt in [('body.tex', body), ('abstract.tex', abstract), ('availability.tex', availability)]:
    with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
        f.write(txt)
with open(os.path.join(OUT, 'labels.json'), 'w') as f:
    json.dump(labels, f, indent=1)
plain = re.sub(r'\\[A-Za-z]+\*?(\[[^]]*\])?', ' ', abstract)
plain = re.sub(r'[{}$~]', ' ', plain).replace(TODO_ON, '').replace(TODO_OFF, '')
with open(os.path.join(OUT, 'abstract.txt'), 'w') as f:
    f.write(' '.join(plain.split()) + '\n')

print('missing numbers:', sorted(missing))
print('unresolved refs:', sorted(unresolved))
print('labels:', len(labels), 'tables', tab, 'figures', fig, 'deviation items', ndev[0])
if missing or unresolved:
    sys.exit(1)
