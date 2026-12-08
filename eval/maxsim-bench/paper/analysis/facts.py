# venv/bin/python -I paper/analysis/facts.py
#
# Post-freeze analysis code (not frozen; rewrite of 2026-11-30). Collects the facts that the
# paper used to state as typed numbers: software versions, dataset sizes, set sizes, the split,
# fixture outcomes and a few run records. Each value is read from the file that holds it, and the
# file is recorded next to it. Reads plan files, manifests, logs and aggregate JSON only; no
# per-call held-out row is read. Writes tables/facts.json.
import glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BENCH, OUT, dump  # noqa: E402

HOME = os.path.expanduser('~')
REPO = os.path.dirname(os.path.dirname(BENCH))
CLOUD = os.path.join(HOME, '.ss-eval/maxsim-cloud')
LOCAL = os.path.join(HOME, '.ss-eval/maxsim-local')
PREP = os.path.join(HOME, '.ss-eval/maxsim-beir-prep/MANIFEST.json')


def rel(p):
    p = os.path.abspath(p)
    for root, name in ((REPO, ''), (HOME, '~/')):
        if p.startswith(root + os.sep):
            return name + os.path.relpath(p, root)
    return p


F = {}


def put(key, value, source, note=''):
    F[key] = dict(value=value, source=rel(source), note=note)


def lock_version(lock, pkg):
    for line in open(lock):
        m = re.match(rf'^{re.escape(pkg)}==([^\s\\]+)', line)
        if m:
            return m.group(1)
    raise SystemExit(f'{pkg} not in {lock}')


