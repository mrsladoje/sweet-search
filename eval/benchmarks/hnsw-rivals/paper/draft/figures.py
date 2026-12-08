# Figures of the paper draft, in the style shared with the MaxSim paper (eval/paper-style/paperstyle.py).
#   python figures.py results-paper.json [--pareto ../rep-pareto.json --rep-shortlists ../shortlists]
#                     [--recall-doc ../recall-doc.json --rep ../rep-results.json --preload ../rep-preload-results.json]
# The last three default to the files in paper/, so reproduce.sh needs no new arguments.
# recall.pdf  Figure 1: recall@10 against retained share of exact quality; (a) main study, frozen points at f = 0.99,
#             held-out (per point); (b) replication sets, every dev configuration (post hoc)
# cascade.pdf Figure 2: the cascade and what the two comparisons hold fixed (no data)
# pareto.pdf  Figure 3: replication dev sweeps, the lower envelope of dev latency over dev retained share per system
# forest.pdf  Figure 4: the six replication latency tests, pre-registered and with the index preloaded
# size.pdf    Figure 5: pipeline comparison, held-out, f = 0.99: ours, the dev-fastest library, exact search per set
# compA.pdf   Appendix E: generator comparison at C 400 / H 100, smaller declared effort
import argparse, collections, json, os, sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '..', 'paper-style'))  # eval/paper-style
from paperlib import headline  # noqa: E402
import paperstyle as ps  # noqa: E402

ps.apply()
ap = argparse.ArgumentParser(); ap.add_argument('json'); ap.add_argument('--pareto'); ap.add_argument('--rep-shortlists')
ap.add_argument('--recall-doc', default=os.path.join(HERE, '..', 'recall-doc.json'))
ap.add_argument('--rep', default=os.path.join(HERE, '..', 'rep-results.json'))
ap.add_argument('--preload', default=os.path.join(HERE, '..', 'rep-preload-results.json'))
a = ap.parse_args()
J = json.load(open(a.json))
OUT = os.path.join(HERE, 'figures')
SIZE = {'gcsn': 6918, 'd20k': 20000, 'advtest': 21731, 'fiqa': 57638, 'dall': 140449, 'quora': 522931, 'csn1m': 1004739}
ORDER = sorted(SIZE, key=SIZE.get)
LABEL = {'gcsn': 'GCSN-7k', 'd20k': 'GCSN-20k', 'advtest': 'AdvTest 22k', 'fiqa': 'FiQA 58k', 'dall': 'GCSN-140k',
         'quora': 'Quora 523k', 'csn1m': 'GCSN-1M'}
CODE = {'gcsn', 'd20k', 'advtest', 'dall', 'csn1m'}
TYPES = [t for t in ('intel', 'amd', 'arm', 'box', 'mac') if t in J['R']]
TNAME = {'intel': 'Intel (Granite Rapids)', 'amd': 'AMD (Zen 5)', 'arm': 'Graviton4', 'box': 'EPYC Milan VM', 'mac': 'M3 Max'}
TSHORT = {'intel': 'Intel', 'amd': 'AMD', 'arm': 'Graviton4'}
PNAME = {'ours_cascade': 'sweet-ANN', 'faiss_bin_flat': 'FAISS binary flat', 'faiss_bin_hnsw': 'FAISS binary HNSW',
         'faiss_hnsw_flat': 'FAISS HNSW float32', 'faiss_hnsw_sq8': 'FAISS HNSW-SQ8', 'svs_vamana_lvq': 'SVS Vamana LVQ',
         'svs_vamana_leanvec': 'SVS Vamana LeanVec', 'usearch_b1_rescore': 'USearch binary HNSW', 'hnswlib_f32': 'hnswlib'}
SN = {'cqadup': 'CQADupStack', 'msmarco1m': 'MS MARCO'}
MODELS = (('CodeRankEmbed', 'o', -0.22), ('jina-v2-base-code', 's', 0.0), ('bge-base-en-v1.5', '^', 0.22))
LIB = ps.TERRACOTTA  # the dev-fastest library, wherever one library stands against ours


def save(fig, name):
    fig.savefig(os.path.join(OUT, name)); plt.close(fig)


def set_axis(ax, t):
    ax.set_yscale('log'); ax.set_title(TNAME[t], loc='left'); ps.despine(ax, 'y')
    ax.set_xticks(range(len(ORDER))); ax.set_xticklabels([LABEL[s] for s in ORDER], rotation=50, ha='right', rotation_mode='anchor')
    for i in range(1, len(ORDER)):
        ax.axvline(i - 0.5, color=ps.GRID, lw=0.5, zorder=0)


