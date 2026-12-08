"""Move pandoc's docx output of the ANN paper into an unzipped MDPI template (the format of the MaxSim Word file).

usage: assemble.py OUT_DIR BODY_DIR ABSTRACT_DIR FRONT_JSON TITLE_TXT JOURNAL [VOLUME]
OUT_DIR is a copy of the unzipped template and is rewritten in place; BODY_DIR and ABSTRACT_DIR are unzipped pandoc
docx files. JOURNAL replaces the template's journal name wherever it is text (running header and footer); VOLUME,
if given, replaces the volume number next to it. The journal logo of the first-page header is an image and stays.
Styles: MDPI_* paragraph styles of the template, tables in the template's three-line look (as the MaxSim file).
"""
import html, json, os, re, shutil, sys

OUT, BODY, ABS, FRONT, TITLE, JOURNAL = sys.argv[1:7]
VOLUME = sys.argv[7] if len(sys.argv) > 7 and sys.argv[7] else None
F = json.load(open(FRONT, encoding='utf-8'))

LOSS_ON, LOSS_OFF, IV_ON, IV_OFF, TODO_ON, TODO_OFF, HEAD, BOX, APP, AVAIL, THM, PRF = (chr(0xE000 + i) for i in range(12))
MARKS = (LOSS_ON, LOSS_OFF, IV_ON, IV_OFF, TODO_ON, TODO_OFF)
FULL_W, MAIN_W, IND = 10466, 7858, 2608  # twips: full text width, main column, main-column indent (MDPI layout)
PANDOC_W = 5943600  # EMU: the text width pandoc sizes images against (6.5 in)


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
            out.append(body[m.start():m.end()]); i = m.end(); continue
        depth, j = 0, m.start()
        same = re.compile(r'<(/?)' + name + r'(?=[\s>/])[^>]*?(/?)>')
        for mm in same.finditer(body, m.start()):
            if mm.group(2) == '/':
                continue
            depth += -1 if mm.group(1) else 1
            if depth == 0:
                j = mm.end(); break
        out.append(body[m.start():j]); i = j
    return out


def text(x):
    return html.unescape(''.join(re.findall(r'<w:t(?:\s[^>]*)?>([^<]*)</w:t>', x)))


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
SUP = '<w:vertAlign w:val="superscript"/>'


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
    if not any(c in par for c in MARKS):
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
            if c in MARKS:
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
    return re.sub(r'<m:r>(<m:rPr>.*?</m:rPr>)?(?!<w:rPr>)', lambda m: '<m:r>' + (m.group(1) or '') + rp, x, flags=re.S)


def fix_run_styles(x):
    x = re.sub(r'<w:rStyle w:val="VerbatimChar" ?/>', '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New"/><w:sz w:val="18"/>', x)
    x = re.sub(r'<w:rStyle w:val="Hyperlink" ?/>', '', x)
    x = re.sub(r'<w:rStyle w:val="FootnoteReference" ?/>', SUP, x)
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
            name = prefix + os.path.basename(a['Target'])
            shutil.copy(os.path.join(srcdir, 'word', a['Target']), os.path.join(OUT, 'word/media', name))
            new_rels.append('<Relationship Id="%s" Type="%s" Target="media/%s"/>' % (nid, a['Type'], name))
        else:
            new_rels.append('<Relationship Id="%s" Type="%s" Target="%s" TargetMode="External"/>' % (nid, a['Type'], html.escape(html.unescape(a['Target']))))
    return mapping


def remap(x, mapping):
    return re.sub(r'r:(id|embed)="([^"]+)"', lambda m: 'r:%s="%s"' % (m.group(1), mapping.get(m.group(2), m.group(2))), x)


# ------------------------------------------------------------------ footnotes: pandoc's into the template's footnotes.xml
fn_p = os.path.join(OUT, 'word/footnotes.xml')
fn_xml = rd(fn_p)
fn_next = [max(int(x) for x in re.findall(r'<w:footnote [^>]*w:id="(-?\d+)"', fn_xml)) + 1]
fn_new = []


