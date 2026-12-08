# ~/.ss-eval/maxsim-analysis/venv-plot/bin/python -I paper/analysis/figures.py
#
# Post-freeze analysis code (not frozen). Builds every paper figure as vector PDF from the
# aggregate tables in paper/analysis/tables/*.json (no raw result file is read here), so a
# figure rebuilds with one command. Needs only matplotlib and numpy (a separate plotting
# venv; the frozen benchmark venv is not changed). Run mktex.py first: Figure 1 reads
# tables/fig_quality.json, which mktex.py writes from the same values as the nd.* and margin.* keys.
#
# Style: the shared style of both sweet-search papers (eval/paper-style/paperstyle.py).
# sweet-search has the one saturated colour (ACCENT); every other library a muted colour and its
# own marker, so identity never rests on colour alone. The sweep heatmap uses the diverging scale
# of the style file on log2(ratio) with a grey midpoint at ratio 1.
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'paper-style'))   # eval/paper-style (python -I: add it by path)

import matplotlib  # noqa: E402
matplotlib.use('pdf')
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
import numpy as np  # noqa: E402
import paperstyle as ps  # noqa: E402

T = os.path.join(HERE, 'tables')
FIG = os.path.join(os.path.dirname(HERE), 'figures')
PLAT = ['intel', 'amd', 'arm', 'm3max', 'epyc']
PNAME = {'intel': 'Intel (Granite Rapids)', 'amd': 'AMD (Zen 5)', 'arm': 'Graviton4', 'm3max': 'Apple M3 Max', 'epyc': 'EPYC (Zen 3)'}
LIB = {  # colour, marker, label
    'ours': (ps.ACCENT, ps.marker('sweet-search'), 'sweet-maxsim (int4)'),
    'numpy': (ps.colour('NumPy'), ps.marker('NumPy'), 'NumPy'),
    'torch': (ps.colour('PyTorch'), ps.marker('PyTorch'), 'PyTorch'),
    'maxsim_cpu': (ps.colour('maxsim-cpu'), ps.marker('maxsim-cpu'), 'maxsim-cpu'),
    'nextplaid': (ps.colour('NextPlaid'), ps.marker('NextPlaid'), 'NextPlaid'),
    'numkong': (ps.colour('NumKong'), ps.marker('NumKong'), 'NumKong (approximate)'),
    'torch_bf16': (ps.colour('PyTorch'), '<', 'PyTorch bf16'),
}
INK, MUTED, GRID = ps.INK, ps.MUTED, ps.GRID
SETS = [('agent-ho', 'Agent calls\npreviously examined'), ('gcsn-ho', 'CodeSearchNet calls\npreviously examined'),
        ('beir', 'BEIR calls, 20 sets\nfresh held-out')]
ps.apply()


def load(name):
    p = os.path.join(T, name)
    return json.load(open(p)) if os.path.exists(p) else {}


def libkey(row):
    if row['lib'] == 'torch' and row['itype'] == 'bf16':
        return 'torch_bf16'
    return row['lib'] if row['lib'] in LIB else None


def pr(x):
    """prose rounding of a percentage (as in mktex.py): integer, or one decimal below 10"""
    return f'{abs(x):.1f}' if abs(x) < 9.95 else f'{abs(x):.0f}'


