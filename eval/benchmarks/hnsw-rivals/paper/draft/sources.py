# Measured values of the paper that no analysis JSON holds, read from the records that hold them -> sources.json.
#   python sources.py [--cloud ~/.ss-eval/hnsw-cloud] [--sets ~/.ss-eval/hnsw-paper/sets] [--out sources.json]
# --cloud  the run records (the release's RES: ho-json/ = main/, post/, rep-ho/, rep-floor/, mac-laptop.log, go-ho.sh)
# --sets   the set folders of the release's DATA (sets/<id>/set.json)
# Every entry of sources.json is {"value": printed value, "file": the file it was read from, "key": where in it}.
# mktex.py reads sources.json (as it reads the other analysis JSON), so every number below has a file behind it.
# Reads aggregates and counts only: no per-query held-out value is printed. Runs in about a minute (CPU only).
import argparse, collections, decimal, glob, json, os, re
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--cloud', default=os.path.expanduser('~/.ss-eval/hnsw-cloud'))
ap.add_argument('--sets', default=os.path.expanduser('~/.ss-eval/hnsw-paper/sets'))
ap.add_argument('--out', default=os.path.join(HERE, 'sources.json'))
a = ap.parse_args()
C = a.cloud
out = {}


def put(key, value, file, where):
    out[key] = {'value': value, 'file': file.replace(os.path.expanduser('~'), '~'), 'key': where}


def records(folder):
    for f in glob.glob(os.path.join(folder, '*', '*', '*.json')):
        if f.endswith('.key.json'):
            continue
        try:
            r = json.load(open(f))
        except Exception:
            continue
        if isinstance(r, dict):
            yield f, r


def mtype(name):  # as analyze.py: ho-<type>-*, hr-<type>-* (repair), box, mac
    if name in ('box', 'mac'):
        return name
    p = name.split('-')
    return p[1] if p[0] in ('ho', 'hr') and len(p) > 1 else None


# ---- main study: repair jobs (make_repair.py plans), held-out records with short lists
rep_files = sorted(glob.glob(os.path.join(C, 'ho-json', 'hr-*', 'jobs-expected-repair-heldout-*.json')))
put('repairjobs', f"{sum(len(json.load(open(f))['jobs']) for f in rep_files):,}",
    os.path.join(C, 'ho-json', 'hr-*', 'jobs-expected-repair-heldout-*.json'), f"len(jobs), summed over {len(rep_files)} files")
short = collections.Counter(); lists = collections.Counter()
for md in glob.glob(os.path.join(C, 'ho-json', '*')):
    t = mtype(os.path.basename(md))
    if t is None or not os.path.isdir(md):
        continue
    for f, r in records(md):
        if not r.get('complete') or r.get('split') != 'ho' or r.get('round') != 0 or r.get('cold'):
            continue
        if t == 'box' and r.get('set') == 'csn1m':  # left out of every table (only DiskANN ran)
            continue
        k = (r.get('comparison'), 'ours' if r['system'].startswith('ours') else 'lib')
        short[k] += int(r.get('short_lists') or 0); lists[k] += int(r['n_queries'])
for (comp, who), key in ((('B', 'ours'), 'short-ours-B'), (('A', 'lib'), 'short-riv-A')):
    pct = 100 * short[(comp, who)] / lists[(comp, who)]
    put(key, f'{pct:.1f}' if pct >= 0.1 else f'{pct:.3f}', os.path.join(C, 'ho-json', '*', '<set>', '<model>', '<job>.json'),
        f"sum(short_lists) / sum(n_queries), round 0, held-out, timed (not cold) records, comparison {comp}, "
        f"{'ours' if who == 'ours' else 'libraries'}, all five machines: {short[(comp, who)]:,} of {lists[(comp, who)]:,}")
for (comp, who), key in ((('B', 'lib'), 'short-riv-B'), (('A', 'ours'), 'short-ours-A')):
    put(key, f'{short[(comp, who)]:,}', os.path.join(C, 'ho-json', '*', '<set>', '<model>', '<job>.json'),
        f'sum(short_lists), comparison {comp}, {who}, of {lists[(comp, who)]:,} lists')

# ---- laptop example (laptop_example.sh on the M3 Max; the summary that laptop_summary.py printed)
lf = os.path.join(C, 'mac-laptop.log'); txt = open(lf).read()
half_up = lambda s: str(decimal.Decimal(s).quantize(decimal.Decimal('1'), rounding=decimal.ROUND_HALF_UP))
for key, pat in (('laptop-flat', r'^faiss_bin_flat .*?\s+\d+\s+([\d.]+)\s+[\d.]+$'), ('laptop-ours', r'^ours_cascade S1=50\s+\d+\s+([\d.]+)\s+[\d.]+$'),
                 ('laptop-default', r'^ours_cascade S1=400\s+\d+\s+([\d.]+)\s+[\d.]+$'), ('laptop-exact', r'^faiss_exact\s+\d+\s+([\d.]+)\s+[\d.]+$')):
    m = re.findall(pat, txt, re.M)
    put(key, half_up(m[-1]), lf, f'us/query column of the last summary ({m[-1]}, rounded half up)')
put('laptop-s', re.findall(r'laptop example: (\d+) s wall time', txt)[-1], lf, "'laptop example: N s wall time'")

# ---- post-freeze generator comparison: which stage holds the extra time of our slow rounds
# Same grouping and slow-round rule as post_analyze.py (a round is slow when its median exceeds 3x the fastest round of
# its point); a slow round's extra time is placed in the stage whose median grew most over the fastest round.