# ------------------------------------------------------------------ Figure 1: recall against retrieval quality
def zones(ax, x0, y0, x1=1.002, y1=1.004, miss_left=False):
    ax.add_patch(Rectangle((x0, 0.99), 0.9 - x0, y1 - 0.99, color=ps.ACCENT_LIGHT, alpha=0.35, lw=0, zorder=0))
    ax.add_patch(Rectangle((0.9, y0), x1 - 0.9, 0.99 - y0, color=ps.GRID, alpha=0.9, lw=0, zorder=0))
    ax.axvline(0.9, color=ps.INK, lw=0.6, ls=':'); ax.axhline(0.99, color=ps.INK, lw=0.6, ls=':')
    ax.text(x0 + 0.004, y1 - 0.0012, 'rejected by a recall gate,\nmeets the quality target', va='top', fontsize=6.3, color=ps.ACCENT_DARK)
    ax.text(0.904 if miss_left else x1 - 0.002, y0 + (0.02 if miss_left else 0.0015), 'passes a recall gate,\nmisses the quality target',
            ha='left' if miss_left else 'right', va='bottom', fontsize=6.3, color=ps.MUTED)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
    ax.set_xlabel('recall@10 of the retained vectors'); ps.despine(ax)


if a.recall_doc and os.path.exists(a.recall_doc):
    RD = json.load(open(a.recall_doc))
    fig, axs = plt.subplots(1, 2, figsize=(ps.FULL_WIDTH, 2.55), sharey=True)
    ax = axs[0]; Y0 = 0.92  # the same limits as recfig-rep-out in mktex.py
    zones(ax, 0.76, Y0, miss_left=True)  # a library BEIR point sits in the bottom-right corner
    for x in RD['main']:
        ours = x['role'] == 'ours'
        mk = 'o' if x['set'] in CODE else '^'
        ax.plot(x['recall_vec'], max(x['share'], Y0 + 0.001), mk, ms=4 if ours else 3.5, mfc=ps.ACCENT if ours else 'none',
                mec=ps.ACCENT if ours else LIB, mew=0.8, zorder=3 if ours else 2)
    hd = [plt.Line2D([], [], ls='', marker='o', mfc=ps.ACCENT, mec=ps.ACCENT, label='sweet-ANN, code set'),
          plt.Line2D([], [], ls='', marker='^', mfc=ps.ACCENT, mec=ps.ACCENT, label='sweet-ANN, BEIR set'),
          plt.Line2D([], [], ls='', marker='o', mfc='none', mec=LIB, label='dev-fastest library, code set'),
          plt.Line2D([], [], ls='', marker='^', mfc='none', mec=LIB, label='dev-fastest library, BEIR set')]
    ax.legend(handles=hd, loc='lower left', fontsize=6, handletextpad=0.2, borderaxespad=0.2)
    ax.set_ylabel('retained share of exact retrieval quality')
    ax.set_title('(a) main study, frozen points, held-out (exploratory)', loc='left')
    ax = axs[1]; X0 = 0.76
    zones(ax, X0, Y0)
    ax.axvline(0.95, color=ps.MUTED, lw=0.6, ls=(0, (1, 2)), zorder=1)  # the 0.95 gate of Section 4
    out = 0
    for x in RD['rep_dev']:
        xv, yv = x['recall_vec'], x['share']
        if xv < X0 or yv < Y0:
            out += 1; continue
        ours = x['point']['system'] == 'ours_cascade'
        col = ps.ACCENT if ours else (ps.TEAL if x['meets'] else LIB)
        ax.plot(xv, yv, 'o' if x['meets'] else 'x', ms=3 if x['meets'] else 3.2, mfc=col if x['meets'] else 'none', mec=col,
                mew=0.6, alpha=0.85, zorder=3 if ours else 2)
    hd = [plt.Line2D([], [], ls='', marker='o', mfc=ps.TEAL, mec=ps.TEAL, label='library, meets the target'),
          plt.Line2D([], [], ls='', marker='x', mec=LIB, label='library, misses it'),
          plt.Line2D([], [], ls='', marker='o', mfc=ps.ACCENT, mec=ps.ACCENT, label='sweet-ANN')]
    ax.legend(handles=hd, loc='lower left', fontsize=6, handletextpad=0.2, borderaxespad=0.2)
    assert all(not x['meets'] for x in RD['rep_dev'] if x['recall_vec'] < X0 or x['share'] < Y0)
    ax.set_title('(b) replication sets, every dev configuration (post hoc)', loc='left')
    fig.tight_layout(w_pad=1.0); save(fig, 'recall.pdf')