def fig_quality():
    """Figure 1: (a) nDCG@10 by score source, two models x two datasets; (b) the synthetic NumKong check."""
    q = load('fig_quality.json')
    g = load('numkong_gap.json')
    if not q or not g:
        return
    fig = plt.figure(figsize=(ps.FULL_WIDTH, 2.3))
    axa = fig.add_axes([0.075, 0.2, 0.53, 0.66])
    axb = fig.add_axes([0.715, 0.2, 0.27, 0.66])
    groups = [('scifact|colbertv2', 'SciFact'), ('nfcorpus|colbertv2', 'NFCorpus'),
              ('scifact|answersmall', 'SciFact'), ('nfcorpus|answersmall', 'NFCorpus')]
    bars = [('F', 'float32, exact', dict(facecolor=ps.BASELINE)),
            ('K', 'int4 rule (contract S), our kernel', dict(facecolor=ps.ACCENT)),
            ('Cb', 'int4 renormalized (contract C)$^\\sharp$', dict(facecolor='white', edgecolor=ps.ACCENT, hatch='//////', lw=0.6)),
            ('NK', 'NumKong (approximate)', dict(facecolor=ps.colour('NumKong')))]
    w = 0.19
    for gi, (key, ds) in enumerate(groups):
        x0 = gi + (0.35 if gi >= 2 else 0)
        v = q['quality'][key]
        for bi, (src, _lab, kw) in enumerate(bars):
            x = x0 + (bi - 1.5) * (w + 0.015)
            axa.bar(x, v[src], width=w, zorder=3, **kw)
            if src == 'K':
                rel = (v['K'] - v['F']) / v['F'] * 100
                top = max(v[s_] for s_ in ('F', 'K', 'Cb', 'NK', 'bm25'))
                axa.text(x, top + 0.018, ('+' if rel > 0 else '−') + pr(rel) + '%', ha='center', va='bottom',
                         fontsize=6.4, color=ps.ACCENT_DARK, weight='bold')
        axa.plot([x0 - 2 * (w + 0.015), x0 + 2 * (w + 0.015)], [v['bm25']] * 2, color=INK, ls=(0, (3, 2)), lw=0.8, zorder=4)
        axa.text(x0, -0.075, ds, ha='center', va='top', fontsize=7, transform=axa.get_xaxis_transform())
    for xm, mk in ((0.5, 'ColBERTv2'), (2.85, 'answerai-colbert-small')):
        axa.text(xm, -0.2, mk, ha='center', va='top', fontsize=7.5, color=INK, transform=axa.get_xaxis_transform(), weight='bold')
    axa.set_xticks([]); axa.set_xlim(-0.55, 3.9)
    axa.set_ylim(0, 0.8); axa.set_ylabel('nDCG@10 ($k = 100$)')
    ps.despine(axa, 'y'); axa.spines['bottom'].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, **kw) for _s, _l, kw in bars] + [plt.Line2D([], [], color=INK, ls=(0, (3, 2)), lw=0.8)]
    labels = [lab for _s, lab, _k in bars] + ['BM25 order (no reranking)']
    fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(0.5, 1.0), ncol=5, fontsize=6.4, handlelength=1.6, columnspacing=1.2)
    axa.text(-0.1, 1.02, '(a)', transform=axa.transAxes, fontsize=8, weight='bold')
    # (b) NumKong rank correlation against the score gap (synthetic vectors, post hoc)
    m = q['margin_pct']
    lo_a, hi_a = sorted((m['nfcorpus|answersmall'], m['scifact|answersmall']))
    lo_c, hi_c = sorted((m['scifact|colbertv2'], m['nfcorpus|colbertv2']))
    axb.axvspan(lo_a, hi_a, color=ps.GRID, lw=0, zorder=0)
    axb.axvspan(lo_c, hi_c, color=ps.GRID, lw=0, zorder=0)
    axb.text(hi_a * 1.12, 0.03, 'answerai-\ncolbert-small', ha='left', va='bottom', fontsize=5.8, color=MUTED)  # right of its band, clear of the curves
    axb.text(math.sqrt(lo_c * hi_c), 0.03, 'ColBERTv2', ha='center', va='bottom', fontsize=5.8, color=MUTED, rotation=90)
    for dim, mk_, col in ((96, 'P', ps.colour('NumKong')), (128, 'o', ps.MAUVE)):
        rows = sorted((r for r in g['rows'] if r['dim'] == dim), key=lambda r: r['gap_median'])
        x = [r['gap_median'] * 100 for r in rows]
        axb.fill_between(x, [r['spearman_p25'] for r in rows], [r['spearman_p75'] for r in rows], color=col, alpha=0.15, lw=0)
        axb.plot(x, [r['spearman_median'] for r in rows], marker=mk_, color=col, ms=3, mec='white', mew=0.3, label=f'dimension {dim}')
    axb.set_xscale('log'); axb.set_xlim(0.03, 50)
    axb.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:g}'))
    axb.set_xlabel('first-to-tenth score gap (% of first)')
    axb.set_ylabel('NumKong rank correlation\nwith the exact order')
    axb.set_ylim(0, 1)
    ps.despine(axb, 'both')
    axb.legend(loc='upper left', fontsize=6.3, handlelength=1.4)
    axb.text(-0.36, 1.02, '(b)', transform=axb.transAxes, fontsize=8, weight='bold')
    fig.savefig(os.path.join(FIG, 'quality.pdf')); plt.close(fig)