def import_footnotes(srcdir, mapping):
    p = os.path.join(srcdir, 'word/footnotes.xml')
    if not os.path.exists(p):
        return {}
    ids = {}
    for m in re.finditer(r'<w:footnote(?: [^>]*)? w:id="(\d+)"(?: [^>]*)?>(.*?)</w:footnote>', rd(p), re.S):
        if 'w:type=' in m.group(0)[:80]:
            continue
        nid = fn_next[0]; fn_next[0] += 1; ids[m.group(1)] = nid
        inner = fix_run_styles(remap(m.group(2), mapping))
        pars = []
        for pm in re.finditer(r'<w:p(?:\s[^>]*)?>(.*?)</w:p>', inner, re.S):
            b = re.sub(r'^\s*<w:pPr>.*?</w:pPr>', '', pm.group(1), flags=re.S)
            b = expand_markers(b, 16)
            pars.append('<w:p><w:pPr><w:pStyle w:val="FootnoteText"/><w:spacing w:line="240" w:lineRule="auto"/><w:jc w:val="both"/></w:pPr>' + b + '</w:p>')
        fn_new.append('<w:footnote w:id="%d">%s</w:footnote>' % (nid, ''.join(pars)))
    return ids


# ------------------------------------------------------------------ numbering for restarted lists
num_xml_p = os.path.join(OUT, 'word/numbering.xml')
num_xml = rd(num_xml_p)
new_nums = []
next_num = [900]


def new_decimal_num():
    n = next_num[0]; next_num[0] += 1
    new_nums.append('<w:num w:numId="%d"><w:abstractNumId w:val="5"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>' % n)
    return n


def pandoc_list_kinds(srcdir):
    n = rd(os.path.join(srcdir, 'word/numbering.xml'))
    absfmt = dict(re.findall(r'<w:abstractNum [^>]*w:abstractNumId="(\d+)".*?<w:numFmt w:val="([^"]+)"', n, re.S))
    return {num: absfmt[a] for num, a in re.findall(r'<w:num w:numId="(\d+)"[^>]*>\s*<w:abstractNumId w:val="(\d+)"', n)}