# ------------------------------------------------------------------ Figure 2: the cascade and the two comparisons
fig, ax = plt.subplots(figsize=(ps.FULL_WIDTH, 1.75)); ax.set_xlim(0, 10); ax.set_ylim(0, 3.3); ax.axis('off')
GAP = 0.38
boxes = [('query vector\n768 dims', 1.15, ps.BASELINE),
         ('stage 1\nHamming walk or scan\nover 512-bit sign codes', 2.3, ps.ACCENT),
         ('stage 2\nint8 screen\nkeeps the best $H$', 1.6, ps.ACCENT),
         ('stage 3\nfloat16 rescoring\nreturns $k_v$ vectors', 1.75, ps.ACCENT),
         ('documents\nshared evaluation,\noutside the timer', 1.68, ps.BASELINE)]
xs, x = [], 0.0
for txt, w, col in boxes:
    ax.add_patch(FancyBboxPatch((x, 1.25), w, 1.15, boxstyle='round,pad=0.02,rounding_size=0.08', fc='white', ec=col, lw=1.1))
    ax.text(x + w / 2, 1.825, txt, ha='center', va='center', fontsize=6.4, color=ps.INK, linespacing=1.25)
    xs.append((x, x + w)); x += w + GAP
for (a0, a1), (b0, b1) in zip(xs, xs[1:]):
    ax.annotate('', xy=(b0 - 0.02, 1.825), xytext=(a1 + 0.02, 1.825), arrowprops=dict(arrowstyle='->', color=ps.MUTED, lw=0.8))


def bracket(x0, x1, y, txt, col, up=False):
    d = -0.12 if up else 0.12
    ax.plot([x0, x0, x1, x1], [y + d, y, y, y + d], color=col, lw=1.0)
    ax.text((x0 + x1) / 2, y + (0.08 if up else -0.08), txt, ha='center', va='bottom' if up else 'top', fontsize=6.4, color=col)


bracket(xs[1][0], xs[1][1], 1.02, 'generator comparison:\nswaps this stage (top $C$)', ps.ACCENT_DARK)
bracket(xs[2][0], xs[3][1], 1.02, 'generator comparison: one shared\nscreen and rescoring for every generator', ps.MUTED)
bracket(xs[1][0], xs[3][1], 2.63, "pipeline comparison: each system's own search, timed from the query vector to $k_v$ vectors", ps.INK, up=True)
save(fig, 'cascade.pdf')

# ------------------------------------------------------------------ Figure 5: pipeline comparison per set
B = collections.defaultdict(dict)
for r in J['B']:
    B[(r['type'], r['set'], r['model'], r['f'])][r['system']] = r
rows = [TYPES[:3], TYPES[3:]] if len(TYPES) > 3 else [TYPES]
fig, axs = plt.subplots(len(rows), 3, figsize=(ps.FULL_WIDTH, 2.05 * len(rows)), sharey=True, squeeze=False)
for ri, row in enumerate(rows):
    for ci in range(3):
        ax = axs[ri][ci]
        if ci >= len(row):
            ax.axis('off'); continue
        t = row[ci]
        for m, mk, dx in MODELS:
            for i, s in enumerate(ORDER):
                if t == 'box' and s == 'csn1m':
                    continue  # only DiskANN ran there (disk full)
                d = B.get((t, s, m, 0.99), {}); h = headline(d, t, s, m, 0.99)
                if not h:
                    continue
                ex = d.get('faiss_exact')
                ax.plot(i + dx, h[0]['us'], mk, color=ps.ACCENT, ms=3.6, zorder=3)
                ax.plot(i + dx, h[2]['us'], mk, mfc='none', mec=LIB, mew=0.8, ms=3.6, zorder=2)
                if ex:
                    ax.plot(i + dx, ex['us'], mk, color=ps.BASELINE, ms=2.2, zorder=1)
        set_axis(ax, t)
    axs[ri][0].set_ylabel('held-out µs per query')
