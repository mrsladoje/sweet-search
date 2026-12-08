# numbers.tex and tables/*.tex of the paper draft from the analysis JSON (analyze.py --json).
#   python mktex.py results-paper.json [--extra extra.json]
# Every number in the prose is a \defnum here; tables are written whole. Nothing is typed by hand.
import argparse, collections, glob, hashlib, json, math, os, re, subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument('json'); ap.add_argument('--extra', help='JSON of extra numbers {key: value}'); ap.add_argument('--tails', help='tails_recall.py output'); ap.add_argument('--post', help='post_analyze.py output (post-freeze experiments)'); ap.add_argument('--rep', help='rep_analyze.py output (replication)'); ap.add_argument('--rep-describe', help='rep_describe.py output (replication, descriptive)'); ap.add_argument('--code-ablation', help='code_ablation.py output'); ap.add_argument('--floor', help='floor_analyze.py output'); ap.add_argument('--mech', help='mech_analyze.py output'); ap.add_argument('--recall-doc', help='recall_doc.py output'); ap.add_argument('--selfmatch', help='rep_selfmatch.py output'); ap.add_argument('--preload', help='rep_analyze.py output of the preload rerun'); ap.add_argument('--strong', help='strong_analyze.py output'); ap.add_argument('--sources', help='sources.py output (default: sources.json next to this script)')
a = ap.parse_args()
J = json.load(open(a.json))
TYPES = [t for t in ('intel', 'amd', 'arm', 'box', 'mac') if t in J['R']]
SETS = ['gcsn', 'd20k', 'advtest', 'fiqa', 'dall', 'quora', 'csn1m']  # by size
MODELS = ['CodeRankEmbed', 'jina-v2-base-code', 'bge-base-en-v1.5']
MSHORT = {'CodeRankEmbed': 'CRE', 'jina-v2-base-code': 'jina', 'bge-base-en-v1.5': 'bge'}
TNAME = {'intel': 'Intel', 'amd': 'AMD', 'arm': 'Graviton4', 'box': 'EPYC Milan VM', 'mac': 'M3 Max'}
# set and system names in print (the release keeps the identifiers)
SLABEL = {'gcsn': 'GCSN-7k', 'd20k': 'GCSN-20k', 'advtest': 'AdvTest', 'fiqa': 'FiQA', 'dall': 'GCSN-140k', 'quora': 'Quora', 'csn1m': 'GCSN-1M'}
PNAME = {'ours': 'ours', 'ours_cascade': 'ours', 'ours_walk': 'our walk', 'ours_scan': 'our scan', 'faiss_exact': 'FAISS exact',
         'faiss_bin_flat': 'FAISS binary flat', 'faiss_bin_hnsw': 'FAISS binary HNSW', 'faiss_hnsw_flat': 'FAISS HNSW float32',
         'faiss_hnsw_sq8': 'FAISS HNSW-SQ8', 'faiss_ivfpq_fs': 'FAISS IVF-PQ fast scan', 'faiss_rabitq_flat': 'FAISS RaBitQ flat',
         'faiss_rabitq_ivf': 'FAISS RaBitQ-IVF', 'faiss_rabitq_hnsw': 'FAISS RaBitQ-HNSW', 'hnswlib_f32': 'hnswlib',
         'usearch_f16': 'USearch float16', 'usearch_i8': 'USearch int8', 'usearch_b1_rescore': 'USearch binary HNSW',
         'diskann_vamana': 'DiskANN Vamana', 'svs_vamana_lvq': 'SVS Vamana LVQ', 'svs_vamana_leanvec': 'SVS Vamana LeanVec', 'scann': 'ScaNN'}
nums = {}


def pname(k):
    return PNAME.get(k, tex(k))


def f4(x):
    """Four decimals with a sign, never -0.0000."""
    return '0.0000' if abs(x) < 5e-5 else f'{x:+.4f}'


def tex(s):
    return str(s).replace('_', r'\_')


import sys
sys.path.insert(0, os.path.join(HERE, '..'))
from paperlib import ratio_ci, headline, dev_latency  # noqa: E402


def pfmt(p):
    """A p-value for a table: 4 decimals from 0.001 up, else m x 10^e (never 0.0000)."""
    if p >= 0.001:
        return f'{p:.4f}'
    if p < 1.0001e-4 and p > 0.9999e-4:  # (0 + 1) / (10,000 + 1): no bootstrap resample at or below the margin
        return '$<10^{-4}$'
    m, e = f'{p:.1e}'.split('e')
    return f'${m}\\times10^{{{int(e)}}}$'


def cell(est, lo, hi, wide=False):
    """A ratio with its interval; wide=True marks an interval wider than a factor of 10 (uninformative)."""
    s = f'{est:.2f}'
    if hi is not None and hi < 1:
        s = r'\loss{' + s + '}'
    if wide and lo and hi and hi / lo > 10:
        s += r'$^\ast$'
    return r'\rr{' + s + '}{' + (f'{lo:.2f}' if lo else '') + '}{' + (f'{hi:.2f}' if hi else '') + '}'


B = collections.defaultdict(dict)  # (t, s, m, f) -> system -> record
J['B'] = [r for r in J['B'] if not (r['type'] == 'box' and r['set'] == 'csn1m')]  # box: csn1m only partial (DiskANN)
J['A'] = [r for r in J['A'] if not (r['type'] == 'box' and r['set'] == 'csn1m')]
for r in J['B']:
    B[(r['type'], r['set'], r['model'], r['f'])][r['system']] = r

# ---- headline: ours vs the rival that was fastest on dev at f (frozen point), held-out, per CPU and fraction
for f in (0.98, 0.99, 0.995):
    rows, logs, logs_both = [], collections.defaultdict(list), collections.defaultdict(list)
    for s_ in SETS:
        for m in MODELS:
            line = [SLABEL[s_], MSHORT[m]]; any_ = False
            for t in TYPES:
                h = headline(B.get((t, s_, m, f), {}), t, s_, m, f)
                if not h:
                    line.append(''); continue
                any_ = True; o, rn, rv = h
                est, lo, hi = ratio_ci(o['round_us'], rv['round_us'])
                mark = ('' if o['meets_point'] else '$^\\dagger$') + ('' if rv['meets_point'] else '$^\\ddagger$')
                line.append(cell(est, lo, hi, wide=True) + mark)
                logs[t].append(math.log(est))
                if o['meets_point'] and rv['meets_point']:
                    logs_both[t].append(math.log(est))
            if any_:
                rows.append(' & '.join(line) + r' \\')
    tag = str(f).replace('.', '')
    gm = lambda v: f'{math.exp(sum(v) / len(v)):.2f} ({len(v)})' if v else ''
    with open(os.path.join(HERE, 'tables', f'headline-{tag}.tex'), 'w') as w:
        w.write('\n'.join(rows) + '\n\\midrule\n' + ' & '.join(['geomean', 'all'] + [gm(logs[t]) for t in TYPES]) + ' \\\\\n'
                + ' & '.join(['', 'both meet'] + [gm(logs_both[t]) for t in TYPES]) + ' \\\\\n')
    for t in TYPES:
        if logs[t]:
            nums[f'gm-{t}-{tag}'] = f'{math.exp(sum(logs[t]) / len(logs[t])):.2f}'
            nums[f'gmn-{t}-{tag}'] = str(len(logs[t]))
            nums[f'wins-{t}-{tag}'] = str(sum(1 for x in logs[t] if x > 0))
    allv = [x for v in logs.values() for x in v]
    if allv:
        nums[f'gm-all-{tag}'] = f'{math.exp(sum(allv) / len(allv)):.2f}'; nums[f'gmn-all-{tag}'] = str(len(allv))
        nums[f'wins-all-{tag}'] = str(sum(1 for x in allv if x > 0))
with open(os.path.join(HERE, 'tables', 'headline-cols.tex'), 'w') as w:
    w.write(' & '.join(TNAME[t] for t in TYPES))

# ---- which rival was fastest on dev (named), f = 0.99
rows = []
for s_ in SETS:
    for m in MODELS:
        line = [SLABEL[s_], MSHORT[m]]; any_ = False
        for t in TYPES:
            h = headline(B.get((t, s_, m, 0.99), {}), t, s_, m, 0.99)
            line.append(r'\tiny ' + pname(h[1]) if h else ''); any_ |= bool(h)
        if any_:
            rows.append(' & '.join(line) + r' \\')
open(os.path.join(HERE, 'tables', 'fastest-rival-099.tex'), 'w').write('\n'.join(rows) + '\n')

# ---- primary comparisons
P = J.get('primary') or []
rows = []
for p in P:
    if p.get('missing'):
        rows.append(f"{TNAME[p['type']]} & {SLABEL[p['set']]} & {MSHORT[p['model']]} & {pname(p['rival'])} & \\multicolumn{{5}}{{l}}{{no held-out record}} & fail \\\\"); continue
    rows.append(f"{TNAME[p['type']]} & {SLABEL[p['set']]} & {MSHORT[p['model']]} & {pname(p['rival'])} & {cell(p['ratio'], p['lo'], p['hi'])} & "
                f"{p['ours_meets']} ; {p['rival_meets']} & {p['mean_diff']:+.4f} & {p['lower']:+.4f} & {pfmt(p['p'])} & " + {True: 'pass', False: 'fail', None: 'descr.'}[p.get('holm_pass')] + " \\\\")
open(os.path.join(HERE, 'tables', 'primary.tex'), 'w').write('\n'.join(rows) + '\n')
nums['nprimary'] = str(len(P)) if P else '15'
nums['nprimarypass'] = str(sum(1 for p in P if p.get('holm_pass')))
nums['nconfirm'] = str(sum(1 for p in P if p.get('confirmatory')))
nums['ndescr'] = str(sum(1 for p in P if not p.get('confirmatory')))
nums['nprimaryfaster'] = str(sum(1 for p in P if not p.get('missing') and p['lo'] and p['lo'] > 1))
nums['nprimaryslower'] = str(sum(1 for p in P if not p.get('missing') and p['hi'] and p['hi'] < 1))

# ---- comparison (A) at C 400 / H 100, the smaller declared effort, one model per set kind
A = collections.defaultdict(list)
for r in J['A']:
    A[(r['type'], r['set'], r['model'], r['C'], r['H'], r['system'])].append(r)