# ------------------------------------------------------------------ tables (three-line look of the MaxSim file)
def table_xml(t, force_full=False):
    rows = re.findall(r'<w:tr(?:\s[^>]*)?>.*?</w:tr>', t, re.S)
    grid = [int(g) for g in re.findall(r'<w:gridCol w:w="(\d+)"', t)]
    ncol = len(grid)
    full = ncol >= 6 or force_full
    width = FULL_W if full else MAIN_W
    small = ncol >= 7
    body_sz = 15 if ncol >= 11 else 16 if small else 18
    head_n = 0
    for k, r in enumerate(rows[:6]):
        if HEAD in r:
            head_n = k + 1
    if head_n == 0:
        head_n = sum(1 for r in rows if 'tblHeader' in r) or 1
    # column widths from text length (spanned cells ignored)
    need, minword = [3] * ncol, [3] * ncol
    for r in rows:
        c = 0
        for cell in re.findall(r'<w:tc>.*?</w:tc>', r, re.S):
            span = int((re.findall(r'<w:gridSpan w:val="(\d+)"', cell) or ['1'])[0])
            if span == 1 and c < ncol:
                tx = html.unescape(''.join(re.findall(r'<(?:w|m):t(?:\s[^>]*)?>([^<]*)</(?:w|m):t>', cell))).replace(HEAD, '').replace('\u200b', '')
                for mk in (LOSS_ON, LOSS_OFF, TODO_ON, TODO_OFF):
                    tx = tx.replace(mk, '')
                parts = tx.split(IV_ON)
                tx = parts[0]
                ivlen = int(0.8 * len(parts[1].replace(IV_OFF, ''))) if len(parts) > 1 else 0
                L = max(len(tx) + cell.count('<m:sSup>') + cell.count('<m:sSub>'), ivlen)  # math text counts as text
                words = max([len(w) for w in tx.split()] + ([ivlen // 2 + 1] if ivlen else []) or [1])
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
        is_head, last_head = k < head_n, k == head_n - 1
        cells = re.findall(r'<w:tc>.*?</w:tc>', r, re.S)
        tr = ['<w:tr>' + ('<w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' if is_head else '<w:trPr><w:cantSplit/></w:trPr>')]
        c = 0
        for cell in cells:
            span = int((re.findall(r'<w:gridSpan w:val="(\d+)"', cell) or ['1'])[0])
            cw = sum(w[c:c + span]); c += span
            tcpr = '<w:tcW w:w="%d" w:type="dxa"/>' % cw
            if span > 1:
                tcpr += '<w:gridSpan w:val="%d"/>' % span
            if last_head:
                tcpr += '<w:tcBorders><w:bottom w:val="single" w:sz="4" w:space="0" w:color="auto"/></w:tcBorders>'
            elif is_head and span > 1 and text(cell).strip():
                tcpr += '<w:tcBorders><w:bottom w:val="single" w:sz="2" w:space="0" w:color="auto"/></w:tcBorders>'
            tcpr += '<w:vAlign w:val="center"/>'
            newp = []
            for p in re.findall(r'<w:p>.*?</w:p>|<w:p\s[^>]*>.*?</w:p>', cell, re.S):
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


BOX_PPR = ('<w:pBdr><w:top w:val="single" w:sz="4" w:space="4" w:color="auto"/><w:left w:val="single" w:sz="4" w:space="4" w:color="auto"/>'
           '<w:bottom w:val="single" w:sz="4" w:space="4" w:color="auto"/><w:right w:val="single" w:sz="4" w:space="4" w:color="auto"/></w:pBdr>'
           '<w:spacing w:before="60" w:after="60" w:line="240" w:lineRule="auto"/><w:ind w:right="113"/>')


# ------------------------------------------------------------------ convert pandoc body
def convert(srcdir, prefix):
    mapping = import_rels(srcdir, prefix)
    fids = import_footnotes(srcdir, mapping)
    kinds = pandoc_list_kinds(srcdir)
    d = rd(os.path.join(srcdir, 'word/document.xml'))
    els = children(d[d.index('<w:body>') + 8:d.rindex('</w:body>')])
    out = []
    cur_list = None
    pending_caption = None
    docpr = [7000]

    def nid(m):
        docpr[0] += 1
        return 'id="%d"' % docpr[0]
    for e in els:
        if e.startswith('<w:sectPr') or e.startswith('<w:bookmark'):
            continue
        e = remap(e, mapping)
        e = fix_run_styles(e)
        e = re.sub(r'<w:bookmark(Start|End)[^>]*/>', '', e)
        e = re.sub(r'<w:footnoteReference w:id="(\d+)" ?/>', lambda m: '<w:footnoteReference w:id="%d"/>' % fids[m.group(1)], e)
        if e.startswith('<w:tbl'):
            e = re.sub(r'<w:tblCaption [^>]*/>', '', e)
            t, full = table_xml(e)
            if pending_caption is not None:
                cap = pending_caption
                if full:
                    cap = cap.replace('<w:keepNext/>', '<w:keepNext/><w:ind w:left="0"/>', 1)  # pPr children in schema order
                out.append(cap); pending_caption = None
            elif out and out[-1].startswith('<w:tbl'):
                out.append(para('MDPI42tablebody', '', '<w:keepNext/><w:spacing w:before="0" w:after="0" w:line="120" w:lineRule="exact"/>'))
            out.append(t)
            cur_list = None
            continue
        if pending_caption is not None:
            out.append(pending_caption); pending_caption = None
        st = (re.findall(r'<w:pStyle w:val="([^"]+)"', e[:300]) or ['Normal'])[0]
        numid = re.findall(r'<w:numId w:val="(\d+)"', e[:600])
        body = re.sub(r'^<w:p(?:\s[^>]*)?>(\s*<w:pPr>.*?</w:pPr>)?', '', e, flags=re.S)[:-6]
        tx = text(body)
        if tx.strip() in (APP, AVAIL):
            out.append(tx.strip())  # kept as a plain marker string, split off below
            continue
        body = expand_markers(body, 16)
        if st == 'Bibliography':
            # drop the CSL "1.<tab>" label: MDPI_8.1_references numbers itself
            body = re.sub(r'^\s*<w:r><w:t[^>]*>\d+\.</w:t></w:r>(<w:r><w:t[^>]*>\s*</w:t></w:r>)*', '', body)
            out.append(para('MDPI81references', body))
            continue
        if THM in tx or PRF in tx:  # lemma, proposition or proof: the template's own styles
            st_thm = 'MDPI82theorem' if THM in tx else 'MDPI83proof'
            out.append(para(st_thm, math_size(body.replace(THM, '').replace(PRF, ''), 20)))
            continue
        if BOX in tx:
            body = body.replace(BOX, '')
            out.append(para('MDPI32textnoindent', math_size(body, 18), BOX_PPR))
            continue
        if numid:
            if kinds.get(numid[0], 'bullet') == 'bullet':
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
            m = re.search(r'<wp:extent cx="(\d+)" cy="(\d+)"', body)
            cx, cy = int(m.group(1)), int(m.group(2))
            k = min(cx / PANDOC_W, 1.0) * FULL_W * 635 / cx  # the LaTeX width as a share of the full text width
            if cy * k > 20.5 * 360000:
                k = 20.5 * 360000 / cy
            body = body.replace('cx="%d" cy="%d"' % (cx, cy), 'cx="%d" cy="%d"' % (int(cx * k), int(cy * k)))
            out.append(para('MDPI52figure', body, '<w:keepNext/><w:ind w:left="0"/><w:jc w:val="center"/>'))
            continue
        if st == 'SourceCode':
            out.append(para('MDPI32textnoindent', body, '<w:ind w:left="%d"/>' % IND))
            continue
        body = math_size(body, 20)
        style = {'Heading1': 'MDPI21heading1', 'Heading2': 'MDPI22heading2', 'Heading3': 'MDPI23heading3'}.get(st, 'MDPI31text')
        if style == 'MDPI31text' and out and '<m:oMathPara' in out[-1] and tx[:1].islower():
            style = 'MDPI32textnoindent'  # MDPI: a sentence that continues after an equation is not a new paragraph
        out.append(para(style, body, '<w:keepNext/>' if style.startswith('MDPI2') else ''))
    if pending_caption:
        out.append(pending_caption)
    return out


body_els = convert(BODY, 'rB')
abs_els = convert(ABS, 'rA')

# split the body: main text / appendices / availability (for the back matter) / references
i_app = body_els.index(APP)
i_av = body_els.index(AVAIL)
i_ref = next(i for i, e in enumerate(body_els) if 'MDPI81references' in e)
main_els = body_els[:i_app]
app_els = body_els[i_app + 1:i_av]
avail_els = body_els[i_av + 1:i_ref]
ref_els = [e for e in body_els[i_ref:] if 'MDPI81references' in e]
assert all(isinstance(e, str) and e.startswith('<w:p') for e in avail_els) and avail_els, 'availability'


def runs_of(p):
    return re.sub(r'^<w:p><w:pPr>.*?</w:pPr>', '', p, flags=re.S)[:-6]


AVAIL_RUNS = run(' ').join(runs_of(e) for e in avail_els) if len(avail_els) > 1 else runs_of(avail_els[0])
ABSTRACT_RUNS = run(' ').join(runs_of(e) for e in abs_els)

# abbreviations: only those that occur in the text (main text, appendices, captions, tables)
alltext = ' '.join(html.unescape(t) for e in main_els + app_els + abs_els for t in re.findall(r'<w:t(?:\s[^>]*)?>([^<]*)</w:t>', e))
abbr = [(a, b) for a, b in F['abbreviations'] if re.search(r'(?<![A-Za-z])' + re.escape(a) + r'(?![a-z])', alltext)]
print('abbreviations used:', [a for a, _ in abbr], '; not used (left out):', [a for a, b in F['abbreviations'] if (a, b) not in abbr])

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


TPL_MSC = any(styled(x, 'MDPI18keywords') and text(x).strip().startswith('MSC') for x in tels)
new = []
i = 0
while i < len(tels):
    e = tels[i]
    t = text(e)
    if styled(e, 'MDPI11articletype'):
        new.append(keep_ppr(e, run(F['article_type'])))
    elif styled(e, 'MDPI12title'):
        # plain hyphens: text extraction (journal systems, review tools) drops Word's non-breaking hyphen
        new.append(keep_ppr(e, run(rd(TITLE).strip())))
    elif styled(e, 'MDPI13authornames'):
        names = ''
        for k, (name, sup) in enumerate(F['authors']):
            sep = '' if k == 0 else (' and ' if k == len(F['authors']) - 1 else ', ')
            names += run(sep + name) + run(sup, SUP)
        new.append(keep_ppr(e, names))
    elif styled(e, 'MDPI16affiliation'):
        if t.startswith('1'):
            new.append(keep_ppr(e, run('1', SUP) + run('\t') + run(F['affiliation'])))
        elif t.startswith('2'):
            pass  # one affiliation only
        else:
            new.append(keep_ppr(e, run('*', '<w:b/>') + run('\t') + run('Correspondence: ') + run(F['correspondence'])))
    elif '<w:br w:type="page"/>' in e and not t.strip() and new and 'MDPI19line' in new[-1]:
        pass  # the Mathematics template's page break after the front matter (room for Highlights); the MaxSim file has none
    elif styled(e, 'MDPI17abstract') and t.strip() == 'Highlights':
        # the optional Highlights block of the Mathematics template (label, guidance, bullets): left out
        i = find(lambda x: styled(x, 'MDPI17abstract') and text(x).strip() in ('Abstract', 'Abstract:'), i)
        continue
    elif styled(e, 'MDPI17abstract') and t.strip() not in ('Abstract', 'Abstract:'):
        new.append(keep_ppr(e, run('Abstract: ', '<w:b/>') + ABSTRACT_RUNS))
    elif styled(e, 'MDPI17abstract'):
        pass  # the label goes into the abstract paragraph
    elif styled(e, 'MDPI18keywords'):
        if t.strip().startswith('MSC'):  # the Mathematics template has its own MSC line in the keywords style
            new.append(keep_ppr(e, run('MSC: ', '<w:b/>') + run(F['msc'])))
        else:
            new.append(keep_ppr(e, run('Keywords: ', '<w:b/>') + run(F['keywords'])))
            if not TPL_MSC:  # other templates: the MSC line (Mathematics Subject Classification) after the keywords
                new.append(keep_ppr(e, run('MSC: ', '<w:b/>') + run(F['msc'])))
    elif styled(e, 'MDPI21heading1') and t.startswith('0. How to Use'):
        j = find(lambda x: styled(x, 'MDPI62backmatter'), i)  # the template's body up to the back matter -> our text
        new.extend(main_els)
        i = j
        continue
    elif styled(e, 'MDPI62backmatter'):
        if t.startswith('Supplementary'):
            pass
        elif t.startswith('Author Contributions'):
            new.append(keep_ppr(e, run('Author Contributions: ', '<w:b/>') + run(F['author_contributions'])))
        elif t.startswith('Funding'):
            new.append(keep_ppr(e, run('Funding: ', '<w:b/>') + run(F['funding'])))
            new.append(keep_ppr(e, run('Institutional Review Board Statement: ', '<w:b/>') + run(F['irb'])))
            new.append(keep_ppr(e, run('Informed Consent Statement: ', '<w:b/>') + run(F['informed_consent'])))
        elif t.startswith('Data Availability'):
            # front.json data_availability: a short pointer, so the statement does not repeat Section 8.3
            new.append(keep_ppr(e, run('Data Availability Statement: ', '<w:b/>')
                                + (run(F['data_availability']) if F.get('data_availability') else AVAIL_RUNS)))
        elif t.startswith('Acknowledgments'):
            new.append(keep_ppr(e, run('Acknowledgments: ', '<w:b/>') + run(F['acknowledgments'])))
        elif t.startswith('Conflicts of Interest'):
            new.append(keep_ppr(e, run('Conflicts of Interest: ', '<w:b/>') + run(F['conflicts'])))
        else:
            new.append(e)
    elif styled(e, 'MDPI21heading1') and t.startswith('Appendix A'):
        j = find(lambda x: styled(x, 'MDPI21heading1') and text(x).startswith('References'), i)  # template appendix -> ours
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
    elif e.startswith('<w:tbl') and 'Multidisciplinary Digital Publishing Institute' in t:
        tpl_rows = re.findall(r'<w:tr(?:\s[^>]*)?>.*?</w:tr>', e, re.S)
        row0 = tpl_rows[0]
        rows = []
        for a, b in abbr:
            cells = re.findall(r'<w:tc>.*?</w:tc>', row0, re.S)
            nc = []
            for cell, val in zip(cells, (a, b)):
                pm = re.search(r'(<w:p(?:\s[^>]*)?>\s*<w:pPr>.*?</w:pPr>)', cell, re.S)
                nc.append(cell[:cell.index('<w:p')] + pm.group(1) + run(val.replace(' ', '\u00a0')) + '</w:p></w:tc>')
            rows.append(re.match(r'<w:tr(?:\s[^>]*)?>(<w:trPr>.*?</w:trPr>)?', row0, re.S).group(0) + ''.join(nc) + '</w:tr>')
        new.append(e[:e.index(tpl_rows[0])] + ''.join(rows) + '</w:tbl>')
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
wr(os.path.join(OUT, 'word/document.xml'), doc)
wr(tpl_rels_p, tpl_rels.replace('</Relationships>', ''.join(new_rels) + '</Relationships>'))
wr(num_xml_p, num_xml.replace('</w:numbering>', ''.join(new_nums) + '</w:numbering>'))
wr(fn_p, fn_xml.replace('</w:footnotes>', ''.join(fn_new) + '</w:footnotes>'))
ct_p = os.path.join(OUT, '[Content_Types].xml')
wr(ct_p, rd(ct_p).replace('wordprocessingml.template.main+xml', 'wordprocessingml.document.main+xml'))

# journal name (and volume) wherever the template has it as text: the running header and footer ('Algorithms 2026, 19, x')
tpl_journal = None
for part in sorted(os.listdir(os.path.join(OUT, 'word'))):
    if re.match(r'(header|footer)\d*\.xml$', part):
        p = os.path.join(OUT, 'word', part); x = rd(p)
        jm = re.search(r'(<w:t(?:\s[^>]*)?>)([A-Z][A-Za-z]+) (</w:t>)', x)
        if not jm:
            continue
        tpl_journal = jm.group(2)
        x = x[:jm.start()] + jm.group(1) + JOURNAL + ' ' + jm.group(3) + x[jm.end():]
        if VOLUME:  # the first number run after the year
            y = x.index('>2026</w:t>', jm.start())
            vm = re.compile(r'(<w:t(?:\s[^>]*)?>)(\d+)(</w:t>)').search(x, y + 11)
            x = x[:vm.start()] + vm.group(1) + VOLUME + vm.group(3) + x[vm.end():]
        wr(p, x)
print('journal: template', tpl_journal, '->', JOURNAL, '; volume', VOLUME or 'unchanged')
print('main', len(main_els), 'appendix', len(app_els), 'refs', len(ref_els), 'footnotes', len(fn_new), 'rels', len(new_rels))