def fig_contracts():
    """Figure 2: schematic of the scoring contracts for one query token and three document tokens.
    The cosines and decoded lengths are illustrative values, not data."""
    cos = [-0.20, -0.45, -0.70]           # cosine of the query token with each decoded document token
    ln = [1.05, 0.98, 1.01]               # length of each decoded int4 token; the stored norm n_j is 1
    stored = [c * l for c, l in zip(cos, ln)]   # <q/|q|, d_j> / n_j: keeps the decoded length
    m_s, m_c = max(stored), max(cos)
    f = lambda x, d=3: (f'{x:.{d}f}' if x >= 0 else '−' + f'{-x:.{d}f}')
    fig = plt.figure(figsize=(ps.FULL_WIDTH, 1.8))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 28); ax.axis('off')

    def box(x, y, w, h, text, ec=MUTED, fc='white', fs=6.6, color=INK, ha='center'):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.25,rounding_size=0.8', ec=ec, fc=fc, lw=0.7))
        ax.text(x + (w / 2 if ha == 'center' else 1.0), y + h / 2, text, ha=ha, va='center', fontsize=fs, color=color, linespacing=1.35)

    def arrow(x0, y0, x1, y1, color=MUTED):
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle='-|>', mutation_scale=7, lw=0.7, color=color))
    tab = '\n'.join(f'$\\hat d_{j + 1}$:  cos {f(c, 2)}   length {l:.2f}' for j, (c, l) in enumerate(zip(cos, ln)))
    box(1, 6, 22, 16, 'query token $q$, three decoded\nint4 document tokens $\\hat d_j$\n(stored norm $n_j = 1$)\n\n' + tab, ha='left', fs=6.2)
    ax.text(12, 25.5, 'one query token', ha='center', fontsize=7, color=INK, weight='bold')
    ax.text(41, 25.5, 'norm, then maximum over $j$', ha='center', fontsize=7, color=INK, weight='bold')
    ax.text(81, 25.5, 'clamp, then the per-token value', ha='center', fontsize=7, color=INK, weight='bold')
    box(29, 14.5, 25, 8, f'divide by the stored norm $n_j$\n(S, S-pre, S-pre-pad0)\nmax$_j$ = {f(m_s)}', ec=ps.ACCENT, color=ps.ACCENT_DARK)
    box(29, 3.5, 25, 8, f'divide by the decoded length $|\\hat d_j|$\n(C)\nmax$_j$ = {f(m_c)}')
    arrow(23.6, 16.5, 28.4, 18.5); arrow(23.6, 11.5, 28.4, 7.5)
    rules = [('S', 'max(0, $\\cdot$), always', f(max(0.0, m_s)), 21.0, True),
             ('S-pre', 'set per library (none here)', f(m_s), 15.3, False),
             ('S-pre-pad0', 'max(0, $\\cdot$) if padded', f(max(0.0, m_s)) + ' or ' + f(m_s), 9.6, False),
             ('C', 'none', f(m_c), 3.9, False)]
    for name, how, val, y, ours in rules:
        col = ps.ACCENT_DARK if ours else INK
        box(60, y - 2.3, 39, 4.6, '', ec=ps.ACCENT if ours else MUTED)
        ax.text(61.2, y, name, ha='left', va='center', fontsize=6.8, color=col, weight='bold')
        ax.text(72.0, y, how, ha='left', va='center', fontsize=6.2, color=col)
        ax.text(98.3, y, val, ha='right', va='center', fontsize=6.8, color=col, weight='bold')
        src = (54.6, 18.5) if name != 'C' else (54.6, 7.5)
        arrow(src[0], src[1], 59.4, y, color=ps.ACCENT if ours else MUTED)
    fig.savefig(os.path.join(FIG, 'contracts.pdf')); plt.close(fig)


