"""Move the pandoc output into the MDPI Algorithms template.

usage: assemble.py TEMPLATE_DIR BODY_DIR ABSTRACT_DIR AVAILABILITY_DIR LABELS_JSON OUT_DIR
Each *_DIR is an unzipped docx made by pandoc from prep.py's output; OUT_DIR is a copy of
TEMPLATE_DIR (the unzipped MDPI Algorithms template) that is rewritten. The formatting is that of
the template and of the first Word version of this paper (Downloads/MaxSim-LIRK-Bench-Algorithms.docx,
built by the same code): only the content changes. The text comes from the LaTeX; the strings
below are the MDPI front and back matter that the LaTeX does not hold.
"""
import html, json, os, re, shutil, sys

TPL, BODY, ABS, AVAIL, LABELS, OUT = sys.argv[1:7]
LAB = json.load(open(LABELS))

LOSS_ON, LOSS_OFF, IV_ON, IV_OFF, TODO_ON, TODO_OFF, HEAD = (chr(0xE000 + i) for i in range(7))
FULL_W, MAIN_W, IND = 10466, 7858, 2608


def rd(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def wr(p, s):
    with open(p, 'w', encoding='utf-8') as f:
        f.write(s)


def children(body):
    """Split the inside of <w:body> into top-level elements."""
    out, i = [], 0
    tag = re.compile(r'<(/?)(w:p|w:tbl|w:sdt|w:sectPr|w:bookmarkStart|w:bookmarkEnd)(?=[\s>/])[^>]*?(/?)>')
    while True:
        m = tag.search(body, i)
        if not m:
            break
        name = m.group(2)
        if m.group(3) == '/':
            out.append(body[m.start():m.end()])
            i = m.end()
            continue
        depth, j = 0, m.start()
        same = re.compile(r'<(/?)' + name + r'(?=[\s>/])[^>]*?(/?)>')
        for mm in same.finditer(body, m.start()):
            if mm.group(2) == '/':
                continue
            depth += -1 if mm.group(1) else 1
            if depth == 0:
                j = mm.end()
                break
        out.append(body[m.start():j])
        i = j
    return out


def text(x):
    return html.unescape(''.join(re.findall(r'<w:t(?:\s[^>]*)?>([^<]*)</w:t>', x)))


def textm(x):
    """Text of runs and of math runs (column widths must count both)."""
    return html.unescape(''.join(re.findall(r'<[wm]:t(?:\s[^>]*)?>([^<]*)</[wm]:t>', x)))


def esc(s):
    return html.escape(s, quote=False)


def run(t, rpr=''):
    return '<w:r>' + ('<w:rPr>' + rpr + '</w:rPr>' if rpr else '') + '<w:t xml:space="preserve">' + esc(t) + '</w:t></w:r>'


def para(style, inner, ppr_extra=''):
    return '<w:p><w:pPr><w:pStyle w:val="' + style + '"/>' + ppr_extra + '</w:pPr>' + inner + '</w:p>'


def keep_ppr(p, inner):
    m = re.match(r'(<w:p(?:\s[^>]*)?>)(\s*<w:pPr>.*?</w:pPr>)?', p, re.S)
    return m.group(1) + (m.group(2) or '') + inner + '</w:p>'


TODO_RPR = '<w:b/><w:color w:val="FF0000"/><w:highlight w:val="yellow"/>'


def todo(t):
    return run('[TODO: ' + t + ']', TODO_RPR)


# ------------------------------------------------------------------ markers in runs
def add_rpr(rpr_xml, extra):
    """Merge extra rPr children into an existing <w:rPr>...</w:rPr> (or '')."""
    inner = re.sub(r'^<w:rPr>|</w:rPr>$', '', rpr_xml or '')
    for tagname in re.findall(r'<(w:[A-Za-z]+)', extra):
        inner = re.sub(r'<' + tagname + r'(\s[^>]*)?/>', '', inner)
    return '<w:rPr>' + inner + extra + '</w:rPr>'


def expand_markers(par, sz_iv):
    if not any(chr(0xE000 + i) in par for i in range(6)):
        return par
    state = {'loss': False, 'iv': False, 'todo': False}

    def fix(m):
        r = m.group(0)
        mt = re.match(r'<w:r>(<w:rPr>.*?</w:rPr>)?<w:t(?:\s[^>]*)?>([^<]*)</w:t></w:r>$', r, re.S)
        if not mt:
            return r
        rpr, t = mt.group(1) or '', html.unescape(mt.group(2))
        out, buf = [], ''

        def flush():
            nonlocal buf
            if not buf:
                return
            extra = ''
            if state['loss']:
                extra += '<w:b/><w:color w:val="A60000"/>'
            if state['iv']:
                extra += '<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (sz_iv, sz_iv)
            if state['todo']:
                extra += TODO_RPR
            out.append(run(buf, add_rpr(rpr, extra)[7:-8] if extra else rpr[7:-8] if rpr else ''))
            buf = ''
        for c in t:
            if c in (LOSS_ON, LOSS_OFF, IV_ON, IV_OFF, TODO_ON, TODO_OFF):
                flush()
                if c == IV_ON:
                    out.append('<w:r><w:br/></w:r>')
                state[{LOSS_ON: 'loss', LOSS_OFF: 'loss', IV_ON: 'iv', IV_OFF: 'iv', TODO_ON: 'todo', TODO_OFF: 'todo'}[c]] = c in (LOSS_ON, IV_ON, TODO_ON)
            else:
                buf += c
        flush()
        return ''.join(out)
    return re.sub(r'<w:r>.*?</w:r>', fix, par, flags=re.S)


def math_size(x, sz):
    rp = '<w:rPr><w:sz w:val="%d"/><w:szCs w:val="%d"/></w:rPr>' % (sz, sz)
    x = re.sub(r'<m:r>(<m:rPr>.*?</m:rPr>)?(?!<w:rPr>)', lambda m: '<m:r>' + (m.group(1) or '') + rp, x, flags=re.S)
    return x


def fix_run_styles(x):
    x = x.replace('<w:rStyle w:val="VerbatimChar" />', '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New"/><w:sz w:val="18"/>')
    return x


# ------------------------------------------------------------------ relationships / media
tpl_rels_p = os.path.join(OUT, 'word/_rels/document.xml.rels')
tpl_rels = rd(tpl_rels_p)
new_rels = []
os.makedirs(os.path.join(OUT, 'word/media'), exist_ok=True)


def import_rels(srcdir, prefix):
    rels = rd(os.path.join(srcdir, 'word/_rels/document.xml.rels'))
    mapping = {}
    for m in re.finditer(r'<Relationship ([^>]*)/>', rels):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        typ = a['Type'].rsplit('/', 1)[-1]
        if typ not in ('image', 'hyperlink'):
            continue
        nid = prefix + a['Id']
        mapping[a['Id']] = nid
        if typ == 'image':
            src = os.path.join(srcdir, 'word', a['Target'])
            name = prefix + os.path.basename(a['Target'])
            shutil.copy(src, os.path.join(OUT, 'word/media', name))
            new_rels.append('<Relationship Id="%s" Type="%s" Target="media/%s"/>' % (nid, a['Type'], name))
        else:
            new_rels.append('<Relationship Id="%s" Type="%s" Target="%s" TargetMode="External"/>' % (nid, a['Type'], a['Target']))
    return mapping


def remap(x, mapping):
    return re.sub(r'r:(id|embed)="([^"]+)"', lambda m: 'r:%s="%s"' % (m.group(1), mapping.get(m.group(2), m.group(2))), x)


# ------------------------------------------------------------------ numbering for restarted lists
num_xml_p = os.path.join(OUT, 'word/numbering.xml')
num_xml = rd(num_xml_p)
new_nums = []
next_num = [900]


def new_decimal_num():
    n = next_num[0]
    next_num[0] += 1
    new_nums.append('<w:num w:numId="%d"><w:abstractNumId w:val="5"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>' % n)
    return n


def pandoc_list_kinds(srcdir):
    n = rd(os.path.join(srcdir, 'word/numbering.xml'))
    absfmt = dict(re.findall(r'<w:abstractNum [^>]*w:abstractNumId="(\d+)".*?<w:numFmt w:val="([^"]+)"', n, re.S))
    return {num: absfmt[a] for num, a in re.findall(r'<w:num w:numId="(\d+)"[^>]*>\s*<w:abstractNumId w:val="(\d+)"', n)}


# ------------------------------------------------------------------ tables
def table_xml(t, ncaption_full):
    rows = re.findall(r'<w:tr(?:\s[^>]*)?>.*?</w:tr>', t, re.S)
    grid = [int(g) for g in re.findall(r'<w:gridCol w:w="(\d+)"', t)]
    ncol = len(grid)
    full = ncol >= 6 or ncaption_full
    width = FULL_W if full else MAIN_W
    small = ncol >= 7
    body_sz = 15 if ncol >= 11 else 16 if small else 18
    # header rows: up to the last row holding the marker
    head_n = 0
    for k, r in enumerate(rows[:6]):
        if HEAD in r:
            head_n = k + 1
    if head_n == 0:
        head_n = sum(1 for r in rows if 'tblHeader' in r) or 1
    # column widths from text length (spanned cells ignored)
    need = [3] * ncol
    minword = [3] * ncol
    for ri, r in enumerate(rows):
        cells = re.findall(r'<w:tc>.*?</w:tc>', r, re.S)
        c = 0
        for cell in cells:
            span = int((re.findall(r'<w:gridSpan w:val="(\d+)"', cell) or ['1'])[0])
            if span == 1 and c < ncol:
                tx = textm(cell).replace(HEAD, '')
                parts = tx.split(IV_ON)
                tx = parts[0]
                ivlen = int(0.8 * len(parts[1].replace(IV_OFF, ''))) if len(parts) > 1 else 0
                L = max(len(tx) + 4 * cell.count('<m:r>') // 3, ivlen)
                words = max([len(w) for w in tx.split()] + [ivlen // 2 + 1] if ivlen else [len(w) for w in tx.split()] or [1])
                need[c] = max(need[c], min(L, 60), words + 1)
                minword[c] = max(minword[c], min(words, 16) * (1.15 if HEAD in r or 'tblHeader' in r else 1))
            c += span
    char_tw = body_sz * 5.6
    minw = [int(mw * char_tw + 110) for mw in minword]
    if sum(minw) > width:
        minw = [int(x * width / sum(minw)) for x in minw]
    rest = width - sum(minw)
    tn = sum(need)
    w = [int(m + rest * n / tn) for m, n in zip(minw, need)]
    w[-1] += width - sum(w)
    out = ['<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/>' % width,
           '<w:tblInd w:w="%d" w:type="dxa"/>' % (0 if full else IND),
           '<w:tblBorders><w:top w:val="single" w:sz="8" w:space="0" w:color="auto"/><w:bottom w:val="single" w:sz="8" w:space="0" w:color="auto"/></w:tblBorders>',
           '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="45" w:type="dxa"/><w:right w:w="45" w:type="dxa"/></w:tblCellMar>',
           '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr><w:tblGrid>']
    out += ['<w:gridCol w:w="%d"/>' % x for x in w]
    out.append('</w:tblGrid>')
    for k, r in enumerate(rows):
        is_head = k < head_n
        last_head = k == head_n - 1
        cells = re.findall(r'<w:tc>.*?</w:tc>', r, re.S)
        tr = ['<w:tr>' + ('<w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' if is_head else '<w:trPr><w:cantSplit/></w:trPr>')]
        c = 0
        for cell in cells:
            span = int((re.findall(r'<w:gridSpan w:val="(\d+)"', cell) or ['1'])[0])
            cw = sum(w[c:c + span])
            c += span
            tcpr = '<w:tcW w:w="%d" w:type="dxa"/>' % cw
            if span > 1:
                tcpr += '<w:gridSpan w:val="%d"/>' % span
            if last_head:
                tcpr += '<w:tcBorders><w:bottom w:val="single" w:sz="4" w:space="0" w:color="auto"/></w:tcBorders>'
            elif is_head and span > 1 and text(cell).strip():
                tcpr += '<w:tcBorders><w:bottom w:val="single" w:sz="2" w:space="0" w:color="auto"/></w:tcBorders>'
            tcpr += '<w:vAlign w:val="center"/>'
            pars = re.findall(r'<w:p>.*?</w:p>|<w:p\s[^>]*>.*?</w:p>', cell, re.S)
            newp = []
            for p in pars:
                jc = (re.findall(r'<w:jc w:val="([^"]+)"', p) or ['left'])[0]
                inner = re.sub(r'^<w:p(?:\s[^>]*)?>(\s*<w:pPr>.*?</w:pPr>)?', '', p, flags=re.S)[:-6]
                inner = inner.replace(HEAD, '')
                rpr = '<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (body_sz, body_sz) + ('<w:b/>' if is_head else '')
                inner = re.sub(r'<w:r>(?!<w:rPr>)', '<w:r><w:rPr></w:rPr>', inner)
                inner = re.sub(r'<w:r><w:rPr>(.*?)</w:rPr>', lambda m: '<w:r>' + add_rpr('<w:rPr>' + m.group(1) + '</w:rPr>', rpr), inner, flags=re.S)
                inner = math_size(inner, body_sz)
                inner = expand_markers(inner, max(11, body_sz - 3))
                newp.append('<w:p><w:pPr><w:pStyle w:val="MDPI42tablebody"/><w:spacing w:line="240" w:lineRule="auto"/><w:jc w:val="%s"/></w:pPr>%s</w:p>' % (jc, inner))
            if not newp:
                newp = ['<w:p><w:pPr><w:pStyle w:val="MDPI42tablebody"/></w:pPr></w:p>']
            tr.append('<w:tc><w:tcPr>' + tcpr + '</w:tcPr>' + ''.join(newp) + '</w:tc>')
        tr.append('</w:tr>')
        out.append(''.join(tr))
    out.append('</w:tbl>')
    return ''.join(out), full


# ------------------------------------------------------------------ convert pandoc body
def convert(srcdir, prefix):
    mapping = import_rels(srcdir, prefix)
    kinds = pandoc_list_kinds(srcdir)
    d = rd(os.path.join(srcdir, 'word/document.xml'))
    inner = d[d.index('<w:body>') + 8:d.rindex('</w:body>')]
    els = children(inner)
    out = []
    cur_list, cur_num = None, None
    pending_caption = None
    docpr = [7000]

    def nid(m):
        docpr[0] += 1
        return 'id="%d"' % docpr[0]
    bib = False
    for e in els:
        if e.startswith('<w:sectPr'):
            continue
        if e.startswith('<w:bookmark'):
            continue
        e = remap(e, mapping)
        e = fix_run_styles(e)
        e = re.sub(r'<w:bookmark(Start|End)[^>]*/>', '', e)
        if e.startswith('<w:tbl'):
            e = re.sub(r'<w:tblCaption [^>]*/>', '', e)
            ncols = len(re.findall(r'<w:gridCol ', e))
            t, full = table_xml(e, False)
            if pending_caption is not None:
                cap = pending_caption
                if full:
                    cap = cap.replace('<w:keepNext/>', '<w:keepNext/><w:ind w:left="0"/>')   # schema order: keepNext before ind
                out.append(cap)
                pending_caption = None
            out.append(t)
            cur_list = None
            continue
        if pending_caption is not None:
            out.append(pending_caption)
            pending_caption = None
        st = (re.findall(r'<w:pStyle w:val="([^"]+)"', e[:300]) or ['Normal'])[0]
        numid = re.findall(r'<w:numId w:val="(\d+)"', e[:600])
        body = re.sub(r'^<w:p(?:\s[^>]*)?>(\s*<w:pPr>.*?</w:pPr>)?', '', e, flags=re.S)[:-6]
        body = expand_markers(body, 16)
        if st == 'Bibliography':
            # drop the CSL "1.<tab>" label: MDPI_8.1_references numbers itself
            body = re.sub(r'^\s*<w:r><w:t[^>]*>\d+\.</w:t></w:r>(<w:r><w:t[^>]*>\s*</w:t></w:r>)*', '', body)
            body = body.replace('Proceedings of the Proceedings of the', 'Proceedings of the')
            out.append(para('MDPI81references', body))
            continue
        if numid:
            kind = kinds.get(numid[0], 'bullet')
            if kind == 'bullet':
                out.append(para('MDPI38bullet', body))
            else:
                if cur_list != numid[0]:
                    cur_list, cur_num = numid[0], new_decimal_num()
                out.append(para('MDPI37itemize', body, '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="%d"/></w:numPr>' % cur_num))
            continue
        cur_list = None
        if st == 'TableCaption':
            pending_caption = para('MDPI41tablecaption', math_size(body, 18), '<w:keepNext/>')
            continue
        if st == 'ImageCaption':
            out.append(para('MDPI51figurecaption', math_size(body, 18), '<w:ind w:left="0"/>'))
            continue
        if st in ('CaptionedFigure', 'Figure') or '<w:drawing>' in body:
            body = re.sub(r'\bid="\d+"', nid, body)
            # size: full text width, height capped
            m = re.search(r'<wp:extent cx="(\d+)" cy="(\d+)"', body)
            cx, cy = int(m.group(1)), int(m.group(2))
            target = FULL_W * 635 * (0.62 if cx < 4000000 else 1.0)
            k = target / cx
            if cy * k > 20.5 * 360000:
                k = 20.5 * 360000 / cy
            ncx, ncy = int(cx * k), int(cy * k)
            body = body.replace('cx="%d" cy="%d"' % (cx, cy), 'cx="%d" cy="%d"' % (ncx, ncy))
            out.append(para('MDPI52figure', body, '<w:keepNext/><w:ind w:left="0"/><w:jc w:val="center"/>'))
            continue
        body = math_size(body, 20)
        style = {'Heading1': 'MDPI21heading1', 'Heading2': 'MDPI22heading2', 'Heading3': 'MDPI23heading3'}.get(st, 'MDPI31text')
        if style.startswith('MDPI2'):
            out.append(para(style, body, '<w:keepNext/>'))
        else:
            out.append(para(style, body))
    if pending_caption:
        out.append(pending_caption)
    return out


body_els = convert(BODY, 'rB')
abs_els = convert(ABS, 'rA')
avl_els = convert(AVAIL, 'rV')

# split body: main text / appendix / references
def ptext(x):
    return text(x)

idx_app = next(i for i, e in enumerate(body_els) if 'MDPI21heading1' in e and ptext(e).startswith('Appendix A.'))
idx_ref = next(i for i, e in enumerate(body_els) if 'MDPI81references' in e)
main_els = body_els[:idx_app]
app_els = body_els[idx_app:idx_ref]
ref_els = [e for e in body_els[idx_ref:] if 'MDPI81references' in e]
# appendix headings: MDPI writes "Appendix A" as the heading; keep the title after it
app_els = [e if 'MDPI21heading1' not in e else e for e in app_els]

# ------------------------------------------------------------------ template
doc = rd(os.path.join(OUT, 'word/document.xml'))
b0 = doc.index('<w:body>') + 8
b1 = doc.rindex('</w:body>')
tels = children(doc[b0:b1])


def find(pred, start=0):
    for i in range(start, len(tels)):
        if pred(tels[i]):
            return i
    raise KeyError


def styled(e, s):
    return ('w:val="%s"' % s) in e[:400]


def set_text(e, inner):
    return keep_ppr(e, inner)


def runs_of(els):
    """The runs of several converted paragraphs as the runs of one paragraph."""
    r = re.sub(r'^<w:p><w:pPr>.*?</w:pPr>', '', els[0])[:-6]
    for e in els[1:]:
        r += run(' ') + re.sub(r'^<w:p><w:pPr>.*?</w:pPr>', '', e)[:-6]
    return r


# Back-matter texts; sections/declarations.tex holds the same texts for the arXiv PDF (change both).
CR_MAX = ('Conceptualization, M.S. and M.A.; methodology, M.S.; software, M.S.; validation, M.S.; formal analysis, M.S.; investigation, M.S.; resources, M.S.; data curation, M.S.; writing—original draft preparation, M.S.; writing—review and editing, M.S. and M.A.; visualization, M.S.; supervision, M.A.; project administration, M.S.')
AI_USE = ('During the preparation of this study, the authors used AI coding assistants (Anthropic Claude Code with Claude Opus models, and OpenAI Codex) to help write the software and the analysis scripts, and Anthropic Claude Opus, OpenAI ChatGPT (GPT-6) and Google Gemini to help draft, review and format the text; all tools were used in their 2026 versions. Every number in the paper is computed from the released raw records by the released scripts. The authors reviewed and edited all output and take full responsibility for the content of this publication.')

ABSTRACT_RUNS = runs_of(abs_els)
AVAIL_RUNS = runs_of(avl_els)
DATA_AVAILABILITY = ('The benchmark, the kernel, the analysis scripts and the freeze records are in the public repository '
                     'of sweet-search (https://github.com/mrsladoje/sweet-search), folder eval/maxsim-bench; Section 8 '
                     'gives the frozen commits, the raw-result release and the datasets that are released as identifiers '
                     'and a rebuild script only. Raw results: https://doi.org/10.5281/zenodo.24983320.')

ABBR = [('ABI', 'Application binary interface'), ('AMX', 'Advanced Matrix Extensions (Intel)'), ('API', 'Application programming interface'),
        ('AVX', 'Advanced Vector Extensions (x86)'), ('AWS', 'Amazon Web Services'), ('BEIR', 'Benchmarking Information Retrieval (benchmark suite)'),
        ('BLAS', 'Basic Linear Algebra Subprograms'), ('BLIS', 'BLAS-like Library Instantiation Software'), ('BM25', 'Best Matching 25 (ranking function)'),
        ('CPU', 'Central processing unit'), ('EC2', 'Elastic Compute Cloud (AWS)'), ('GPU', 'Graphics processing unit'),
        ('JSON', 'JavaScript Object Notation'), ('LIRK-Bench', 'Late-Interaction Reranking Kernels benchmark'),
        ('MaxSim', 'Maximum-similarity late-interaction score'), ('MKL', 'Math Kernel Library (Intel)'), ('MRR', 'Mean reciprocal rank'),
        ('N-API', 'Node.js native addon interface'), ('nDCG', 'Normalized discounted cumulative gain'), ('NEON', 'Arm Advanced SIMD extension'),
        ('ONNX', 'Open Neural Network Exchange'), ('p95, p99', '95th and 99th percentile'), ('SHA-256', 'Secure Hash Algorithm, 256-bit digest'),
        ('SVE', 'Scalable Vector Extension (Arm)')]
new = []
i = 0
while i < len(tels):
    e = tels[i]
    t = ptext(e)
    if styled(e, 'MDPI11articletype'):
        new.append(set_text(e, run('Article')))
    elif styled(e, 'MDPI12title'):
        new.append(set_text(e, run('MaxSim Is Not One Function: LIRK-Bench, a Benchmark of CPU Late-Interaction Kernels for ColBERT-Style Reranking')))
    elif styled(e, 'MDPI13authornames'):
        new.append(set_text(e, run('Marko Sladojević') + run(' 1', '<w:vertAlign w:val="superscript"/>')
                            + run(' and Marko Arsenović') + run(' 1,*', '<w:vertAlign w:val="superscript"/>')))
    elif styled(e, 'MDPI16affiliation'):
        if t.startswith('1'):
            new.append(set_text(e, run('1', '<w:vertAlign w:val="superscript"/>') + run('\t') + run('Faculty of Technical Sciences, University of Novi Sad, 21000 Novi Sad, Serbia')))
        elif t.startswith('2'):
            pass  # one affiliation only
        else:
            new.append(set_text(e, run('*', '<w:b/>') + run('\t') + run('Correspondence: ', '') + run('arsenovic@uns.ac.rs')))
    elif styled(e, 'MDPI17abstract') and t.strip() not in ('Abstract', 'Abstract:'):
        new.append(set_text(e, run('Abstract: ', '<w:b/>') + ABSTRACT_RUNS))
    elif styled(e, 'MDPI17abstract'):
        pass  # label folded into the abstract paragraph
    elif styled(e, 'MDPI18keywords'):
        new.append(set_text(e, run('Keywords: ', '<w:b/>') + run('late interaction; MaxSim; ColBERT; reranking; benchmark; CPU kernels; SIMD; int4 quantization; scoring contracts; reproducibility')))
    elif styled(e, 'MDPI21heading1') and t.startswith('0. How to Use'):
        # template body up to the back matter -> our text
        j = find(lambda x: styled(x, 'MDPI62backmatter'), i)
        new.extend(main_els)
        i = j
        continue
    elif styled(e, 'MDPI62backmatter'):
        if t.startswith('Supplementary'):
            pass
        elif t.startswith('Author Contributions'):
            new.append(set_text(e, run('Author Contributions: ', '<w:b/>') + run(
                CR_MAX + ' All authors have read and agreed to the published version of the manuscript.')))
        elif t.startswith('Funding'):
            new.append(set_text(e, run('Funding: ', '<w:b/>') + run(
                'PanonIT d.o.o. (Novi Sad, Serbia) provided in-kind computing and hardware resources and covered the AI-agent usage costs '
                'incurred during the development and benchmark studies.')))
        elif t.startswith('Data Availability'):
            # the Availability paragraph of the LaTeX conclusion (prep.py: availability.tex)
            # a short pointer: the full Availability paragraph is in Section 8 and is not repeated here
            new.append(set_text(e, run('Data Availability Statement: ', '<w:b/>') + run(DATA_AVAILABILITY)))
        elif t.startswith('Acknowledgments'):
            new.append(set_text(e, run('Acknowledgments: ', '<w:b/>') + run(
                'The authors thank PanonIT d.o.o. for hardware, computing infrastructure and the costs of AI-agent usage during '
                'sweet-search development and benchmarking. ' + AI_USE)))
        elif t.startswith('Conflicts of Interest'):
            new.append(set_text(e, run('Conflicts of Interest: ', '<w:b/>') + run(
                'M.S. wrote sweet-maxsim, the kernel of sweet-search and one of the tested implementations, as well as the benchmark '
                'and the library adapters (Sections %s and %s); both authors therefore have an interest in its reported performance. '
                'To limit this bias, the library configurations come from a shortlist that was chosen on development data and frozen, '
                'the decision rules were fixed before the held-out runs, and all raw results, the negative ones included, are released. '
                'These steps reduce the bias but cannot remove it. PanonIT d.o.o. provided material and expense support, as disclosed '
                'in Funding and Acknowledgments. M.A. holds a management position at PanonIT d.o.o., and M.S. is the son of its founder. '
                'The authors declare no other conflicts of interest.' % (LAB['sec:intro'], LAB['sec:limits']))))
        else:
            new.append(e)
    elif styled(e, 'MDPI21heading1') and t.startswith('Appendix A'):
        # template appendix up to References heading -> our appendix
        j = find(lambda x: styled(x, 'MDPI21heading1') and ptext(x).startswith('References'), i)
        new.extend(app_els)
        i = j
        continue
    elif styled(e, 'MDPI81references'):
        j = i
        while j < len(tels) and styled(tels[j], 'MDPI81references'):
            j += 1
        new.extend(ref_els)
        i = j
        continue
    elif e.startswith('<w:tbl') and 'Multidisciplinary Digital Publishing Institute' in ptext(e):
        # exactly the abbreviations the text uses (checked by build.sh: every one occurs in body.tex or abstract.tex)
        abbr = ABBR
        tpl_rows = re.findall(r'<w:tr(?:\s[^>]*)?>.*?</w:tr>', e, re.S)
        row0 = tpl_rows[0]
        rows = []
        for a, b in abbr:
            cells = re.findall(r'<w:tc>.*?</w:tc>', row0, re.S)
            nc = []
            for cell, val in zip(cells, (a, b)):
                pm = re.search(r'(<w:p(?:\s[^>]*)?>\s*<w:pPr>.*?</w:pPr>)', cell, re.S)
                nc.append(cell[:cell.index('<w:p')] + pm.group(1) + run(val) + '</w:p></w:tc>')
            rows.append(re.match(r'<w:tr(?:\s[^>]*)?>(<w:trPr>.*?</w:trPr>)?', row0, re.S).group(0) + ''.join(nc) + '</w:tr>')
        head = e[:e.index(tpl_rows[0])]
        new.append(head + ''.join(rows) + '</w:tbl>')
    else:
        new.append(e)
    i += 1

doc = doc[:b0] + ''.join(new) + doc[b1:]
doc = re.sub(r'(<w:sectPr\b.*?)<w:bidi/>', r'\1', doc, flags=re.S)
root_end = doc.index('>', doc.index('<w:document'))
for pfx, uri in [('a', 'http://schemas.openxmlformats.org/drawingml/2006/main'), ('pic', 'http://schemas.openxmlformats.org/drawingml/2006/picture')]:
    if ('xmlns:%s=' % pfx) not in doc[:root_end]:
        doc = doc[:root_end] + ' xmlns:%s="%s"' % (pfx, uri) + doc[root_end:]
        root_end = doc.index('>', doc.index('<w:document'))
# sectPr must stay last: children() kept it in place
wr(os.path.join(OUT, 'word/document.xml'), doc)
wr(tpl_rels_p, tpl_rels.replace('</Relationships>', ''.join(new_rels) + '</Relationships>'))
num_xml = num_xml.replace('</w:numbering>', ''.join(new_nums) + '</w:numbering>')
# w:num must follow all w:abstractNum: they are appended at the end, which is valid
wr(num_xml_p, num_xml)
ct_p = os.path.join(OUT, '[Content_Types].xml')
ct = rd(ct_p).replace('wordprocessingml.template.main+xml', 'wordprocessingml.document.main+xml')
wr(ct_p, ct)
print('main', len(main_els), 'appendix', len(app_els), 'refs', len(ref_els), 'rels', len(new_rels))