hd = [plt.Line2D([], [], ls='', marker='o', color=ps.ACCENT, label='sweet-ANN'),
      plt.Line2D([], [], ls='', marker='o', mfc='none', mec=LIB, label='dev-fastest library'),
      plt.Line2D([], [], ls='', marker='o', color=ps.BASELINE, ms=2.2, label='exact float32'),
      plt.Line2D([], [], ls='', marker='o', mfc='none', mec=ps.MUTED, label='CodeRankEmbed'),
      plt.Line2D([], [], ls='', marker='s', mfc='none', mec=ps.MUTED, label='jina-v2-base-code'),
      plt.Line2D([], [], ls='', marker='^', mfc='none', mec=ps.MUTED, label='bge-base-en-v1.5')]
if len(rows) > 1 and len(rows[1]) < 3:
    axs[1][2].legend(handles=hd, loc='center', frameon=False)
else:
    fig.legend(handles=hd, loc='lower center', ncol=6)
fig.tight_layout(); save(fig, 'size.pdf')

# ------------------------------------------------------------------ Appendix E: generator comparison
A = collections.defaultdict(list)
for r in J['A']:
    if r['C'] == 400 and r['H'] == 100:
        A[(r['type'], r['set'], r['model'], r['system'])].append(r)


def eff_val(e):
    """The declared effort as a tuple of its numbers in field order (ScaNN: leaves, then reorder), so the
    smaller of the two declared efforts sorts first for every family."""
    import re
    return tuple(float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?', e)) or (0.0,)


GENS = [('ours_scan', 'our scan', ps.ACCENT, 'o'), ('ours_walk', 'our walk', ps.ACCENT, 'D'),
        ('faiss_bin_flat', 'FAISS binary flat', ps.TERRACOTTA, 's'), ('faiss_bin_hnsw', 'FAISS binary HNSW', ps.TERRACOTTA, 'v'),
        ('faiss_hnsw_flat', 'FAISS HNSW float32', ps.TERRACOTTA, '^'), ('usearch_b1_rescore', 'USearch binary HNSW', ps.OCHRE, 'D'),
        ('hnswlib_f32', 'hnswlib', ps.TEAL, '^'), ('scann', 'ScaNN', ps.VIOLET, 'P'), ('diskann_vamana', 'DiskANN Vamana', ps.BASELINE, 'X')]
fig, axs = plt.subplots(len(rows), 3, figsize=(ps.FULL_WIDTH, 2.55 * len(rows)), sharey=True, squeeze=False)
for ri, row in enumerate(rows):
    for ci in range(3):
        ax = axs[ri][ci]
        if ci >= len(row):
            ax.axis('off'); continue
        t = row[ci]
        for gi, (g, lab, col, mk) in enumerate(GENS):
            dx = (gi - (len(GENS) - 1) / 2) * 0.08
            for i, s in enumerate(ORDER):
                if t == 'box' and s == 'csn1m':
                    continue
                m = 'bge-base-en-v1.5' if s in ('quora', 'fiqa') else 'CodeRankEmbed'
                v = sorted(A.get((t, s, m, g), []), key=lambda r: eff_val(r['effort']))
                if v and not (g == 'ours_scan' and s in ('quora', 'csn1m')):  # above 150k vectors our scan is the walk
                    ours = g.startswith('ours')
                    ax.plot(i + dx, v[0]['us'], mk, color=col, mfc=col if ours else 'none', mew=0.8, ms=3.6 if ours else 3.0, zorder=3 if ours else 2)
        set_axis(ax, t)
    axs[ri][0].set_ylabel('µs per query, C 400 / H 100')
hd = [plt.Line2D([], [], ls='', marker=mk, color=col, mfc=col if g.startswith('ours') else 'none', label=lab) for g, lab, col, mk in GENS]
if len(rows) > 1 and len(rows[1]) < 3:
    axs[1][2].legend(handles=hd, loc='center', frameon=False)
else:
    fig.legend(handles=hd, loc='lower center', ncol=5)
fig.tight_layout(); save(fig, 'compA.pdf')

# ------------------------------------------------------------------ Figure 3: replication dev curves
if a.pareto:
    P = json.load(open(a.pareto))
    riv = {}
    for t in ('intel', 'amd', 'arm'):
        sl = json.load(open(os.path.join(a.rep_shortlists, f'shortlist-rep-{t}.json')))
        for s in ('cqadup', 'msmarco1m'):
            riv[(t, s)] = sl[s]['rival']
    fig, axs = plt.subplots(2, 3, figsize=(ps.FULL_WIDTH, 3.45), sharey='row', squeeze=False)
    at99 = []
    for ri, s in enumerate(('cqadup', 'msmarco1m')):
        for ci, t in enumerate(('intel', 'amd', 'arm')):
            ax = axs[ri][ci]; by = collections.defaultdict(list)
            for p in P:
                if p['type'] == t and p['set'] == s:
                    by[p['point']['system']].append((p['share'], p['latency_us']))
            best99 = {}
            for sysn, pts in sorted(by.items()):
                env, best = [], float('inf')  # lower envelope: fastest point at or above each share
                for sh, us in sorted(pts, reverse=True):
                    if us < best:
                        best = us; env.append((sh, us))
                q = [us for sh, us in env if sh >= 0.99]
                if q:
                    best99[sysn] = min(q)
                env = [e for e in env if e[0] >= 0.95]
                if not env:
                    continue
                env.sort()
                if sysn == 'ours_cascade':
                    kw = dict(color=ps.ACCENT, lw=1.5, marker='o', ms=2.8, zorder=5, label='sweet-ANN')
                elif sysn == riv[(t, s)]:
                    kw = dict(color=LIB, lw=1.2, marker='s', ms=2.4, zorder=4, label=PNAME.get(sysn, sysn) + ' (dev-fastest)')
                else:
                    kw = dict(color=ps.BASELINE, lw=0.6, alpha=0.6, zorder=1, label='other libraries' if sysn == sorted(by)[0] else None)
                ax.step([e[0] for e in env], [e[1] for e in env], where='post', **kw)
            if 'ours_cascade' in best99:
                at99.append(min(best99.values()) == best99['ours_cascade'])
            ax.axvline(0.99, color=ps.INK, lw=0.6, ls=':')
            ax.set_xlim(0.95, 1.0005); ax.set_yscale('log'); ps.despine(ax, 'both')
            ax.set_title(f'{TSHORT[t]}, {SN[s]}', loc='left')
            if ci == 0:
                ax.set_ylabel('dev µs per query')
            ax.legend(loc='upper left', fontsize=6, borderaxespad=0.2)
    fig.supxlabel('dev retained share of exact nDCG@10 (dotted: 0.99)', fontsize=7.5)
    fig.tight_layout(); save(fig, 'pareto.pdf')
    print(f'pareto: ours fastest at share >= 0.99 in {sum(at99)} of {len(at99)} panels')

# ------------------------------------------------------------------ Figure 4: the six replication tests
if a.rep and os.path.exists(a.rep):
    R0 = {(r['type'], r['set']): r for r in json.load(open(a.rep))}
    PL = {(r['type'], r['set']): r for r in json.load(open(a.preload))} if a.preload and os.path.exists(a.preload) else {}
    keys = [(t, s) for t in ('intel', 'amd', 'arm') for s in ('cqadup', 'msmarco1m')]
    fig, ax = plt.subplots(figsize=(ps.FULL_WIDTH * 0.78, 2.05))
    for i, k in enumerate(keys):
        y = len(keys) - 1 - i
        for src, dy, filled, lab in ((R0, 0.14, True, 'pre-registered'), (PL, -0.14, False, 'preloaded (post hoc)')):
            r = src.get(k)
            if not r:
                continue
            ax.plot([r['lo'], r['hi']], [y + dy, y + dy], color=ps.ACCENT, lw=1.2)
            ax.plot(r['ratio'], y + dy, 'o', ms=4.2, mfc=ps.ACCENT if filled else 'white', mec=ps.ACCENT, mew=1.0,
                    label=lab if i == 0 else None, zorder=3)
    ax.axvline(1, color=ps.INK, lw=0.7, ls=':')
    ax.set_xscale('log'); ax.set_xlim(0.9, 3.4)
    ax.set_xticks([1, 1.5, 2, 3]); ax.set_xticklabels(['1', '1.5', '2', '3']); ax.minorticks_off()
    ax.set_yticks(range(len(keys)))
    ax.set_yticklabels([f"{TSHORT[t]}, {SN[s]}: {PNAME.get(R0[(t, s)]['rival'], R0[(t, s)]['rival'])}" for t, s in reversed(keys)])
    ax.set_xlabel('library time / sweet-ANN time (log scale)')
    ps.despine(ax, 'x'); ax.legend(loc='center left', bbox_to_anchor=(0.3, 0.42), fontsize=6.5)
    fig.tight_layout(); save(fig, 'forest.pdf')
print('figures written')