def main():
    # ---------------------------------------------------------------- versions
    locks = {p: os.path.join(BENCH, f'requirements-{p}.lock') for p in ('linux-x86_64', 'linux-aarch64', 'macos-arm64')}
    for pkg, key in (('torch', 'torch'), ('numkong', 'numkong'), ('maxsim-cpu', 'maxsimcpu'), ('numpy', 'numpy')):
        vs = {}
        for p, f in locks.items():
            try:
                vs[p] = lock_version(f, pkg).split('+')[0]
            except SystemExit:
                continue
        assert len(set(vs.values())) == 1, (pkg, vs)
        put(f'ver.{key}', next(iter(vs.values())), locks['linux-x86_64'], f'pinned in {", ".join(sorted(vs))}')
    man = json.load(open(PREP))
    put('ver.pylate', man['libraries']['pylate'], PREP, 'PyLate version of the BEIR build; bench.py re-implements its colbert_scores')
    MJ = os.path.join(OUT, 'machines.json')
    M = json.load(open(MJ))
    cloud, local = ('intel', 'amd', 'arm'), ('m3max', 'epyc')
    one = lambda vals, what: (lambda s: s.pop() if len(s) == 1 else sys.exit(f'{what} differs: {vals}'))(set(vals))
    put('ver.python.cloud', one([M[p]['python'] for p in cloud], 'cloud python'), MJ, 'env block of the result files')
    put('ver.python.local', one([M[p]['python'] for p in local], 'local python'), MJ, 'env block of the result files (M3 Max and EPYC)')
    put('ver.numpy.run', one([M[p]['numpy'] for p in M], 'numpy'), MJ)
    nb = [v for p in M for a, v in M[p]['threadpools_agent_ho'].items() if a.startswith('numpy_packed:')]
    put('ver.openblas.numpy', one([re.search(r'openblas (\d+\.\d+\.\d+)', v).group(1) for v in nb], 'numpy openblas'), MJ,
        "OpenBLAS of NumPy's wheel (threadpoolctl), all Linux machines")
    put('ver.torch.run', one([M[p]['torch'][0].split('+')[0] for p in M], 'torch'), MJ)
    put('ver.node', one([M[p]['node'][0].lstrip('v') for p in M], 'node'), MJ, 'env block of the Node.js result files, all five CPUs')
    put('ver.rust.cloud', one([re.search(r'rustc (\S+)', M[p]['tools']['rust']).group(1) for p in cloud], 'rust'), MJ,
        'machine.txt of the cloud instances; not recorded on the M3 Max and the EPYC')
    put('ver.blis', one([re.search(r'blis (\S+)', v).group(1) for v in M['amd']['threadpools_agent_ho'].values() if v.startswith('blis')], 'blis'), MJ)
    # the Rust loops (NextPlaid, NumKong native) link the system OpenBLAS: the version that is not NumPy's wheel
    sysblas = {}
    for p in M:
        v = {re.search(r'openblas (\S+)', x).group(1) for a, x in M[p]['threadpools_agent_ho'].items()
             if x.startswith('openblas') and (a.startswith('nextplaid') or a.startswith('numkong_native')) and '.106.' not in x}
        if v:
            sysblas[p] = v.pop()
    put('ver.openblas.sys.intelamd', one([sysblas['intel'], sysblas['amd']], 'system openblas'), MJ, f'per CPU: {sysblas}')
    put('ver.openblas.sys.epyc', sysblas['epyc'], MJ)
    put('ver.macos', re.search(r'macOS-([\d.]+)', M['m3max']['platform']).group(1), MJ)
    # ---------------------------------------------------------------- hardware
    for p in cloud:
        f = M[p]['facts']
        put(f'hw.{p}.cores', f['Core(s) per socket'], MJ, 'lscpu in machine.txt'); put(f'hw.{p}.tpc', f['Thread(s) per core'], MJ)
        put(f'hw.{p}.instance', f['instance-type'], MJ)
    # local machines: the core budget of the frozen plan (ours@N: physical or performance cores) and the logical CPUs
    for p in local:
        g = os.path.join(LOCAL, p, 'groups-heldout.jsonl')
        n = {int(x) for x in re.findall(r'"ours@(\d+)"', open(g).read()) if int(x) > 1}
        cores = one(list(n), f'{p} core budget')
        put(f'hw.{p}.cores', str(cores), g, 'thread budget "physical or performance cores" of the frozen plan')
        put(f'hw.{p}.logical', str(M[p]['cpu_count']), MJ)
        put(f'hw.{p}.second', str(M[p]['cpu_count'] - cores) if p == 'm3max' else str(M[p]['cpu_count'] // cores), MJ,
            'M3 Max: efficiency cores (logical CPUs - performance cores); EPYC: threads per core')
    # ---------------------------------------------------------------- datasets and sets
    for ds in ('scifact', 'nfcorpus'):
        d = man['datasets'][ds]
        put(f'beir.{ds}.queries', f"{d['n_queries_used']:,}", PREP); put(f'beir.{ds}.docs', f"{d['n_corpus_used']:,}", PREP)
        enc = {man['counts'][f'{ds}-{m}']['docs_encoded'] for m in ('answersmall', 'colbertv2')}
        put(f'beir.{ds}.docs.encoded', f'{one(list(enc), ds + " encoded"):,}', PREP, 'documents that give tokens (both models)')
    for m in ('answersmall', 'colbertv2'):
        put(f'beir.model.{m}.doclen', str(man['models'][m]['document_length']), PREP)
    OA = os.path.join(BENCH, 'overlap-audit.json')
    oa = json.load(open(OA))
    for s, k in (('agent-dev', 'agent'), ('gcsn-dev', 'gcsn'), ('sweep-dev', 'sweep')):
        put(f'dev.{k}.calls', f"{oa['sets'][s]['calls']:,}", OA)
    pr = oa['pairs']['gcsn-dev x gcsn-ho']
    put('overlap.gcsn.texts', str(pr['text_hash_overlap_distinct']), OA, 'held-out query texts that also occur in the development split')
    put('overlap.gcsn.calls', str(oa['heldout_calls_flagged_for_drop']), OA, 'held-out calls removed before the freeze')
    QH = os.path.join(REPO, 'core/prompt-optimization/data/final-run/questions-heldout.json')
    qh = json.load(open(QH))
    put('split.agent.questions', str(qh['n']['total']), QH, f"seed {qh['seed']}, frozen {qh['frozenAt']}")
    put('split.agent.seed', str(qh['seed']), QH)
    # ---------------------------------------------------------------- fixtures: known defects recorded instead of a pass
    logs = (glob.glob(os.path.join(CLOUD, 's8', '*', 'preflight-heldout', 'fixtures.log')) +
            glob.glob(os.path.join(LOCAL, '*', 'preflight-heldout', 'fixtures.log')))
    known = set()
    for f in logs:
        plat = f.split(os.sep)[-3].split('-')[0]
        for line in open(f):
            if 'known defect' in line:
                known.add((plat, line.split()[0]))
    put('fix.known.n', str(len(known)), os.path.join(CLOUD, 's8'), f'{len(logs)} fixture logs; ' + ', '.join(f'{p} {a}' for p, a in sorted(known)))
    # ---------------------------------------------------------------- noise rule R per machine (development A/A run)
    Rs = {}
    for f in glob.glob(os.path.join(CLOUD, 's5-dev', '*', 'noise-*.json')):
        Rs[os.path.basename(os.path.dirname(f))] = json.load(open(f))['R']
    put('noise.R.min', str(min(Rs.values())), os.path.join(CLOUD, 's5-dev'), str(Rs)); put('noise.R.max', str(max(Rs.values())), os.path.join(CLOUD, 's5-dev'))
    # ---------------------------------------------------------------- reduced sweep grid of the local machines
    planned = {}
    for p in local:
        g = os.path.join(LOCAL, p, 'groups-heldout.jsonl')
        cells = set()
        for line in open(g):
            d = json.loads(line)
            if d['name'] == 'ho-warm':
                cells |= set(re.findall(r'sweep-ho/(q\d+-d\d+-len\w+)', line))
        planned[p] = cells
        folders = [x for x in os.listdir(os.path.join(LOCAL, p, 'ho-warm')) if re.match(r'q\d+-d\d+-len\w+$', x)]
        put(f'sweep.{p}.folders', str(len(folders)), os.path.join(LOCAL, p, 'ho-warm'), 'sweep cell folders written')
    common = planned['m3max'] & planned['epyc']
    put('sweep.local.planned', str(len(common)), os.path.join(LOCAL, 'epyc', 'groups-heldout.jsonl'), 'cells of the reduced grid in both local plans')
    # ---------------------------------------------------------------- Graviton4: the smallest-call probe on two instances
    fl = sorted(glob.glob(os.path.join(CLOUD, 'r2', 'arm-r2*', 'floor', 'floor.json')))
    if len(fl) == 2:
        a, b = (json.load(open(x))['arms'] for x in fl)
        both = [k for k in a if k in b and 'floor_us' in a[k] and 'floor_us' in b[k]]
        dfl = max(abs(a[k]['floor_us'] - b[k]['floor_us']) / min(a[k]['floor_us'], b[k]['floor_us']) for k in both) * 100
        dsh = max(abs(a[k]['share'] - b[k]['share']) for k in both) * 100
        put('floor.arm.inst.floordiff', f'{dfl:.0f}', fl[0], f'largest |difference| of the smallest call between the instances, % of the smaller ({len(both)} configurations)')
        put('floor.arm.inst.sharediff', f'{dsh:.1f}', fl[1], 'largest |difference| of the share of the median call, percentage points')
    # ---------------------------------------------------------------- development MRR@10 gate after the CodeSearchNet index rebuild
    # (deviation item dev:gcsnindex). Copied from the eval box (/root/maxsim-v2/mrr-keep/): mrr.log names each run and the
    # addon hash before it; mrr-base.log and mrr-paper.log name the result file of the base (old addon) and paper (new addon) run.
    MK = os.path.join(CLOUD, 'box-mrr-keep')
    if os.path.isdir(MK):
        log = open(os.path.join(MK, 'mrr.log'), errors='replace').read()
        runs = re.findall(r'^([0-9a-f]{64})  \S+\.node\n== (\S+) run (base|paper)( --skip-index)?', log, re.M)
        addon = {name: h for h, _, name, skip in runs if skip}          # the two runs on the rebuilt index
        assert addon['base'] != addon['paper'], 'old and new addon must differ'
        mrr, nq = {}, {}
        for name in ('base', 'paper'):
            lg = open(os.path.join(MK, f'mrr-{name}.log'), errors='replace').read()
            assert re.search(r'Split:\s+dev\b', lg), f'mrr-{name}.log is not the development split'
            f = re.search(r'Results saved to: \S*/(gencodesearchnet_[^/\s]+\.json)', lg).group(1)
            d = json.load(open(os.path.join(MK, f)))
            assert d.get('dataset') == 'gencodesearchnet', f
            mrr[name], nq[name] = d['aggregate']['mrr_at_10'] * 100, d['queryCount']
            put(f'mrr.gcsn.dev.{name}', f'{mrr[name]:.2f}', os.path.join(MK, f),
                f"MRR@10, %, {'old' if name == 'base' else 'new'} addon {addon[name][:8]}, {nq[name]} development queries (run '{name} --skip-index' in mrr.log)")
        put('mrr.gcsn.dev', f"{mrr['paper']:.2f}" if f"{mrr['base']:.2f}" == f"{mrr['paper']:.2f}" else '??differ??', MK, 'MRR@10 of both addons, %, when equal')
        put('mrr.gcsn.dev.queries', f"{nq['paper']:,}" if nq['base'] == nq['paper'] else '??differ??', MK, 'development queries of both runs')
    dump('facts.json', F)
    for k, v in F.items():
        print(f"{k:32s} {v['value']:>12s}  {v['source']}  {v['note'][:70]}")


if __name__ == '__main__':
    main()
