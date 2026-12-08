"""Compare the numbers of the Word file with those of the LaTeX PDF, per section.

usage: verify.py LATEX_TXT DOCX
LATEX_TXT  pdftotext output of the LaTeX PDF built with figures blanked (figures carry their own text in the PDF and
           are images in Word), e.g. a copy of draft/ with \\renewcommand{\\includegraphics}[2][]{} before \\begin{document}
DOCX       the Word file
Cross-reference numbers (Section/Table/Figure/Appendix N), citation brackets and page numbers differ by design
(MDPI numbers appendix tables A1.., cites in order of appearance) and are removed on both sides first. Floats can sit
in a later section in the PDF, so a per-section difference that cancels over the whole paper is a placement effect.
Prints per section: count of numbers on each side and the multiset difference; exits 1 if the whole-paper multisets
differ.
"""
import collections, re, subprocess, sys

LTX, DOCX = sys.argv[1:3]
latex = open(LTX, encoding='utf-8').read()
latex = re.sub(r'\n\d+\n\s*\f', '\n\f', latex)  # page numbers
word = subprocess.run(['pandoc', '-f', 'docx', '-t', 'markdown-smart', '--wrap=none', DOCX], capture_output=True, text=True, check=True).stdout
notes = dict(re.findall(r'^\[\^(\d+)\]: (.+)$', word, re.M))  # footnotes back to their markers
word = re.sub(r'^\[\^\d+\]: .+$', '', word, flags=re.M)
for k, v in notes.items():
    word = word.replace('[^' + k + ']', ' FOOTNOTE ' + v + ' ', 1)
word = re.sub(r'\{[#.][^{}]*\}|\{[^{}]*=[^{}]*\}', '', word)  # markdown attributes (ids, image sizes)
word = re.sub(r'\$\$([^$]+)\$\$', lambda m: '$' + m.group(1) + '$', word)  # display math: one pair of $ like inline math
word = re.sub(r'\$[^$]+\$', lambda m: m.group(0).replace(',', ', ').replace('{', '').replace('}', '').replace('_', ''), word)  # math as the PDF prints it
word = word.replace('\\', '').replace('^', '')  # escapes; superscripts run on as in pdftotext

# section titles in reading order (main text, then appendices); the text before the first is the front matter
TITLES = ['Introduction', 'Related work', 'Fixed-quality protocol and systems', 'Recall misjudges retrieval quality',
          'Pre-registered replication at 0.5M to 1M vectors', 'Why the binary walk is faster',
          'Scale regimes (7k to 1M vectors) and costs', 'Limitations, conclusion and availability',
          'Deviations from the plan', 'Protocol details', 'Power of the primary comparisons', 'Pipeline comparison per cell',
          'Generator comparison per CPU', 'Post-freeze rerun on Quora and GCSN-1M, and the slow rounds', 'Code ablation',
          'Float16 refine, Hamming ties, recall at document level and the self-match check', 'Memory and cold start',
          'Tuning budget and build cost', 'Common kernels and the mechanism check per set']
END_LATEX, END_WORD = 'References', 'References'


def flat(t):
    t = t.replace('−', '-').replace(' ', ' ').replace(' ', ' ').replace(' ', ' ').replace('​', '')
    for a, b in (('\ufb00', 'ff'), ('\ufb01', 'fi'), ('\ufb02', 'fl'), ('\ufb03', 'ffi'), ('\ufb04', 'ffl')):  # pdftotext ligatures
        t = t.replace(a, b)
    t = re.sub(r'-\n', '-', t)
    return re.sub(r'\s+', ' ', t)