def eff_val(e):
    """The declared effort as a tuple of its numbers in field order (ScaNN: leaves, then reorder), so the
    smaller of the two declared efforts sorts first for every family."""
    import re
    return tuple(float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?', e)) or (0.0,)


GENS = ['ours_scan', 'ours_walk', 'faiss_bin_flat', 'faiss_bin_hnsw', 'usearch_b1_rescore', 'hnswlib_f32', 'faiss_hnsw_flat',
        'faiss_rabitq_flat', 'faiss_rabitq_ivf', 'scann', 'diskann_vamana']
for t in TYPES:
    rows = []
    for s in SETS:
        m = 'bge-base-en-v1.5' if s in ('quora', 'fiqa') else 'CodeRankEmbed'
        line = [SLABEL[s]]; base = None
        recs = {}
        for g in GENS:
            v = sorted(A.get((t, s, m, 400, 100, g), []), key=lambda r: eff_val(r['effort']))
            recs[g] = v[0] if v and not (g == 'ours_scan' and s in ('quora', 'csn1m')) else None  # above 150k vectors our scan is the walk
        if not any(recs.values()):
            continue
        base = recs.get('ours_scan')
        for g in GENS:
            r = recs[g]
            line.append('' if not r else f"{r['us']:.0f}" + (r'\,{\tiny(' + f"{r['share']:.3f}" + ')}'))
        rows.append(' & '.join(line) + r' \\')
    open(os.path.join(HERE, 'tables', f'compA-{t}.tex'), 'w').write('\n'.join(rows) + '\n')
open(os.path.join(HERE, 'tables', 'compA-cols.tex'), 'w').write(' & '.join(r'\rotatebox{70}{' + pname(g) + '}' for g in GENS))

# ---- memory and cold start at f = 0.99 (one model per kind; largest sets)
for s in ('csn1m', 'quora', 'dall'):
    m = 'bge-base-en-v1.5' if s == 'quora' else 'CodeRankEmbed'
    rows = []
    for t in [t for t in TYPES if t != 'mac']:  # macOS: the rival harness's freed load buffers stay in the footprint (see text)
        d = B.get((t, s, m, 0.99), {})
        for k, x in sorted(d.items(), key=lambda kv: kv[1]['us']):
            rows.append(f"{TNAME[t]} & {pname(k)} & {x['us']:.0f} & {x['share']:.4f} & {(x['rss_mb'] or 0):.0f} & {('%.0f' % x['cold_ms']) if x.get('cold_ms') else ''} \\\\")
        if d:
            rows.append(r'\midrule')
    open(os.path.join(HERE, 'tables', f'mem-{s}.tex'), 'w').write('\n'.join(rows[:-1] if rows else rows) + '\n')

# ---- memory and cold start at 1M (csn1m, CodeRankEmbed, f = 0.99) per Linux AWS CPU
for t in ('intel', 'amd', 'arm'):
    d = B.get((t, 'csn1m', 'CodeRankEmbed', 0.99), {})
    o = d.get('ours_cascade'); riv = [(x['rss_mb'], k, x) for k, x in d.items() if not k.startswith('ours') and k != 'faiss_exact' and x.get('rss_mb')]
    if o and riv:
        nums[f'mem-ours-{t}'] = f"{o['rss_mb'] / 1024:.1f}"; nums[f'cold-ours-{t}'] = f"{o['cold_ms'] / 1000:.1f}" if o.get('cold_ms') else ''
        lo = min(riv); hi = max(riv)
        nums[f'mem-rivalmin-{t}'] = f"{lo[0] / 1024:.1f}"; nums[f'mem-rivalmin-sys-{t}'] = pname(lo[1])
        nums[f'mem-rivalmax-{t}'] = f"{hi[0] / 1024:.1f}"
        nums[f'mem-smaller-{t}'] = str(sum(1 for r in riv if r[0] < o['rss_mb'])); nums[f'mem-nriv-{t}'] = str(len(riv))
        cs = [x['cold_ms'] for _, _, x in riv if x.get('cold_ms')]
        nums[f'cold-rivalmin-{t}'] = f"{min(cs) / 1000:.1f}"; nums[f'cold-rivalmax-{t}'] = f"{max(cs) / 1000:.1f}"

# ---- build cost at 1M: one row per family (CodeRankEmbed), range over its build grid
rows = []
fam = collections.defaultdict(list)
for b in J.get('build') or []:
    if b['model'] == 'CodeRankEmbed':
        fam[b['family']].append(b)
for f, bs in sorted(fam.items(), key=lambda kv: min(b['wall_s'] for b in kv[1])):
    w = [b['wall_s'] for b in bs]; th = max(b['threads'] or 1 for b in bs); sz = [b['size_gb'] for b in bs]; pk = max(b['peak_gb'] for b in bs)
    rng = lambda v, fmt: (fmt % min(v)) if fmt % min(v) == fmt % max(v) else (fmt % min(v)) + '--' + (fmt % max(v))
    rows.append(f"{pname(f)} & {len(bs)} & {rng(w, '%.0f')} & {th} & {rng([x * th for x in w], '%.0f')} & {rng(sz, '%.2f')} & {pk:.1f} \\\\")
    if f == 'ours':
        nums['build-ours-s'] = f"{w[0]:,.0f}"; nums['build-ours-h'] = f"{w[0] / 3600:.1f}"; nums['build-ours-peak'] = f"{pk:.1f}"
open(os.path.join(HERE, 'tables', 'build.tex'), 'w').write('\n'.join(rows) + '\n')
allr = [b for bs in fam.values() for b in bs if b['family'] != 'ours']
if allr:
    nums['build-rival-max-s'] = f"{max(b['wall_s'] for b in allr):,.0f}"
    nums['build-rival-max-cores'] = f"{max(b['wall_s'] * (b['threads'] or 1) for b in allr):,.0f}"

# ---- power of the primary comparisons (dev, from the frozen shortlists)
rows = []
for t in ('intel', 'amd', 'arm'):
    for p in json.load(open(os.path.join(HERE, '..', 'shortlists', f'shortlist-{t}.json')))['meta']['primary']:
        rows.append(f"{TNAME[t]} & {SLABEL[p['set']]} & {MSHORT[p['model']]} & {pname(p['rival'])} & {p['ours_us']:.0f} & {p['rival_us']:.0f} & "
                    f"{p['n_clusters_ho']} & {p['se_ho']:.4f} & {p['power_analytic']:.2f} & {p['power_sim']:.2f} \\\\")
open(os.path.join(HERE, 'tables', 'power.tex'), 'w').write('\n'.join(rows) + '\n')

# ---- prose counts at f = 0.99 (B): large sets (Quora, csn1m) and small code sets (gcsn, d20k, advtest)
def cells(sets, f=0.99):
    out = []
    for t in TYPES:
        for s in sets:
            for m in MODELS:
                h = headline(B.get((t, s, m, f), {}), t, s, m, f)
                if h:
                    out.append((t, s, m) + ratio_ci(h[0]['round_us'], h[2]['round_us']))
    return out
for tag, sets in (('large', ('quora', 'csn1m')), ('small', ('gcsn', 'd20k', 'advtest')), ('mid', ('fiqa', 'dall'))):
    c = cells(sets)
    nums[f'n-{tag}'] = str(len(c))
    nums[f'faster-{tag}'] = str(sum(1 for x in c if x[4] and x[4] > 1))
    nums[f'slower-{tag}'] = str(sum(1 for x in c if x[5] and x[5] < 1))
    nums[f'gm-{tag}'] = f"{math.exp(sum(math.log(x[3]) for x in c) / len(c)):.2f}" if c else ''
    nums[f'min-{tag}'] = f"{min(x[3] for x in c):.2f}" if c else ''
    nums[f'max-{tag}'] = f"{max(x[3] for x in c):.2f}" if c else ''
# (A) at C 400 / H 100: fastest other generator that retains >= 0.99 vs the faster of our two generators
ra, lowq, lowq_part = [], 0, 0
for t in TYPES:
    for s in SETS:
        m = 'bge-base-en-v1.5' if s in ('quora', 'fiqa') else 'CodeRankEmbed'
        best = {}
        for g in GENS:
            v = sorted(A.get((t, s, m, 400, 100, g), []), key=lambda r: eff_val(r['effort']))
            if v and not (g == 'ours_scan' and s in ('quora', 'csn1m')):
                best[g] = v[0]
        ours = [best[g] for g in ('ours_scan', 'ours_walk') if g in best]
        oth = [r for g, r in best.items() if not g.startswith('ours') and r['share'] >= 0.99]
        lowq += sum(1 for g, r in best.items() if not g.startswith('ours') and r['share'] < 0.99)
        lowq_part += sum(1 for g, r in best.items() if g in ('faiss_rabitq_ivf', 'scann') and r['share'] < 0.99)
        if ours and oth:
            ra.append(min(r['us'] for r in oth) / min(r['us'] for r in ours))
if ra:
    nums['A-min'] = f'{min(ra):.1f}'; nums['A-max'] = f'{max(ra):.1f}'; nums['A-n'] = str(len(ra))
    nums['A-gm'] = f'{math.exp(sum(math.log(x) for x in ra) / len(ra)):.1f}'; nums['A-oursbest'] = str(sum(1 for x in ra if x > 1))
nums['A-lowq'] = str(lowq); nums['A-lowq-part'] = str(lowq_part); nums['A-lowq-graph'] = str(lowq - lowq_part)
nA = sum(1 for r in J['A']); nums['A-records'] = f'{nA:,}'
nums['B-records'] = f"{len(J['B']):,}"

# ---- tuning budget: distinct dev configurations of (B) per (set, model), from the frozen plans (first sweep + widening)
import glob
tb = collections.defaultdict(lambda: collections.defaultdict(set))
for t in ('intel', 'amd', 'arm'):
    for f in glob.glob(os.path.join(HERE, '..', 'plans', f'q-{t}', 'dev', '*.json')) + glob.glob(os.path.join(HERE, '..', 'plans', f'w-{t}', 'dev', '*.json')):
        for j in json.load(open(f))['jobs']:
            if j.get('comparison') == 'B' and j.get('kind', 'timing') == 'timing':
                tb[t][j['system']].add((j['set'], j['model'], json.dumps({x: j.get(x) for x in ('family', 'build_params', 'search', 'S1', 'EF')}, sort_keys=True)))
syss = sorted({k for v in tb.values() for k in v}, key=lambda k: (-len(tb['intel'].get(k, ())), k))
rows = []
for k in syss:
    n = {t: len(tb[t].get(k, ())) for t in ('intel', 'amd', 'arm')}
    sm = {t: len({(a, b) for a, b, _ in tb[t].get(k, ())}) or 1 for t in n}
    rows.append(pname(k) + ' & ' + ' & '.join((f"{n[t] / sm[t]:.0f}" if n[t] else '') for t in ('intel', 'amd', 'arm')) + r' \\')
    if k == 'ours_cascade':
        nums['tune-ours'] = f"{n['intel'] / sm['intel']:.0f}"
nums['tune-max'] = f"{max(len(v) / (len({(a, b) for a, b, _ in v}) or 1) for v in tb['intel'].values()):.0f}"
open(os.path.join(HERE, 'tables', 'tuning.tex'), 'w').write('\n'.join(rows) + '\n')

# ---- held-out re-test of the dev points at f = 0.99: point estimate and bound, ours vs rivals
for who, sel in (('ours', lambda k: k == 'ours_cascade'), ('riv', lambda k: not k.startswith('ours') and k != 'faiss_exact')):
    rr = [r for r in J['B'] if r['f'] == 0.99 and sel(r['system'])]
    nums[f'ret-{who}-n'] = f'{len(rr):,}'
    nums[f'ret-{who}-point'] = f"{sum(r['meets_point'] for r in rr):,}"; nums[f'ret-{who}-bound'] = f"{sum(r['meets_bound'] for r in rr):,}"
    nums[f'ret-{who}-boundpct'] = f"{100 * sum(r['meets_bound'] for r in rr) / len(rr):.0f}"
    nums[f'ret-{who}-pointpct'] = f"{100 * sum(r['meets_point'] for r in rr) / len(rr):.0f}"

# ---- slow rounds: a round whose median exceeds 3x the fastest round of the same point (B and A)
slow = collections.Counter(); tot = collections.Counter(); moved = 0
for r in J['B'] + J['A']:
    if r['system'] == 'ours_scan' and r['set'] in ('quora', 'csn1m'):
        continue  # the scan does not exist above 150k vectors (these rows repeat the walk)
    who = 'ours' if r['system'].startswith('ours') else 'riv'
    lo = min(r['round_us']); n = sum(1 for x in r['round_us'] if x > 3 * lo)
    slow[who] += n; tot[who] += len(r['round_us'])
    if who == 'ours' and n * 2 >= len(r['round_us']) and n:
        moved += 1
for who in ('ours', 'riv'):
    nums[f'slow-{who}'] = f'{slow[who]:,}'; nums[f'rounds-{who}'] = f'{tot[who]:,}'
nums['slow-ours-pct'] = f"{100 * slow['ours'] / tot['ours']:.1f}"
nums['slow-moved'] = str(moved)

# ---- (A) over every model, budget and effort: is the fastest generator that keeps >= 0.99 always ours?
cellsA = collections.defaultdict(list)
for r in J['A']:
    if r['system'] == 'ours_scan' and r['set'] in ('quora', 'csn1m'):
        continue
    cellsA[(r['type'], r['set'], r['model'], r['C'], r['H'], r['effort'] if not r['system'].startswith('ours') else 'x')].append(r)
cellsA2 = collections.defaultdict(list)
for r in J['A']:
    if r['system'] == 'ours_scan' and r['set'] in ('quora', 'csn1m'):
        continue
    cellsA2[(r['type'], r['set'], r['model'], r['C'], r['H'])].append(r)
nA = exc = noours = 0
for k, v in cellsA2.items():
    ok = [r for r in v if r['share'] >= 0.99]
    if not ok:
        continue
    nA += 1
    if not any(r['system'].startswith('ours') for r in ok):
        noours += 1
    elif not min(ok, key=lambda r: r['us'])['system'].startswith('ours'):
        exc += 1
byC = collections.Counter(); totC = collections.Counter()
for k, v in cellsA2.items():
    band = 'small' if k[3] <= 200 else ('400' if k[3] == 400 else '1000')
    totC[band] += 1
    ok = [r for r in v if r['share'] >= 0.99]
    if ok and not any(r['system'].startswith('ours') for r in ok):
        byC[band] += 1
for band in ('small', '400', '1000'):
    nums[f'Aonly-{band}'] = str(byC[band]); nums[f'Atot-{band}'] = str(totC[band])
nums['Aall-n'] = f'{nA:,}'; nums['Aall-exc'] = str(exc); nums['Aall-noours'] = str(noours)
lowest = collections.defaultdict(lambda: 9.0)
for r in J['A']:
    if r['C'] == 400 and r['H'] == 100:
        lowest[r['system']] = min(lowest[r['system']], r['share'])
for g in ('ours_walk', 'ours_scan', 'faiss_bin_hnsw', 'scann', 'hnswlib_f32'):
    if g in lowest:
        nums[f'Aall-min-{g}'] = f'{100 * lowest[g]:.1f}'

# ---- the int8 screen (A): H = C (no screen) vs H = 100 at C = 400, our walk, smaller effort, same rows
scr = []
for r in J['A']:
    if r['system'] == 'ours_walk' and r['C'] == 400 and r['H'] == 400:
        twin = [x for x in J['A'] if x['system'] == 'ours_walk' and x['C'] == 400 and x['H'] == 100 and x['type'] == r['type']
                and x['set'] == r['set'] and x['model'] == r['model'] and x['effort'] == r['effort']]
        if twin:
            scr.append((r['us'] / twin[0]['us'], r['share'] - twin[0]['share']))
if scr:
    q = np.percentile([x[0] for x in scr], [10, 50, 90])
    nums['screen-p10'], nums['screen-med'], nums['screen-p90'] = (f'{x:.1f}' for x in q)
    nums['screen-n'] = str(len(scr))
    nums['screen-tmin'] = f'{min(x[0] for x in scr):.1f}'; nums['screen-tmax'] = f'{max(x[0] for x in scr):.1f}'
    nums['screen-qmin'] = f'{min(x[1] for x in scr):+.4f}'; nums['screen-qmax'] = f'{max(x[1] for x in scr):+.4f}'

# ---- power range of the primary pairs (dev)
pa, ps = [], []
for t in ('intel', 'amd', 'arm'):
    for q in json.load(open(os.path.join(HERE, '..', 'shortlists', f'shortlist-{t}.json')))['meta']['primary']:
        pa.append(q['power_analytic']); ps.append(q['power_sim'])
nums['powermin-a'] = f'{min(pa):.2f}'; nums['powermin-s'] = f'{min(ps):.2f}'; nums['powermax'] = f'{max(pa + ps):.2f}'

# ---- sensitivity of the (B) headline at f = 0.99: (1) estimator exp(mean log rival - mean log ours) over rounds
# (the first post-freeze script), (2) cells where ours misses f or has no point counted
def gm_of(v):
    return f'{math.exp(sum(v) / len(v)):.2f}' if v else ''
sens = collections.defaultdict(list)
for t in TYPES:
    if t == 'box':
        pass
    for s_ in SETS:
        for m in MODELS:
            h = headline(B.get((t, s_, m, 0.99), {}), t, s_, m, 0.99)
            if not h:
                continue
            o, rn, rv = h
            ml = sum(math.log(x) for x in rv['round_us']) / len(rv['round_us']) - sum(math.log(x) for x in o['round_us']) / len(o['round_us'])
            grp = 'large' if s_ in ('quora', 'csn1m') else ('small' if s_ in ('gcsn', 'd20k', 'advtest') else 'mid')
            sens['meanlog-' + grp].append(ml); sens['meanlog-all'].append(ml)
            sens['median-' + grp].append(math.log(ratio_ci(o['round_us'], rv['round_us'])[0]))
for k, v in sens.items():
    nums['sens-' + k] = gm_of(v)
    if k.startswith('meanlog'):
        nums['sens-' + k + '-wins'] = str(sum(1 for x in v if x > 0)); nums['sens-' + k + '-n'] = str(len(v))
# cells at f where a dev rival exists but ours has no frozen point or misses f on held-out
for f in (0.99, 0.995):
    tag = str(f).replace('.', '')
    miss = nopt = tot = 0
    for t in TYPES:
        for s_ in SETS:
            for m in MODELS:
                d = B.get((t, s_, m, f), {})
                if not any(not k.startswith('ours') and k != 'faiss_exact' for k in d):
                    continue
                tot += 1; o = d.get('ours_cascade')
                if not o:
                    nopt += 1
                elif not o['meets_point']:
                    miss += 1
    nums[f'ours-nopoint-{tag}'] = str(nopt); nums[f'ours-miss-{tag}'] = str(miss); nums[f'cells-{tag}'] = str(tot)

# ---- (A) with the rescoring-speed gap removed: per CPU, the time per rescored vector from the H sweep at C = 1000
# (H 50 -> 1000; the generator output is fixed), ours vs the rivals' shared C++ path; rival cells at H = 100 are
# reduced by (rival cost - our cost) x 100 and the next-fastest / ours ratio recomputed (a model-based estimate)
per = collections.defaultdict(lambda: collections.defaultdict(list))
idx = collections.defaultdict(dict)
for r in J['A']:
    if r['C'] == 1000 and r['H'] in (50, 1000):
        idx[(r['type'], r['set'], r['model'], r['system'], r['effort'])][r['H']] = r['us']
for (t, s_, m, g, e), v in idx.items():
    if 50 in v and 1000 in v and not (g == 'ours_scan' and s_ in ('quora', 'csn1m')):
        per[t]['ours' if g.startswith('ours') else 'riv'].append((v[1000] - v[50]) / 950)
gap = {t: float(np.median(per[t]['riv']) - np.median(per[t]['ours'])) for t in per if per[t]['riv'] and per[t]['ours']}
for t in ('intel', 'amd', 'arm'):
    if t in gap:
        nums[f'rescore-ours-{t}'] = f"{np.median(per[t]['ours']):.2f}"; nums[f'rescore-riv-{t}'] = f"{np.median(per[t]['riv']):.2f}"
        nums[f'rescore-x-{t}'] = f"{np.median(per[t]['riv']) / np.median(per[t]['ours']):.1f}"
ra2 = []
for t in TYPES:
    for s_ in SETS:
        m = 'bge-base-en-v1.5' if s_ in ('quora', 'fiqa') else 'CodeRankEmbed'
        best = {}
        for g in GENS:
            v = sorted(A.get((t, s_, m, 400, 100, g), []), key=lambda r: eff_val(r['effort']))
            if v and not (g == 'ours_scan' and s_ in ('quora', 'csn1m')):
                best[g] = v[0]
        ours = [best[g]['us'] for g in ('ours_scan', 'ours_walk') if g in best]
        oth = [r['us'] - max(0.0, gap.get(t, 0.0)) * 100 for g, r in best.items() if not g.startswith('ours') and r['share'] >= 0.99]
        if ours and oth and t in gap:
            ra2.append(min(oth) / min(ours))
if ra2:
    nums['A-adj-min'] = f'{min(ra2):.2f}'; nums['A-adj-gm'] = f'{math.exp(sum(math.log(x) for x in ra2) / len(ra2)):.2f}'
    nums['A-adj-n'] = str(len(ra2)); nums['A-adj-ours'] = str(sum(1 for x in ra2 if x > 1))

# ---- our frozen (B) points below the product's stage-1 floor: S1 < min(400, 1.5 x max(40, 10 k)), k = k_v
from paperlib import SL_TYPE  # noqa: E402
import paperlib  # noqa: E402
below = 0
for r in J['B']:
    if r['system'] == 'ours_cascade' and r['f'] == 0.99:
        paperlib.dev_latency(r['type'], r['set'], r['model'], 'ours_cascade', 0.99)  # loads the shortlist
        kv = paperlib._sl[SL_TYPE[r['type']]][r['set']][r['model']]['k_v']
        if r['point']['S1'] < min(400, 1.5 * max(40, 10 * kv)):
            below += 1
nums['ours-below-floor'] = str(below)

# ---- distinct measurements; repeated walk rows
nums['B-distinct'] = f"{len({(r['type'], r['set'], r['model'], json.dumps(r['point'], sort_keys=True)) for r in J['B']}):,}"
nums['A-scanrows'] = str(sum(1 for r in J['A'] if r['system'] == 'ours_scan' and r['set'] in ('quora', 'csn1m')))
for t in ('box', 'mac'):
    rr = collections.Counter(r['rounds'] for r in J['B'] if r['type'] == t)
    if rr:
        nums[f'R-{t}'] = str(rr.most_common(1)[0][0])

# ---- the same cells at every fraction: cells with a headline pair at 0.98, 0.99 and 0.995
common = None
vals = {}
for f in (0.98, 0.99, 0.995):
    cur = {}
    for t in TYPES:
        for s_ in SETS:
            for m in MODELS:
                h = headline(B.get((t, s_, m, f), {}), t, s_, m, f)
                if h:
                    cur[(t, s_, m)] = math.log(ratio_ci(h[0]['round_us'], h[2]['round_us'])[0])
    vals[f] = cur; common = set(cur) if common is None else common & set(cur)
for f in (0.98, 0.99, 0.995):
    tag = str(f).replace('.', '')
    v = [vals[f][k] for k in common]
    nums[f'common-gm-{tag}'] = f'{math.exp(sum(v) / len(v)):.2f}' if v else ''
nums['common-n'] = str(len(common or ()))

# ---- tail latency and recall@10 of the headline pairs at f = 0.99 (tails_recall.py)
if a.tails:
    T = json.load(open(a.tails)); pr = collections.defaultdict(dict)
    for r in T:
        if not (r['type'] == 'box' and r['set'] == 'csn1m'):
            pr[(r['type'], r['set'], r['model'])][r['role']] = r
    both = [v for v in pr.values() if 'ours' in v and 'rival' in v]
    for q in ('p50', 'p95', 'p99'):
        v = [math.log(x['rival'][q] / x['ours'][q]) for x in both]
        nums[f'tail-{q}'] = f'{math.exp(sum(v) / len(v)):.2f}'
        nums[f'tail-{q}-wins'] = str(sum(1 for x in v if x > 0))
    nums['tail-n'] = str(len(both))
    ro = sorted(x['ours']['recall10'] for x in both); rr = sorted(x['rival']['recall10'] for x in both)
    nums['rec-ours-min'] = f'{ro[0]:.2f}'; nums['rec-ours-med'] = f'{ro[len(ro) // 2]:.2f}'
    nums['rec-riv-min'] = f'{rr[0]:.2f}'; nums['rec-riv-med'] = f'{rr[len(rr) // 2]:.2f}'
    nums['rec-ours-below09'] = str(sum(1 for x in ro if x < 0.9))
    # the same operating point gives byte-identical lists on every CPU: count distinct (set, model, point) too
    dp = {}
    for (t, s_, m), v in pr.items():
        if 'ours' in v and 'rival' in v:
            rb = B.get((t, s_, m, 0.99), {}).get(v['ours']['system'])
            if rb:
                dp[(s_, m, json.dumps(rb.get('point'), sort_keys=True))] = (v['ours']['recall10'], rb['meets_point'])
    lowd = [x for x in dp.values() if x[0] < 0.9]
    nums['rec-dist-n'] = str(len(dp)); nums['rec-dist-low'] = str(len(lowd))
    nums['rec-dist-low-meet'] = str(sum(1 for x in lowd if x[1]))
    nums['rec-dist-min'] = f'{min(x[0] for x in dp.values()):.2f}'

# ---- post-freeze experiments (post_analyze.py): generator-only times, shared-stage gap, slow rounds, (B) rerun
if a.post:
    PJ = json.load(open(a.post))
    PA = [r for r in PJ['PA'] if r['set'] not in ('quora', 'csn1m') or r['conf']['system'] != 'ours_scan']
    G = collections.defaultdict(list)
    for r in PA:
        G[(r['type'], r['set'])].append(r)
    eq, best_ours, best_any, cells_pa = [], 0, 0, 0
    gap = collections.defaultdict(lambda: ([], []))
    rows = []
    for (t, s_), rs in sorted(G.items(), key=lambda kv: (kv[0][0], SETS.index(kv[0][1]))):
        ours_fixed = {int(r['conf']['ef']): r for r in rs if r['conf']['system'] == 'ours_walk' and r['conf']['env']}
        for r in rs:
            c = r['conf']
            if c['system'] in ('faiss_bin_hnsw', 'usearch_b1_rescore', 'hnswlib_f32', 'faiss_hnsw_flat') and (c['build'] or {}).get('M') == 64:
                o = ours_fixed.get(int((c['search'] or {}).get('ef', 0)))
                if o:
                    eq.append((t, s_, c['system'], r['gen'] / o['gen']))
            (gap[t][0] if c['system'].startswith('ours') else gap[t][1]).append(r['rest'])
        ok = [r for r in rs if r['share'] >= 0.99]
        if ok:
            cells_pa += 1
            w = min(ok, key=lambda r: r['gen'])
            best_ours += w['conf']['system'].startswith('ours')
            ob = min((r for r in ok if r['conf']['system'].startswith('ours')), key=lambda r: r['gen'], default=None)
            rb = min((r for r in ok if not r['conf']['system'].startswith('ours')), key=lambda r: r['gen'], default=None)
            if ob and rb:
                rows.append(f"{TNAME[t]} & {SLABEL[s_]} & {ob['gen']:.0f} & {pname(rb['conf']['system'])} & {rb['gen']:.0f} & {rb['gen'] / ob['gen']:.1f} \\\\")
    open(os.path.join(HERE, 'tables', 'post-gen.tex'), 'w').write('\n'.join(rows) + '\n')
    if eq:
        v = [x[3] for x in eq]
        nums['post-eq-min'] = f'{min(v):.1f}'; nums['post-eq-max'] = f'{max(v):.1f}'
        nums['post-eq-gm'] = f'{math.exp(sum(math.log(x) for x in v) / len(v)):.1f}'; nums['post-eq-n'] = str(len(v))
        nums['post-eq-ours'] = str(sum(1 for x in v if x > 1))
        for tag, fams in (('b', ('faiss_bin_hnsw', 'usearch_b1_rescore')), ('f', ('hnswlib_f32', 'faiss_hnsw_flat'))):
            w = [x[3] for x in eq if x[2] in fams]
            nums[f'post-eq{tag}-min'] = f'{min(w):.1f}'; nums[f'post-eq{tag}-max'] = f'{max(w):.1f}'
            nums[f'post-eq{tag}-gm'] = f'{math.exp(sum(math.log(x) for x in w) / len(w)):.1f}'; nums[f'post-eq{tag}-n'] = str(len(w))
    nums['post-best-ours'] = str(best_ours); nums['post-cells'] = str(cells_pa)
    for t, (o_, r_) in gap.items():
        if o_ and r_:
            nums[f'post-shared-ours-{t}'] = f'{np.median(o_):.0f}'; nums[f'post-shared-riv-{t}'] = f'{np.median(r_):.0f}'
            nums[f'post-shared-x-{t}'] = f'{np.median(r_) / np.median(o_):.1f}'
    allrows = PJ['PA'] + PJ['PB']
    so = sum(r['slow'] for r in allrows if r['conf']['system'].startswith('ours')); sr = sum(r['slow'] for r in allrows if not r['conf']['system'].startswith('ours'))
    nums['post-slow-ours'] = str(so); nums['post-slow-riv'] = str(sr)
    nums['post-slowA-n'] = str(sum(r['slow'] for r in PJ['PA'] if r['conf']['system'].startswith('ours')))
    # generator time alone on the smallest set: FAISS binary flat (default heap) / our scan, per AWS CPU
    fsr = []
    for t in ('intel', 'amd', 'arm'):
        g_ = {r['conf']['system']: r['gen'] for r in PJ['PA'] if r['type'] == t and r['set'] == 'gcsn' and r['conf']['system'] in ('faiss_bin_flat', 'ours_scan') and r.get('gen')}
        if len(g_) == 2:
            fsr.append(g_['faiss_bin_flat'] / g_['ours_scan'])
    if fsr:
        nums['post-fs-min'] = f'{min(fsr):.1f}'; nums['post-fs-max'] = f'{max(fsr):.1f}'
    nums['post-rounds-ours'] = str(sum(r['rounds'] for r in allrows if r['conf']['system'].startswith('ours')))
    nums['post-rounds-riv'] = str(sum(r['rounds'] for r in allrows if not r['conf']['system'].startswith('ours')))
    sf = [f for r in allrows for f in r['slow_faults'] if f is not None]; ff = [f for r in allrows if r['conf']['system'].startswith('ours') for f in r['fast_faults'] if f is not None]
    if sf:
        nums['post-slow-faults-min'] = f'{min(sf):,}'; nums['post-slow-faults-med'] = f'{int(np.median(sf)):,}'
    if ff:
        nums['post-fast-faults-med'] = f'{int(np.median(ff)):,}'; nums['post-fast-faults-p99'] = f'{int(np.percentile(ff, 99)):,}'
    # (B) rerun on Quora and csn1m
    PBg = collections.defaultdict(dict)
    for r in PJ['PB']:
        c = r['conf']; role = 'native' if c['kind'] == 'native' else ('default' if c['system'] == 'ours_cascade' and c['S1'] == 400 and c['EF'] == 400 else ('ours' if c['system'] == 'ours_cascade' else 'rival'))
        PBg[(r['type'], r['set'], r['model'])].setdefault(role, r)
    rat, nat, dq, dt = [], [], [], []
    rows = []
    for (t, s_, m), d in sorted(PBg.items()):
        o, rv = d.get('ours'), d.get('rival')
        if o and rv:
            est, lo, hi = ratio_ci(o['round_us'], rv['round_us']); rat.append(math.log(est))
            rows.append(f"{TNAME[t]} & {SLABEL[s_]} & {MSHORT[m]} & {pname(rv['conf']['system'])} & {cell(est, lo, hi)} & {o['slow']} & "
                        + (f"{d['native']['native_share']:.2f}" if 'native' in d else '') + ' & '
                        + (f"{d['default']['us'] / o['us']:.2f} / {d['default']['share']:.4f}" if 'default' in d else '') + ' \\\\')
        if 'native' in d:
            nat.append(d['native']['native_share'])
        if o and 'default' in d:
            dt.append(d['default']['us'] / o['us']); dq.append(d['default']['share'])
    open(os.path.join(HERE, 'tables', 'post-b.tex'), 'w').write('\n'.join(rows) + '\n')
    if rat:
        nums['postb-gm'] = f'{math.exp(sum(rat) / len(rat)):.2f}'; nums['postb-n'] = str(len(rat)); nums['postb-wins'] = str(sum(1 for x in rat if x > 0))
    if nat:
        nums['postb-native-min'] = f'{100 * min(nat):.0f}'; nums['postb-native-max'] = f'{100 * max(nat):.0f}'; nums['postb-native-med'] = f'{100 * float(np.median(nat)):.0f}'
    if dt:
        nums['postb-default-tmin'] = f'{min(dt):.1f}'; nums['postb-default-tmax'] = f'{max(dt):.1f}'; nums['postb-default-qmin'] = f'{min(dq):.4f}'

# ---- replication (rep_analyze.py, pre-registered tests)
if a.rep:
    RJ = json.load(open(a.rep)); rows = []
    SN = {'cqadup': 'CQADupStack', 'msmarco1m': 'MS MARCO'}
    for r in RJ:
        if 'missing' in r:
            rows.append(f"{TNAME[r['type']]} & {SN[r['set']]} & {pname(r['rival'] or '')} & \\multicolumn{{8}}{{l}}{{{tex(r['missing'])}}} \\\\"); continue
        yn = lambda b: 'yes' if b else 'no'
        rows.append(f"{TNAME[r['type']]} & {SN[r['set']]} & {pname(r['rival'])} & {r['instances']} & {r['rounds']} & {r['ours_us']:.0f} & {r['rival_us']:.0f} & "
                    f"{cell(r['ratio'], r['lo'], r['hi'])} & {pfmt(r['p_latency'])} & {'pass' if r.get('holm_latency') else 'fail'} \\\\")
    open(os.path.join(HERE, 'tables', 'rep.tex'), 'w').write('\n'.join(rows) + '\n')
    RD = {(x['type'], x['set']): x for x in json.load(open(a.rep_describe))} if a.rep_describe else {}
    fl = lambda x: f'{math.floor(x * 1e4) / 1e4:.4f}'  # lower bounds rounded down
    rows = []
    for r in RJ:
        if 'missing' in r:
            continue
        d = RD.get((r['type'], r['set']))
        sh = (lambda nm: f"{d['share_' + nm]:.4f} [{fl(d['share_' + nm + '_lower'])}]") if d else (lambda nm: '')
        rows.append(f"{TNAME[r['type']]} & {SN[r['set']]} & {(d['q_exact'] if d else r['q_exact']):.4f} & {sh('ours')} & {sh('rival')} & "
                    f"{r['mean_diff']:+.4f} & {r['lower']:+.4f} & {r['margin']:+.4f} & {pfmt(r['p_quality'])} & {'pass' if r.get('holm_quality') else 'fail'} \\\\")
    open(os.path.join(HERE, 'tables', 'rep-q.tex'), 'w').write('\n'.join(rows) + '\n')
    if RD:
        sens = {k: v['sens_all_blocks'] for k, v in RD.items() if v['dropped_detail']}
        for (t, s_), v in sens.items():
            nums['rep-sens-cell'] = f"{TNAME[t]}, {SN[s_]}"; nums['rep-sens-ratio'] = f"{v['ratio']:.2f}"; nums['rep-sens-p'] = f"{v['p']:.3f}"
            dd = RD[(t, s_)]['dropped_detail'][0]['faults']['ours']
            nums['rep-sens-f1'] = f"{dd['first_run_majflt']:,}"; nums['rep-sens-f2'] = f"{dd['second_run_majflt']:,}"
        nums['rep-gridmin'] = str(sum(1 for v in RD.values() if v['rival_at_grid_min']))
        nums['rep-share-ours-cqa'] = f"{RD[('intel', 'cqadup')]['share_ours']:.4f}"; nums['rep-share-ours-cqa-lo'] = fl(RD[('intel', 'cqadup')]['share_ours_lower'])
        nums['rep-share-ours-msm'] = f"{RD[('intel', 'msmarco1m')]['share_ours']:.4f}"; nums['rep-share-ours-msm-lo'] = fl(RD[('intel', 'msmarco1m')]['share_ours_lower'])
    ok = [r for r in RJ if 'missing' not in r]
    for r in RJ:
        if 'ratio' in r:
            nums[f"rep-ratio-{r['type']}-{r['set']}"] = f"{r['ratio']:.2f}"
    nums['rep-n-w'] = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight'][len(RJ)]
    nums['rep-n'] = str(len(RJ)); nums['rep-lat-pass'] = str(sum(1 for r in ok if r.get('holm_latency')))
    nums['rep-q-pass'] = str(sum(1 for r in ok if r.get('holm_quality')))
    nums['rep-joint'] = str(sum(1 for r in ok if r.get('holm_latency') and r.get('holm_quality')))
    nums['rep-missing'] = str(len(RJ) - len(ok))
    if ok:
        v = [math.log(r['ratio']) for r in ok]
        nums['rep-gm'] = f'{math.exp(sum(v) / len(v)):.2f}'; nums['rep-min'] = f"{min(r['ratio'] for r in ok):.2f}"; nums['rep-max'] = f"{max(r['ratio'] for r in ok):.2f}"
        nums['rep-reruns'] = str(sum(r.get('fault_reruns', 0) for r in ok)); nums['rep-dropped'] = str(sum(len(r.get('dropped_rounds', [])) for r in ok))
        W = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']
        nums['rep-reruns-w'] = W[int(nums['rep-reruns'])]; nums['rep-dropped-w'] = W[int(nums['rep-dropped'])]
        # a block is dropped only when its rerun also exceeds the fault limit, so the passing reruns are the rest
        nums['rep-reruns-pass-w'] = W[int(nums['rep-reruns']) - int(nums['rep-dropped'])]
        p99 = [math.log(r['rival_p99'] / r['ours_p99']) for r in ok]; nums['rep-p99'] = f'{math.exp(sum(p99) / len(p99)):.2f}'
        nat = [r['native_share'] for r in ok if r.get('native_share')]
        if nat:
            nums['rep-native'] = f'{100 * float(np.median(nat)):.0f}'

# ---- post hoc code ablation (code_ablation.py): cells meeting f = 0.99 by the bound, per code variant and budget
if a.code_ablation:
    CA = json.load(open(a.code_ablation)); V = ('sign512', 'sign768', 'rot512', 'rot768')
    ncell = len({(r['set'], r['model']) for r in CA})
    rows = []
    for C in sorted({r['C'] for r in CA}):
        cnt = {v: sum(1 for r in CA if r['C'] == C and r['variant'] == v and r['meets']) for v in V}
        lo = {v: min(r['share'] for r in CA if r['C'] == C and r['variant'] == v) for v in V}
        rows.append(f'{C} & ' + ' & '.join(f'{cnt[v]} ({lo[v]:.3f})' for v in V) + r' \\')
        for v in V:
            nums[f'ca-{v}-{C}'] = str(cnt[v])
    nums['ca-cells'] = str(ncell)
    open(os.path.join(HERE, 'tables', 'code-ablation.tex'), 'w').write('\n'.join(rows) + '\n')

# ---- post hoc mechanism check (mech_analyze.py, the Mac)
if a.mech:
    MJ = json.load(open(a.mech)); K = {'heap/bucket fixed': 'hb-fixed', 'heap/bucket adaptive': 'hb-adapt', 'faiss/bucket fixed': 'fb',
                                      'faiss/heap fixed': 'fh', 'flat heap/counting': 'flat-hc', 'flat heap/ours scan': 'flat-ho', 'flat counting/ours scan': 'flat-co'}
    for k, tag in K.items():
        v = list(MJ['ratios'][k].values())
        nums[f'mech-{tag}'] = f"{MJ['gm'][k]:.2f}"; nums[f'mech-{tag}-min'] = f'{min(v):.2f}'; nums[f'mech-{tag}-max'] = f'{max(v):.2f}'
    cols = ['fixed-bucket', 'fixed-heap', 'adaptive-bucket', 'adaptive-heap', 'faiss_bin_hnsw', 'ours_scan', 'flat-heap', 'flat-counting']
    rows = []
    for s_ in SETS:
        if f'{s_}|fixed-bucket' in MJ['gen']:
            rows.append(SLABEL[s_] + ' & ' + ' & '.join(f"{MJ['gen'][f'{s_}|{c}']:.0f}" if f'{s_}|{c}' in MJ['gen'] else '' for c in cols) + r' \\')
    open(os.path.join(HERE, 'tables', 'mech.tex'), 'w').write('\n'.join(rows) + '\n')
    nums['mech-share'] = f"{100 * math.log(MJ['gm']['heap/bucket fixed']) / math.log(MJ['gm']['faiss/bucket fixed']):.0f}"

# ---- post hoc: CQADupStack dev efforts below the shared grid floor (floor_analyze.py)
if a.floor and a.rep:
    FJ = json.load(open(a.floor)); RJx = {(r['type'], r['set']): r for r in json.load(open(a.rep))}
    W = ['no', 'one', 'two', 'three']; gains = {}
    for t in ('intel', 'amd', 'arm'):
        rv = RJx[(t, 'cqadup')]['rival']; g = FJ[t]['summary'].get(rv) or {}
        gains[t] = g.get('gain') or 1.0
        nums[f'floor-gain-{t}'] = f'{gains[t]:.2f}'
        nums[f'floor-gain-{t}-r'] = f'{gains[t]:.1f}'  # rounded, for 'about'
        nums[f'floor-adj-{t}'] = f"{RJx[(t, 'cqadup')]['ratio'] / gains[t]:.2f}"
        b = (g.get('best') or {}).get('point', {}).get('search', {})
        nums[f'floor-best-{t}'] = str(b.get('ef', b.get('window', '')))
    nums['floor-n-lower'] = W[sum(1 for t in gains if gains[t] > 1.0001)]
    allg = [v['gain'] for t in FJ for f, v in FJ[t]['summary'].items() if v.get('gain') and not f.startswith('ours') and v['gain'] > 1.0001]
    nums['floor-gain-min'] = f'{min(allg):.2f}'; nums['floor-gain-max'] = f'{max(allg):.2f}'
    # lowest effort that qualifies for every graph family that gains, and the highest effort below it (none qualify)
    rows = [r for t in FJ for r in FJ[t]['rows'] if not r['point']['system'].startswith(('ours', 'svs'))]
    q_eff = max(min(r['effort'] for r in rows if r['qualifies'] and r['point']['system'] == s) for s in {r['point']['system'] for r in rows})
    nums['floor-q-effort'] = str(q_eff)
    nums['floor-nq-effort'] = str(max(r['effort'] for r in rows if r['effort'] < q_eff))
    assert not any(r['qualifies'] for r in rows if r['effort'] < q_eff)

# ---- post hoc recall checks (recall_doc.py) and the MS MARCO self-match sensitivity (rep_selfmatch.py)
if a.recall_doc:
    RD2 = json.load(open(a.recall_doc)); mo = [x for x in RD2['main'] if x['role'] == 'ours']
    nums['recdoc-n'] = str(len(mo)); nums['recdoc-low'] = str(sum(1 for x in mo if x['recall_doc'] < 0.9))
    nums['recdoc-min'] = f"{min(x['recall_doc'] for x in mo):.2f}"
    for s_, tag in (('cqadup', 'cqa'), ('msmarco1m', 'msm')):
        x = [r for r in RD2['rep_dev'] if r['set'] == s_]; m_ = [r for r in x if r['meets']]
        nums[f'reprec-{tag}-n'] = str(len(x)); nums[f'reprec-{tag}-meet'] = str(len(m_))
        nums[f'reprec-{tag}-min'] = f"{min(r['recall_vec'] for r in m_):.2f}"
        nums[f'reprec-{tag}-fail'] = str(sum(1 for r in x if r['recall_vec'] >= 0.9 and not r['meets']))
        nums[f'reprec-{tag}-hi'] = str(sum(1 for r in x if r['recall_vec'] >= 0.9))
        nums[f'reprec-{tag}-excl95'] = str(sum(1 for r in m_ if r['recall_vec'] < 0.95))
if a.selfmatch:
    SM = json.load(open(a.selfmatch))
    nums['sm-n'] = f"{SM['n_selfmatch_queries']:,}"; nums['sm-top10'] = str(sum(x['changed_top10'] for x in SM['top10_changed']))
    nums['sm-dev-same'] = 'yes' if all(x['points_same'] and x['rival_old'] == x['rival_new'] for x in SM['dev_selection']) else 'no'

# ---- post hoc: the six replication tests with the index preloaded (rep_analyze.py on the repp runs)
if a.preload and a.rep:
    PL = {(r['type'], r['set']): r for r in json.load(open(a.preload))}; R0 = {(r['type'], r['set']): r for r in json.load(open(a.rep))}
    SN = {'cqadup': 'CQADupStack', 'msmarco1m': 'MS MARCO'}; rows = []
    for t in ('intel', 'amd', 'arm'):
        for s_ in ('cqadup', 'msmarco1m'):
            r, o = PL[(t, s_)], R0[(t, s_)]
            rows.append(f"{TNAME[t]} & {SN[s_]} & {pname(r['rival'])} & {o['ratio']:.2f} & {r['rounds']} & {r['ours_us']:.0f} & {r['rival_us']:.0f} & {cell(r['ratio'], r['lo'], r['hi'])} & "
                        f"{pfmt(r['p_latency'])} & {'pass' if r.get('holm_latency') else 'fail'} & {r.get('fault_reruns', 0)} \\\\")
    open(os.path.join(HERE, 'tables', 'rep-preload.tex'), 'w').write('\n'.join(rows) + '\n')
    v = list(PL.values())
    nums['pl-pass'] = str(sum(1 for r in v if r.get('holm_latency'))); nums['pl-n'] = str(len(v))
    nums['pl-min'] = f"{min(r['ratio'] for r in v):.2f}"; nums['pl-max'] = f"{max(r['ratio'] for r in v):.2f}"
    nums['pl-gm'] = f"{math.exp(sum(math.log(r['ratio']) for r in v) / len(v)):.2f}"
    nums['pl-reruns'] = str(sum(r.get('fault_reruns', 0) for r in v)); nums['pl-dropped'] = str(sum(len(r.get('dropped_rounds', [])) for r in v))
    nums['pl-blocks'] = str(sum(r['rounds'] for r in v)); nums['pl-qpass'] = str(sum(1 for r in v if r.get('holm_quality')))
    sl = [math.log(PL[k]['ours_us'] / R0[k]['ours_us']) for k in PL]
    nums['pl-slow'] = f"{100 * (math.exp(sum(sl) / len(sl)) - 1):.1f}"  # one decimal below 10%
# ---- post hoc: strongest settings (strong_analyze.py)
if a.strong:
    SJ = json.load(open(a.strong)); SN = {'cqadup': 'CQADupStack', 'msmarco1m': 'MS MARCO'}; rows = []; nxt = []; shd = []
    for t in ('intel', 'amd', 'arm'):
        R_ = SJ[t]['rows']
        for s_ in ('cqadup', 'msmarco1m'):
            A_ = {(r['system'], r['arm']): r for r in R_ if r['set'] == s_ and r['comparison'] == 'A'}
            o, ob = A_[('ours_walk', 'screen')], A_[('ours_walk', 'bypass')]
            riv = sorted((r for (sy, arm), r in A_.items() if arm == 'screen' and not sy.startswith('ours') and r['share'] >= 0.99), key=lambda r: r['us'])
            rb = riv[0]; rbb = A_[(rb['system'], 'bypass')]
            nxt.append(rb['us'] / o['us']); shd.append(rb['shared'] / o['shared'])
            rows.append(f"{TNAME[t]} & {SN[s_]} & {o['us']:.0f} ({o['gen']:.0f} + {o['shared']:.0f}) & {ob['us']:.0f} & {pname(rb['system'])} & {rb['us']:.0f} ({rb['gen']:.0f} + {rb['shared']:.0f}) & {rbb['us']:.0f} & {rb['us'] / o['us']:.1f} & {o['share']:.4f} ; {rb['share']:.4f} \\\\")
    open(os.path.join(HERE, 'tables', 'strong-a.tex'), 'w').write('\n'.join(rows) + '\n')
    dd = [(t, r['system'], r['set'], A2[(t, r['system'], r['set'], 'bypass')]['us'] - r['us']) for t in ('intel', 'amd', 'arm') for r in SJ[t]['rows']
          for A2 in [{(t, x['system'], x['set'], x['arm']): x for x in SJ[t]['rows'] if x['comparison'] == 'A'}]
          if r['comparison'] == 'A' and r['arm'] == 'screen' and (t, r['system'], r['set'], 'bypass') in A2]
    do_ = [x[3] for x in dd if x[1].startswith('ours')]
    nums['byp-ours-min'] = f'{min(do_):.0f}'; nums['byp-ours-max'] = f'{max(do_):.0f}'
    nums['byp-slower'] = str(sum(1 for x in dd if x[3] > 0)); nums['byp-n'] = str(len(dd))
    nums['st-next-min'] = f'{min(nxt):.1f}'; nums['st-next-max'] = f'{max(nxt):.1f}'
    nums['st-shared-min'] = f'{min(shd):.2f}'; nums['st-shared-max'] = f'{max(shd):.2f}'
    f16 = []
    for t in ('amd', 'arm'):
        R_ = SJ[t]['rows']
        for s_ in ('cqadup', 'msmarco1m'):
            b = {r['arm']: r for r in R_ if r['set'] == s_ and r['comparison'] == 'B' and not r['system'].startswith('ours')}
            if 'f16' in b and 'f32' in b:
                f16.append((b['f16']['us'] / b['f32']['us'], b['f16']['share'] - b['f32']['share']))
    nums['f16-n'] = str(len(f16)); nums['f16-tmin'] = f'{min(x[0] for x in f16):.2f}'; nums['f16-tmax'] = f'{max(x[0] for x in f16):.2f}'
    nums['f16-qmax'] = f'{max(abs(x[1]) for x in f16):.4f}'
    rows = []
    for t in ('intel', 'amd', 'arm'):
        P_ = SJ[t]['perf']
        for name, lab in (('ours_walk-fixed', 'ours, fixed $ef$'), ('faiss_bin_hnsw', 'FAISS binary HNSW')):
            e = P_.get(name, {}); pq = e.get('per_query', {})
            g = lambda k: pq.get(k)
            rows.append(f"{TNAME[t]} & {lab} & {e.get('ndis', 0):,.0f} & {(g('cycles') or 0) / 1e6:.2f} & {(g('instructions') or 0) / 1e6:.2f} & {(g('branch-misses') or 0) / 1e3:.1f} & "
                        + (f"{g('instructions') / e['ndis']:.0f}" if g('instructions') and e.get('ndis') else '') + r' \\')
        po, pf = P_.get('ours_walk-fixed', {}), P_.get('faiss_bin_hnsw', {})
        if po.get('per_query') and pf.get('per_query'):
            nums[f'perf-ins-x-{t}'] = f"{pf['per_query']['instructions'] / po['per_query']['instructions']:.1f}"
            nums[f'perf-cyc-x-{t}'] = f"{pf['per_query']['cycles'] / po['per_query']['cycles']:.1f}"
            nums[f'perf-br-x-{t}'] = f"{pf['per_query']['branch-misses'] / po['per_query']['branch-misses']:.0f}"
            nums['perf-ndis-ours'] = f"{po['ndis']:,.0f}"; nums['perf-ndis-faiss'] = f"{pf['ndis']:,.0f}"
    open(os.path.join(HERE, 'tables', 'perf.tex'), 'w').write('\n'.join(rows) + '\n')

# ---- rewrite (draft 11): keys for numbers that the earlier draft typed by hand, the size-band table and the
# replication tables. Each key is computed from the same records as the tables above.
W_ = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve']


def a400(t, s_, g):
    """The generator-comparison row at C 400 / H 100, smaller declared effort, one model per set kind (or None)."""
    m = 'bge-base-en-v1.5' if s_ in ('quora', 'fiqa') else 'CodeRankEmbed'
    v = sorted(A.get((t, s_, m, 400, 100, g), []), key=lambda r: eff_val(r['effort']))
    return None if not v or (g == 'ours_scan' and s_ in ('quora', 'csn1m')) else v[0]


GRAPHFLAT = ('ours_walk', 'ours_scan', 'faiss_bin_flat', 'faiss_bin_hnsw', 'usearch_b1_rescore', 'hnswlib_f32', 'faiss_hnsw_flat', 'diskann_vamana')
low = {g: min((a400(t, s_, g)['share'] for t in TYPES for s_ in SETS if a400(t, s_, g)), default=None) for g in GENS}
for g in ('ours_walk', 'ours_scan', 'faiss_bin_hnsw', 'usearch_b1_rescore'):
    nums[f'A400-min-{g}'] = f'{100 * low[g]:.1f}'
nums['A400-min-graphflat'] = f'{100 * min(low[g] for g in GRAPHFLAT if low[g] is not None):.1f}'
for g in ('faiss_rabitq_ivf', 'scann'):
    v = [a400(t, s_, g)['share'] for t in TYPES for s_ in SETS if a400(t, s_, g)]
    nums[f'A400-lo-{g}'] = f'{100 * min(v):.0f}'; nums[f'A400-hi-{g}'] = f'{100 * max(v):.0f}'


def ratios(num, den, types, sets):
    out = []
    for t in types:
        for s_ in sets:
            a_, b_ = a400(t, s_, num), a400(t, s_, den)
            if a_ and b_:
                out.append(a_['us'] / b_['us'])
    return out


ws = ratios('ours_walk', 'ours_scan', TYPES, ('gcsn', 'd20k', 'advtest'))
nums['A400-ws-small-min'] = f'{min(ws):.1f}'; nums['A400-ws-small-max'] = f'{max(ws):.1f}'
ws = ratios('ours_walk', 'ours_scan', [t for t in TYPES if t != 'arm'], ('fiqa', 'dall'))
nums['A400-ws-mid-min'] = f'{min(ws):.1f}'; nums['A400-ws-mid-max'] = f'{max(ws):.1f}'
ws = ratios('ours_walk', 'ours_scan', ['arm'], ('fiqa', 'dall'))
nums['A400-ws-mid-arm-min'] = f'{min(ws):.1f}'; nums['A400-ws-mid-arm-max'] = f'{max(ws):.1f}'
bw = ratios('faiss_bin_hnsw', 'ours_walk', TYPES, SETS) + ratios('usearch_b1_rescore', 'ours_walk', TYPES, SETS)
nums['A400-bw-min'] = f'{min(bw):.1f}'; nums['A400-bw-max'] = f'{max(bw):.1f}'

# pipeline comparison at f = 0.99: one middle cell per CPU, every cell, and the most frequent dev-fastest library per band
for t in ('intel', 'amd', 'arm'):
    h = headline(B.get((t, 'fiqa', 'bge-base-en-v1.5', 0.99), {}), t, 'fiqa', 'bge-base-en-v1.5', 0.99)
    if h:
        nums[f'fiqa-bge-{t}'] = f"{ratio_ci(h[0]['round_us'], h[2]['round_us'])[0]:.2f}"
call = cells(SETS)
nums['faster-all'] = str(sum(1 for x in call if x[4] and x[4] > 1)); nums['slower-all'] = str(sum(1 for x in call if x[5] and x[5] < 1))
nums['min-all'] = f"{min(x[3] for x in call):.2f}"; nums['max-all'] = f"{max(x[3] for x in call):.2f}"
for tag, sets in (('large', ('quora', 'csn1m')), ('small', ('gcsn', 'd20k', 'advtest')), ('mid', ('fiqa', 'dall')), ('all', SETS)):
    fam_ = collections.Counter()
    for t in TYPES:
        for s_ in sets:
            for m in MODELS:
                h = headline(B.get((t, s_, m, 0.99), {}), t, s_, m, 0.99)
                if h:
                    fam_[h[1]] += 1
    k, c = fam_.most_common(1)[0]
    nums[f'typ-{tag}'] = f'{pname(k)} ({c} of {sum(fam_.values())})'

# primary pairs: the failure, the exact quality of the pairs and the margin as a share of it
if P:
    QX = J.get('q_exact') or {}
    fails = [p for p in P if p.get('confirmatory') and not p.get('holm_pass') and not p.get('missing')]
    if fails:
        nums['prim-fail-diff'] = f4(fails[0]['mean_diff']); nums['prim-fail-nq'] = f"{J['n_ho'][fails[0]['set']]:,}"
    qx = [QX[f"{p['set']}/{p['model']}"] for p in P if f"{p['set']}/{p['model']}" in QX]
    if qx:
        nums['qexact-min'] = f'{min(qx):.3f}'; nums['qexact-max'] = f'{max(qx):.3f}'
        dl = J['freeze']['delta']
        nums['delta-pct-min'] = f'{100 * dl / max(qx):.1f}'; nums['delta-pct-max'] = f'{100 * dl / min(qx):.1f}'

# A/A half-width on AMD at the cap of 10 rounds; the range of k_v; the size of the freeze record
sl_ = {t: json.load(open(os.path.join(HERE, '..', 'shortlists', f'shortlist-{t}.json'))) for t in ('intel', 'amd', 'arm')}
mt = sl_['amd']['meta']
nums['aa-hw-amd'] = f"{100 * (math.exp(1.96 * mt['aa_log_ratio_sd'] / math.sqrt(mt['R'])) - 1):.1f}"
kvs = [sl_[t][s_][m]['k_v'] for t in sl_ for s_ in sl_[t] if s_ != 'meta' for m in sl_[t][s_]]
nums['kv-min'] = str(min(kvs)); nums['kv-max'] = str(max(kvs))
nums['freeze-files'] = f"{len(json.load(open(os.path.join(HERE, '..', 'FREEZE.json')))['files']):,}"

# memory at 1M (GCSN-1M, CodeRankEmbed, Intel): index files of ours, the part not attributed, the refining libraries
bo = [b for b in (J.get('build') or []) if b['family'] == 'ours' and b['model'] == 'CodeRankEmbed']
d_ = B.get(('intel', 'csn1m', 'CodeRankEmbed', 0.99), {})
REFINE_F32 = ('faiss_bin_flat', 'faiss_bin_hnsw', 'faiss_ivfpq_fs', 'faiss_rabitq_flat', 'faiss_rabitq_ivf', 'faiss_rabitq_hnsw', 'usearch_b1_rescore')
if bo and d_.get('ours_cascade'):
    gib = bo[0]['size_gb'] * 1e9 / 2 ** 30
    nums['mem-index-ours'] = f'{gib:.1f}'; nums['mem-unattr-ours'] = f"{d_['ours_cascade']['rss_mb'] / 1024 - gib:.1f}"
    nums['size-ours-gb'] = f"{bo[0]['size_gb']:.2f}"
rf = [x['rss_mb'] / 1024 for k, x in d_.items() if k in REFINE_F32 and x.get('rss_mb')]
if rf:
    nums['mem-refine-min-intel'] = f'{min(rf):.1f}'; nums['mem-refine-max-intel'] = f'{max(rf):.1f}'
nums['f32-gb-1m'] = f'{1004739 * 768 * 4 / 1e9:.2f}'  # GCSN-1M: 1,004,739 float32 vectors of 768 dimensions
if fam:
    ours_cs = max(b['wall_s'] for b in fam.get('ours', [])) if fam.get('ours') else None
    lib = {f: bs for f, bs in fam.items() if f != 'ours'}
    if ours_cs:
        nums['build-n-exceed'] = W_[sum(1 for f, bs in lib.items() if max(b['wall_s'] * (b['threads'] or 1) for b in bs) > ours_cs)]
    nums['build-threads'] = str(max(b['threads'] or 1 for bs in lib.values() for b in bs))
    pk_ = collections.Counter(round(b['peak_gb']) for bs in lib.values() for b in bs)
    nums['build-peak-common'] = str(pk_.most_common(1)[0][0])

# recall figure: points of the main study (held-out, per point) and dev configurations of the replication sets
if a.recall_doc:
    nums['recfig-main-n'] = str(len(RD2['main'])); nums['recfig-rep-n'] = str(len(RD2['rep_dev']))
    nums['recfig-main-lowkeep'] = str(sum(1 for x in RD2['main'] if x['recall_vec'] < 0.9 and x['share'] >= 0.99))
    nums['recfig-main-himiss'] = str(sum(1 for x in RD2['main'] if x['recall_vec'] >= 0.9 and x['share'] < 0.99))
    # replication configurations outside the axes of Figure 1b (recall@10 < 0.76 or share < 0.92, as in figures.py)
    nums['recfig-rep-out'] = str(sum(1 for x in RD2['rep_dev'] if x['recall_vec'] < 0.76 or x['share'] < 0.92))

# replication: quality on CQADupStack, query counts, the preload read size, and the two tables of the frozen points
if a.rep:
    RJd = {(r['type'], r['set']): r for r in RJ if 'missing' not in r}
    cq = [RJd[(t, 'cqadup')] for t in ('intel', 'amd', 'arm')]
    nums['rep-cqa-diff-min'] = f4(min(r['mean_diff'] for r in cq)); nums['rep-cqa-diff-max'] = f4(max(r['mean_diff'] for r in cq))
    nums['rep-cqa-margin'] = f4(cq[0]['margin']); nums['rep-q-p-amd-cqadup'] = f"{RJd[('amd', 'cqadup')]['p_quality']:.3f}"
    slr = {t: json.load(open(os.path.join(HERE, '..', 'shortlists', f'shortlist-rep-{t}.json'))) for t in ('intel', 'amd', 'arm')}
    for s_, tag in (('cqadup', 'cqa'), ('msmarco1m', 'msm')):
        nd, nh = slr['intel'][s_]['n_dev'], RJd[('intel', s_)]['n_ho']
        nums[f'rep-{tag}-ndev'] = f'{nd:,}'; nums[f'rep-{tag}-nho'] = f'{nh:,}'; nums[f'rep-{tag}-nq'] = f'{nd + nh:,}'
    NV = 1000000  # MS MARCO 1M: 1,000,000 passages; int8 rows of 512 bytes and float16 vectors of 768 x 2 bytes
    nums['pl-int8-gb'] = f'{NV * 512 / 1e9:.1f}'; nums['pl-f16-gb'] = f'{NV * 768 * 2 / 1e9:.1f}'; nums['pl-total-gb'] = f'{NV * (512 + 1536) / 1e9:.0f}'
    SN = {'cqadup': 'CQADupStack', 'msmarco1m': 'MS MARCO'}
    RDx = {(x['type'], x['set']): x for x in json.load(open(a.rep_describe))} if a.rep_describe else {}
    PLx = {(r['type'], r['set']): r for r in json.load(open(a.preload))} if a.preload else {}

    def effort(pt):
        sx = pt.get('search') or {}
        return ', '.join(f'{k} {v}' for k, v in sx.items())

    def build(pt):
        bp = pt.get('build_params') or {}
        return ', '.join({'M': '$M$', 'efC': 'efC'}.get(k, k) + f' {v}' for k, v in bp.items())
    rb = lambda sh, lo: r'\rb{' + f'{sh:.4f}' + '}{' + f'{math.floor(lo * 1e4) / 1e4:.4f}' + '}'
    rows, rows2 = [], []
    for t in ('intel', 'amd', 'arm'):
        for s_ in ('cqadup', 'msmarco1m'):
            r, d = RJd[(t, s_)], RDx.get((t, s_))
            sel = slr[t][s_]['selection']; rp = sel[r['rival']]['frozen']['point']; op = sel['ours_cascade']['frozen']['point']
            pl = PLx.get((t, s_))
            yn = lambda b: 'pass' if b else 'fail'
            rows.append(f"{TNAME[t]} & {SN[s_]} & {pname(r['rival'])} ({effort(rp)}) & {op['S1']} & {cell(r['ratio'], r['lo'], r['hi'])} & "
                        f"{pfmt(r['p_latency'])} & {yn(r.get('holm_latency'))} & " + (cell(pl['ratio'], pl['lo'], pl['hi']) if pl else '') + ' & '
                        + (rb(d['share_ours'], d['share_ours_lower']) + ' & ' + rb(d['share_rival'], d['share_rival_lower']) if d else ' & ')
                        + f" & {yn(r.get('holm_quality'))} \\\\")
            rows2.append(f"{TNAME[t]} & {SN[s_]} & {pname(r['rival'])} ({build(rp)}) & {effort(rp)} & {op['S1']} & "
                         f"{sel[r['rival']]['frozen']['latency_us']:.0f} & {sel['ours_cascade']['frozen']['latency_us']:.0f} \\\\")
    open(os.path.join(HERE, 'tables', 'rep-flagship.tex'), 'w').write('\n'.join(rows) + '\n')
    open(os.path.join(HERE, 'tables', 'rep-points.tex'), 'w').write('\n'.join(rows2) + '\n')

# mechanism: number of sets of the M3 Max run; perf stat instructions per distance; perf record shares of FAISS
if a.mech:
    nums['mech-n'] = str(len(MJ['ratios']['heap/bucket fixed']))
if a.strong:
    import re
    ipd = collections.defaultdict(list); rec = collections.defaultdict(list)
    for t in ('intel', 'amd', 'arm'):
        P_ = SJ[t]['perf']
        for name, tag in (('faiss_bin_hnsw', 'faiss'), ('ours_walk-fixed', 'ours')):
            e = P_.get(name, {})
            if e.get('per_query') and e.get('ndis'):
                ipd[tag].append(e['per_query']['instructions'] / e['ndis'])
        share = collections.Counter()
        for line in P_.get('faiss_bin_hnsw', {}).get('top') or []:
            mm = re.match(r'\s*([\d.]+)%\s+(.*)', line)
            if not mm:
                continue
            pct, sym = float(mm.group(1)), mm.group(2)
            if 'FlatHammingDis' in sym:
                share['dis'] += pct
            elif 'search_from_candidates' in sym:
                share['loop'] += pct
            elif 'Heap' in sym or 'pop_min' in sym:
                share['heap'] += pct
        for k in ('dis', 'loop', 'heap'):
            rec[k].append(share[k])
    for tag, v in ipd.items():
        nums[f'perf-ipd-{tag}-min'] = f'{min(v):.0f}'; nums[f'perf-ipd-{tag}-max'] = f'{max(v):.0f}'
    for k, v in rec.items():
        nums[f'perf-rec-{k}-min'] = f'{min(v):.0f}'; nums[f'perf-rec-{k}-max'] = f'{max(v):.0f}'
    if f16:
        nums['f16-tmax-pct'] = f"{100 * (max(x[0] for x in f16) - 1):.1f}"  # one decimal below 10%
xs = [float(nums[f'post-shared-x-{t}']) for t in ('intel', 'amd', 'arm') if f'post-shared-x-{t}' in nums]
if xs:
    nums['post-shared-x-min'] = f'{min(xs):.1f}'; nums['post-shared-x-max'] = f'{max(xs):.1f}'

# word forms of small counts (a paragraph uses one form for its counts)
for k in ('pl-n', 'pl-qpass', 'pl-reruns', 'pl-dropped', 'rep-joint', 'rep-q-pass'):
    if k in nums and nums[k].isdigit() and int(nums[k]) < len(W_):
        nums[k + '-w'] = W_[int(nums[k])]
# ---- protocol numbers
fz = J['freeze']
nums['delta'] = str(fz['delta'])
for t in TYPES:
    nums[f'R-{t}'] = str(J['R'][t]) if J['R'][t] else nums.get(f'R-{t}', '')
nums['R-min'] = str(min(int(nums[f'R-{t}']) for t in TYPES if nums.get(f'R-{t}')))
nums['R-max'] = str(max(int(nums[f'R-{t}']) for t in TYPES if nums.get(f'R-{t}')))

# ---- values read from the files that record them (no analysis JSON holds them)
PAPER = os.path.join(HERE, '..')  # paper/
# sources.py: run records, set files and machine records outside the repository -> sources.json (value, file, key)
SRC = json.load(open(a.sources or os.path.join(HERE, 'sources.json')))
nums.update({k: v['value'] for k, v in SRC.items()})
cpu = lambda k: SRC[k]['value']
nums['cpu-intel-model'] = cpu('cpu-intel').replace('Intel Xeon ', '')        # lscpu 'Intel(R) Xeon(R) 6975P-C'
nums['cpu-amd-model'] = cpu('cpu-amd').replace('AMD EPYC ', '')              # 'AMD EPYC 9R45'
nums['cpu-arm-core'] = cpu('cpu-arm').replace('-', ' ')                      # 'Neoverse-V2'
nums['cpu-box-name'] = cpu('cpu-box').replace('-', ' ').replace(' Processor', '')  # 'AMD EPYC-Milan Processor'
# main-study held-out jobs on the three AWS CPUs: the frozen held-out plans (check_complete.py checks every one)
nums['hojobs'] = f"{sum(len(json.load(open(f))['jobs']) for t in ('intel', 'amd', 'arm') for f in glob.glob(os.path.join(PAPER, 'plans', f'h-{t}', 'heldout', '*.json'))):,}"
nums['repairshare'] = f"{100 * int(nums['repairjobs'].replace(',', '')) / int(nums['hojobs'].replace(',', '')):.1f}\\%"
# freeze_check.py on FREEZE.json at the commit of the repair script (the last commit that changed make_repair.py)
FZ = json.load(open(os.path.join(PAPER, 'FREEZE.json')))
top = subprocess.run(['git', '-C', PAPER, 'rev-parse', '--show-toplevel'], capture_output=True, text=True, check=True).stdout.strip()
rc = subprocess.run(['git', '-C', PAPER, 'log', '-1', '--format=%H', '--', 'make_repair.py'], capture_output=True, text=True, check=True).stdout.strip()
blobs = subprocess.run(['git', '-C', top, 'cat-file', '--batch'], input=''.join(f'{rc}:{p}\n' for p in FZ['files']).encode(), capture_output=True, check=True).stdout
match, pos = 0, 0
for p, h in FZ['files'].items():  # --batch answers in input order: '<sha> blob <size>\n<bytes>\n' or '<name> missing\n'
    eol = blobs.index(b'\n', pos); head = blobs[pos:eol].split()
    if head[-1] == b'missing':
        pos = eol + 1; continue
    n = int(head[2]); body = blobs[eol + 1:eol + 1 + n]; pos = eol + 2 + n
    match += hashlib.sha256(body).hexdigest() == h
nums['freeze-match'] = f'{match:,}'
# our frozen S1 on GCSN-1M with bge-base-en-v1.5 at f = 0.99 (dev selection, AWS shortlists)
s1 = sorted({json.load(open(os.path.join(PAPER, 'shortlists', f'shortlist-{t}.json')))['csn1m']['bge-base-en-v1.5']['selection']['ours_cascade']['0.99']['point']['S1'] for t in ('intel', 'amd', 'arm')})
nums['csn1m-bge-s1'] = ' or '.join(str(x) for x in s1)
# library versions: the pinned sources of the builds
grab = lambda f, pat: re.search(pat, open(os.path.join(PAPER, f)).read(), re.M)[1]
nums['ver-faiss'] = grab('build-paper.sh', r'^FAISS_TAG=(v[\d.]+)'); nums['ver-usearch'] = grab('build-paper.sh', r'^USEARCH_TAG=(v[\d.]+)')
nums['ver-svs'] = 'v' + grab('adapters/build-new.sh', r'^SVS_VERSION=([\d.]+)'); nums['ver-scann'] = grab('adapters/build-new.sh', r'^SCANN_VERSION=([\d.]+)')
nums['ver-scann-py-arm'] = grab('aws/bootstrap.sh', r'uv venv --python ([\d.]+) "\$ROOT/venv-scann"')
# dev analyses before the freeze, recorded in the plan (PAPER_PLAN.md, phase K and H2): kernel tuning, Hamming ties
PP = open(os.path.join(PAPER, '..', 'PAPER_PLAN.md')).read().replace('\n', ' ')
nums['kt-anon-mb'] = re.search(r'K3 int8 rows mapped from the index file: −(\d+) MB anonymous at 1M', PP)[1]
m = re.search(r'AMD dall scan ([\d.]+) → ([\d.]+) µs and csn1m walk ([\d.]+) → ([\d.]+) µs', PP)
nums['kt-scan-before'], nums['kt-scan-after'], nums['kt-walk-before'], nums['kt-walk-after'] = (f'{float(x):.0f}' for x in m.groups())
m = re.search(r'tie runs split at the C = 400 cut on ([\d.]+)% of queries; tie order changes the retained set on ~(\d+)%, '
              r'top-10 documents on ~([\d.]+)%, MRR@10 range ([\d.]+) over (\d+) orders', PP)
nums['ties-cross'], nums['ties-set'], nums['ties-top10'], nums['ties-mrr'], nums['ties-orders'] = m.groups()
if a.extra:  # recorded constants with no file behind them; each entry says where we looked ({"value", "source"})
    nums.update({k: str(v['value'] if isinstance(v, dict) else v) for k, v in json.load(open(a.extra)).items()})
with open(os.path.join(HERE, 'numbers.tex'), 'w') as w:
    w.write('% generated by mktex.py from ' + os.path.basename(a.json) + '; do not edit\n')
    for k in sorted(nums):
        w.write(f'\\defnum{{{k}}}{{{nums[k]}}}\n')
print(f'{len(nums)} numbers, tables for {TYPES}')