def fig_ratios():
    sp = load('speed.json')['warm']
    plats = [p for p in PLAT if p in sp]
    libs = ['numpy', 'torch', 'torch_bf16', 'maxsim_cpu', 'nextplaid', 'numkong']
    fig, axes = plt.subplots(1, 3, figsize=(ps.FULL_WIDTH, 2.35), sharey=True)
    for ax, (w, title) in zip(axes, SETS):
        ax.axvline(1, color=INK, lw=0.8)
        ax.axvspan(0.25, 1, color=ps.GRID, alpha=0.5, lw=0, zorder=0)
        for i, p in enumerate(plats):
            rows = [r for r in sp[p].get(w, []) if 'ratio' in r]
            for j, L in enumerate(libs):
                cand = [r for r in rows if libkey(r) == L and (r['itype'] in ('f32', 'bf16') or L == 'numkong')]
                if L == 'numkong':
                    cand = [min(cand, key=lambda r: r['ratio'])] if cand else []
                cand = [r for r in cand if r['lib'] != 'numpy+blis']
                if not cand:
                    continue
                r = cand[0]
                y = i + (j - (len(libs) - 1) / 2) * 0.12
                c, m, _ = LIB[L]
                ax.errorbar(r['ratio'], y, xerr=[[r['ratio'] - r['lo']], [r['hi'] - r['ratio']]], fmt=m, color=c, ms=3.6,
                            mec='white', mew=0.4, elinewidth=0.9, capsize=0)
        ax.set_xscale('log')
        ax.set_xlim(0.25, 24)
        ax.set_xticks([0.25, 0.5, 1, 2, 4, 8, 16]); ax.set_xticklabels(['0.25', '0.5', '1', '2', '4', '8', '16'])
        ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ps.despine(ax, 'x')
        ax.set_title(title, color=INK)
    axes[0].text(0.5, -0.62, 'library\nfaster', ha='center', va='center', fontsize=6, color=MUTED)
    axes[0].text(2.0, -0.62, 'sweet-maxsim faster', ha='left', va='center', fontsize=6, color=ps.ACCENT_DARK)
    axes[0].set_ylim(len(plats) - 0.5, -0.95)
    axes[0].set_yticks(range(len(plats))); axes[0].set_yticklabels([PNAME[p] for p in plats])
    handles = [plt.Line2D([], [], marker=LIB[L][1], color=LIB[L][0], ls='', ms=4, label=LIB[L][2]) for L in libs]
    fig.supxlabel('library time / sweet-maxsim time, geometric mean over calls (above 1: sweet-maxsim faster); bars: 95% workload interval',
                  fontsize=7.5, color=INK, y=0.09)
    fig.legend(handles=handles, loc='lower center', ncol=6, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.savefig(os.path.join(FIG, 'ratios.pdf')); plt.close(fig)


def fig_sweep():
    sw = load('speed.json')['sweep']
    plats = [p for p in PLAT if p in sw]
    qs, pools, lens = [8, 32, 64], [1, 4, 16, 64, 256, 1024, 4096], ['nat', '32', '128', '512']
    cmap = LinearSegmentedColormap.from_list('div', ps.DIVERGING)
    norm = TwoSlopeNorm(vmin=-2, vcenter=0, vmax=2)
    fig, axes = plt.subplots(3, len(plats), figsize=(ps.FULL_WIDTH, 4.1), squeeze=False)
    for j, p in enumerate(plats):        # columns: CPUs; rows: query lengths
        for i, q in enumerate(qs):
            ax = axes[i][j]
            M = np.full((len(pools), len(lens)), np.nan); lab = [[''] * len(lens) for _ in pools]
            for a, d in enumerate(pools):
                for b, ln in enumerate(lens):
                    c = sw[p].get(f'q{q}-d{d}-len{ln}')
                    if c and c['best']:
                        M[a, b] = math.log2(c['best']['ratio'])
                        lab[a][b] = f"{c['best']['ratio']:.2f}"
            ax.imshow(M, cmap=cmap, norm=norm, aspect='auto')
            for a in range(len(pools)):
                for b in range(len(lens)):
                    if lab[a][b]:
                        ax.text(b, a, lab[a][b], ha='center', va='center', fontsize=4.6,
                                color='white' if abs(M[a, b]) > 1.2 else INK)
                    else:
                        ax.text(b, a, '—', ha='center', va='center', fontsize=4.6, color=MUTED)
            ax.set_xticks(range(len(lens))); ax.set_xticklabels(['nat.', '32', '128', '512'] if i == 2 else [], fontsize=5.8)
            ax.set_yticks(range(len(pools))); ax.set_yticklabels([str(x) for x in pools] if j == 0 else [], fontsize=5.8)
            ax.tick_params(length=0)
            for s in ax.spines.values():
                s.set_visible(False)
            if i == 0:
                ax.set_title(PNAME[p], color=INK, fontsize=7)
            if j == 0:
                ax.set_ylabel(f'{q} query tokens\ndocuments per call', color=INK, fontsize=6.5)
            if i == 2:
                ax.set_xlabel('tokens per document', fontsize=6.5)
    fig.tight_layout(w_pad=0.6, h_pad=0.6)
    fig.savefig(os.path.join(FIG, 'sweep.pdf')); plt.close(fig)


def fig_budget():
    bd = load('budget.json')
    bm25 = load('quality_extra.json').get('bm25', {})
    plats = [p for p in PLAT if p in bd]
    cells = ['scifact|colbertv2', 'nfcorpus|colbertv2', 'scifact|answersmall', 'nfcorpus|answersmall']
    fig, axes = plt.subplots(4, len(plats), figsize=(ps.FULL_WIDTH, 4.9), squeeze=False, sharey='row')
    for j, p in enumerate(plats):        # columns: CPUs; rows: dataset and model
        for i, cell in enumerate(cells):
            ax = axes[i][j]
            curves = bd[p].get(cell, {}).get('curves', {})
            fs = curves.get('f32store')
            if fs:
                ax.plot([x['p95_ms'] for x in fs['points']], [x['ndcg10'] for x in fs['points']], marker='x', color=INK, ls='--', ms=3, lw=0.9, zorder=4)
            for arm, c in sorted(curves.items(), key=lambda x: x[0] == 'ours'):
                if arm == 'f32store':
                    continue
                lab = c['label']
                if 'int4-self' in lab:
                    continue
                L = ('ours' if arm == 'ours' else 'torch_bf16' if lab.startswith('PyTorch, bf16') else
                     next((k for k, v in (('numpy', 'NumPy'), ('torch', 'PyTorch'), ('maxsim_cpu', 'maxsim-cpu'), ('nextplaid', 'NextPlaid'),
                                          ('numkong', 'NumKong')) if lab.startswith(v)), None))
                if L is None:
                    continue
                pts = [x for x in c['points'] if x['ndcg10'] is not None]
                ax.plot([x['p95_ms'] for x in pts], [x['ndcg10'] for x in pts], marker=LIB[L][1], color=LIB[L][0], ms=3.2 if L == 'ours' else 2.6,
                        lw=1.4 if L == 'ours' else 0.8, mec='white', mew=0.3, zorder=5 if L == 'ours' else 2)
            bm = bm25.get(f'{cell}|k100')
            if bm is not None:
                ax.axhline(bm, color=MUTED, ls=':', lw=0.9, zorder=1)
            ax.set_xscale('log')
            ps.despine(ax, 'both')
            ax.tick_params(labelsize=5.8)
            if i == 0:
                ax.set_title(PNAME[p], color=INK, fontsize=7)
            if j == 0:
                ds, mk = cell.split('|')
                ax.set_ylabel(f"{'SciFact' if ds == 'scifact' else 'NFCorpus'}, {'ColBERTv2' if mk == 'colbertv2' else 'answerai-small'}\nnDCG@10",
                              color=INK, fontsize=6.3)
            if i == 3:
                ax.set_xlabel('p95, ms', fontsize=6.5)
    handles = [plt.Line2D([], [], marker=LIB[L][1], color=LIB[L][0], ms=4, label=LIB[L][2])
               for L in ('ours', 'numpy', 'torch', 'torch_bf16', 'maxsim_cpu', 'nextplaid', 'numkong')]
    handles[-1] = plt.Line2D([], [], marker=LIB['numkong'][1], color=LIB['numkong'][0], ms=4, label='NumKong (approximate), every input type')
    handles.append(plt.Line2D([], [], marker='x', color=INK, ls='--', ms=4, label='float32 storage (constructed)'))
    handles.append(plt.Line2D([], [], color=MUTED, ls=':', label='BM25 order (no reranking)'))
    fig.legend(handles=handles, loc='lower center', ncol=5, bbox_to_anchor=(0.5, -0.005), fontsize=6.3)
    fig.tight_layout(rect=(0, 0.07, 1, 1), w_pad=0.4, h_pad=0.5)
    fig.savefig(os.path.join(FIG, 'budget.pdf')); plt.close(fig)


def fig_conc():
    cc = load('conc2.json')          # post-freeze rerun with the fixed harness (median of three runs)
    plats = [p for p in PLAT if p in cc]
    fig, axes = plt.subplots(2, len(plats), figsize=(ps.FULL_WIDTH, 3.2), squeeze=False)
    groups = {'ours': lambda a: a == 'ours', 'numpy': lambda a: a.startswith('numpy') and 'blis' not in a,
              'torch': lambda a: a.startswith('torch'), 'maxsim_cpu': lambda a: a.startswith('maxsim_cpu'),
              'nextplaid': lambda a: a.startswith('nextplaid'), 'numkong': lambda a: a.startswith('numkong')}
    for j, p in enumerate(plats):
        for i, fam in enumerate(('agent', 'gcsn')):
            ax = axes[i][j]
            arms = cc[p].get(fam, {})
            for L, pred in groups.items():
                xs, ys = [], []
                for n in (1, 4, 16):
                    best = [r['throughput'] for a, d in arms.items() if pred(a) for r in d['runs'] if r['type'] == 'closed' and r['callers'] == n]
                    if best:
                        xs.append(n); ys.append(max(best) / 1000)
                if xs:
                    ax.plot(xs, ys, marker=LIB[L][1], color=LIB[L][0], ms=3, lw=1.4 if L == 'ours' else 0.9, mec='white', mew=0.3,
                            zorder=5 if L == 'ours' else 2)
            ax.set_xscale('log', base=2); ax.set_xticks([1, 4, 16]); ax.set_xticklabels(['1', '4', '16'])
            ax.set_yscale('log')
            ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:g}'))
            ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
            ps.despine(ax, 'both')
            if i == 0:
                ax.set_title(PNAME[p], color=INK)
            if j == 0:
                ax.set_ylabel(f"{'Agent' if fam == 'agent' else 'CodeSearchNet'}\nthousand calls/s", color=INK)
            if i == 1:
                ax.set_xlabel('callers')
    handles = [plt.Line2D([], [], marker=LIB[L][1], color=LIB[L][0], ms=4, label=LIB[L][2]) for L in groups]
    fig.legend(handles=handles, loc='lower center', ncol=6, bbox_to_anchor=(0.5, -0.01))
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(os.path.join(FIG, 'conc.pdf')); plt.close(fig)


if __name__ == '__main__':
    os.makedirs(FIG, exist_ok=True)
    fig_quality(); fig_contracts(); fig_ratios(); fig_sweep(); fig_budget(); fig_conc()
    print('figures written to', FIG)