def conf(r):  # post_analyze.py:conf
    k = r['key']; o = k.get('options') or {}
    return json.dumps(dict(system=r['system'], build=k.get('build_params'), search=k.get('search'), ef=k.get('ef'), gen=k.get('gen'),
                           S1=k.get('S1'), EF=k.get('EF'), env=o.get('env'), kind=k.get('kind')), sort_keys=True)


pts = collections.defaultdict(list)
for md in glob.glob(os.path.join(C, 'post', 'hp-*')):
    t = os.path.basename(md).split('-')[1]
    for f, r in records(md):
        if r.get('complete') and r.get('split') == 'ho' and r.get('comparison') == 'A' and r['system'].startswith('ours'):
            pts[(t, r['set'], r['model'], conf(r))].append(r)
where = collections.Counter()
for rs in pts.values():
    meds = [float(np.median(r['timings_ns'])) for r in rs]
    lo = min(meds); fast = rs[meds.index(lo)]['stage_ns']
    for med, r in zip(meds, rs):
        if med > 3 * lo:
            sg = r['stage_ns']
            where[max(('conv', 'gen', 'screen', 'rescore'), key=lambda k: np.median(sg[k]) - np.median(fast[k]))] += 1
pf = os.path.join(C, 'post', 'hp-*', '<set>', '<model>', '<job>.json')
put('post-slowA-rescore', str(where['rescore']), pf, f'stage_ns, ours, comparison A: slow rounds whose largest stage increase is rescore ({dict(where)})')
put('post-slowA-int8', str(where['screen']), pf, 'stage_ns, ours, comparison A: slow rounds whose largest stage increase is screen')
put('post-slowA-gen', str(where['gen']), pf, 'stage_ns, ours, comparison A: slow rounds whose largest stage increase is gen')

# ---- replication: fault-rule reruns of the native-clock jobs (the timed ones are in rep-results.json)
nat = collections.Counter()
for md in glob.glob(os.path.join(C, 'rep-ho', 'hh-*')):
    for f, r in records(md):
        fr = r.get('fault_rule')
        if fr and r.get('key', {}).get('kind') == 'native':
            nat['rerun'] += 1; nat['invalid'] += bool(fr.get('invalid'))
W = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']
put('rep-native-reruns', W[nat['rerun']], os.path.join(C, 'rep-ho', 'hh-*', '<set>', '<model>', '<job>.json'),
    f"records with fault_rule and key.kind = native: {nat['rerun']} rerun, {nat['invalid']} invalid")
put('rep-native-invalid', str(nat['invalid']), os.path.join(C, 'rep-ho', 'hh-*', '<set>', '<model>', '<job>.json'),
    'native-clock reruns marked invalid')

# ---- sets (set.json of each set)
for s in ('gcsn', 'd20k', 'advtest', 'fiqa', 'dall', 'quora', 'csn1m', 'cqadup', 'msmarco1m'):
    sf = os.path.join(a.sets, s, 'set.json'); d = json.load(open(sf))
    put(f'set-{s}-vec', f"{d['n_vectors']:,}", sf, 'n_vectors'); put(f'set-{s}-doc', f"{d['n_docs']:,}", sf, 'n_docs')
    put(f'set-{s}-dev', f"{d['n_queries']['dev']:,}", sf, 'n_queries.dev'); put(f'set-{s}-ho', f"{d['n_queries']['ho']:,}", sf, 'n_queries.ho')
    if s == 'cqadup':
        put('set-cqadup-forums', str(len(d['beir']['revisions'])), sf, 'len(beir.revisions)')
    if s == 'msmarco1m':
        m = re.match(r'(\d+) judged passages \+ (\d+) others.* of the (\d+) passages', d['beir']['subsample'])
        put('set-msm-judged', f'{int(m[1]):,}', sf, 'beir.subsample (judged)')
        put('set-msm-others', f'{int(m[3]) - int(m[1]):,}', sf, 'beir.subsample (all passages minus judged)')

# ---- machines (lscpu / sysctl captured in each machine's build record; instance type in the replication records)
for t, md in (('intel', 'ho-intel-1022-1'), ('amd', 'ho-amd-1023-1'), ('arm', 'ho-arm-1023-1'), ('box', 'box')):
    bf = os.path.join(C, 'ho-json', md, 'build-info.json'); bi = json.load(open(bf))
    model = re.search(r'^Model name:\s*(.+)$', bi['cpu_info'], re.M)[1].strip()
    put(f'cpu-{t}', model.replace('(R)', ''), bf, "cpu_info, 'Model name' (lscpu)")
    if t == 'box':
        put('cpu-box-ncpu', str(bi['ncpu']), bf, 'ncpu')
bf = os.path.join(C, 'ho-json', 'mac', 'build-info.json'); bi = json.load(open(bf))
put('mac-mem-gb', str(int(re.search(r'hw.memsize: (\d+)', bi['cpu_info'])[1]) // 2**30), bf, 'cpu_info, hw.memsize / 2^30')
gh = open(os.path.join(C, 'go-ho.sh')).read()
for t in ('intel', 'amd', 'arm'):
    mf = os.path.join(C, 'rep-ho', f'hh-{t}-i0', 'machine.txt')
    it = re.search(r'^instance-type=(\S+)$', open(mf).read(), re.M)[1]
    assert f'{t}:{it}:' in gh, (t, it)  # the main-study launch script asked for the same type
    put(f'inst-{t}', it, mf, 'instance-type (and go-ho.sh for the main study)')

json.dump(out, open(a.out, 'w'), indent=1, sort_keys=True)
print(f'{len(out)} values -> {a.out}')
for k, v in sorted(out.items()):
    print(f"  {k:22s} {v['value']:>14s}  {v['key'][:90]}")