def split(t, word_side):
    t = flat(t)
    pos = []
    start = 0
    for ti in TITLES:
        pat = (r'(?:\d+|Appendix [A-Z])\.\s*' if word_side else r'(?:(?:\d+|[A-Z])\s+)?') + re.escape(ti)  # a PDF heading letter can sit before a float
        m = re.compile(pat).search(t, start)
        if not m:
            raise SystemExit(f'heading not found ({"word" if word_side else "latex"}): {ti}')
        pos.append((ti, m.start())); start = m.end()
    end = t.find(END_WORD if word_side else END_LATEX, start)
    end = len(t) if end < 0 else end  # the PDF has its bibliography before the appendices
    out = {'front': t[:pos[0][1]]}
    for k, (ti, p) in enumerate(pos):
        q = pos[k + 1][1] if k + 1 < len(pos) else end
        out[ti] = t[p:q]
    if word_side:  # the back matter (Author Contributions .. Abbreviations) sits between the main text and Appendix A
        lim = out['Limitations, conclusion and availability']
        cut = lim.find('Author Contributions:')
        out['back matter (Word only)'] = lim[cut:]
        out['Limitations, conclusion and availability'] = lim[:cut]
        fr = out['front']  # keep the abstract only
        out['front'] = fr[fr.find('Abstract:'):fr.find('Keywords:')] if 'Abstract:' in fr else fr
    else:
        fr = out['front']
        out['front'] = fr[fr.find('Abstract'):]
        lim = out['Limitations, conclusion and availability']  # the bibliography sits before the appendices
        out['Limitations, conclusion and availability'] = lim[:lim.find(' References ')]
    return out


XREF = re.compile(r'\b(Sections?|Tables?|Figures?|Appendix|Appendices|Algorithm)\s+((?:[A-Z]?\d+(?:\.\d+)*[a-z]?|[A-Z](?:\.\d+)*)(?:\s*(?:,|and|–|-|--)\s*(?:[A-Z]?\d+(?:\.\d+)*[a-z]?|[A-Z](?:\.\d+)*))*)')
CITE = re.compile(r'\[\d+(?:\s*[,–-]\s*\d+)*\]')
# heading numbers: only in front of the paper's own section titles (a table row can also read '6.0 FAISS ...')
import glob, os
SUBS = sorted({re.sub(r'\s+', ' ', t) for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sections', '*.tex'))
               for t in re.findall(r'\\(?:sub)*section\{([^{}]*)\}', open(f, encoding='utf-8').read())}, key=len, reverse=True)
HEAD = re.compile(r'(?:Appendix )?(?:[A-Z]|\d+)(?:\.\d+)*\.?\s+(?=(?:' + '|'.join(re.escape(t) for t in SUBS) + r'))')
NUM = re.compile(r'(?<![A-Za-z0-9.])-?(?:\d{1,3}(?:,\d{3})+(?![\d])|\d+)(?:\.\d+)?')


def numbers(t, word_side):
    t = XREF.sub(' ', t)
    t = CITE.sub(' ', t)
    t = re.sub(r'(Table|Figure) A?\d+[.:]', ' ', t)  # caption labels
    t = HEAD.sub(' ', t)
    out = []
    for m in NUM.finditer(t):
        x = m.group(0).rstrip(',.').replace(',', '')
        if x in ('', '-'):
            continue
        out.append(x.lstrip('-'))  # signs: exponents and math minus render differently; compared by eye
    return collections.Counter(out)


L, W = split(latex, False), split(word, True)
tot_l, tot_w = collections.Counter(), collections.Counter()
print(f"{'section':55s} {'LaTeX':>6s} {'Word':>6s}  difference (LaTeX only | Word only)")
for k in ['front'] + TITLES:
    a, b = numbers(L[k], False), numbers(W[k], True)
    tot_l += a; tot_w += b
    lo, wo = a - b, b - a
    d = '' if not lo and not wo else f"{dict(lo)} | {dict(wo)}"
    print(f'{k[:55]:55s} {sum(a.values()):6d} {sum(b.values()):6d}  {d[:300]}')
lo, wo = tot_l - tot_w, tot_w - tot_l
print(f"{'whole paper (abstract, main text, appendices)':55s} {sum(tot_l.values()):6d} {sum(tot_w.values()):6d}  {dict(lo)} | {dict(wo)}")
print('?? in Word text:', word.count('??'), '; TODO markers:', word.count('[TODO'))
if len(sys.argv) > 3:  # contexts of the differences
    for side, txt, dd in (('LaTeX', flat(latex), lo), ('Word', flat(word), wo)):
        for x in dd:
            for m in list(re.finditer(r'(?<![\d.])' + re.escape(x) + r'(?![\d])', txt))[:3]:
                print(side, x, '|', txt[max(0, m.start() - 70):m.end() + 40])
sys.exit(1 if lo or wo else 0)
