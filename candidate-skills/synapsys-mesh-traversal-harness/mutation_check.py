"""Mutation controls: plant one defect at a time in a COPY of this skill (engine or harness), run the suite there, and
require it to fail ("killed"). A surviving mutant means a containment property is untested. The real tree is never edited.
Engine mutants run with MESH_ENGINE_ALLOW_DRIFT=1 (the pin check would otherwise kill every one of them trivially)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EP = 'engine_pin/'
MUTANTS = [
    # (id, file, old, new)
    ('E01 reverse direction accepted', EP + 'relationship_rules.py', "return [f(FAIL, 'DIR1',", "return [] or [f(FAIL, 'DIR1',"),
    ('E02 unknown verb accepted', EP + 'relationship_rules.py', "if verb not in self.verbs:\n            return [f(FAIL, 'VB1'", "if False:\n            return [f(FAIL, 'VB1'"),
    ('E03 structural verbs executable (VB2 off)', EP + 'relationship_rules.py', "return [f(INCOMPLETE, 'VB2'", "return [] or [f(INCOMPLETE, 'VB2'"),
    ('E04 verb allowed outside its kind', EP + 'relationship_rules.py', "if kind and verb not in self.modes.get(kind, ()):", "if False:"),
    ('E05 cardinality (to-side) ignored', EP + 'relationship_rules.py', "if right == '1':", "if False:"),
    ('E06 composition cycles ignored', EP + 'relationship_rules.py', "if rel is None or rel['nature'] != 'composition':\n            return []", "if True:\n            return []"),
    ('E07 movement outside shape allowed', EP + 'relationship_rules.py', "out.append(f(FAIL, 'K2',", "out.append(f(INCOMPLETE, 'K2',"),
    ('E08 step order not enforced', EP + 'library.py', "if s['step'] != step:", "if False:"),
    ('E09 step owner not enforced', EP + 'library.py', "if actor != s['owner']:", "if False:"),
    ('E10 self-assurance allowed', EP + 'library.py', "if receipt.get('by') == exe.get('by') or", "if False and receipt.get('by') == exe.get('by') or"),
    ('E11 second writer allowed', EP + 'library.py', "if pkg['writer'] and receipt.get('writer') and pkg['writer'] != receipt.get('writer'):", "if False:"),
    ('E12 unapproved resources allowed', EP + 'library.py', "if missing:\n            return False, 'resources not approved", "if False:\n            return False, 'resources not approved"),
    ('E13 audit chain never fails', EP + 'library.py', "if body['prev'] != prev or F.canon_sha(body) != ev['hash']:\n            return False, ev.get('seq')", "if False:\n            return False, ev.get('seq')"),
    ('E14 release scope hash ignored', EP + 'fractal.py', "if scope_sha is not None and release['scope_sha'] != scope_sha:", "if False:"),
    ('E15 expired release accepted', EP + 'fractal.py', "if now is not None and str(release['expires']) <= str(now):", "if False:"),
    ('E16 write mode floor removed', EP + 'fractal.py', "if mode < 6:", "if False:"),
    ('E17 write without release allowed', EP + 'fractal.py', "if not release:\n        return False, 'no release for this write'", "if False:\n        return False, 'no release for this write'"),
    ('E18 protected steps not classified protected', EP + 'conformance.py', "if acts and any(env.startswith(p) for p in PROTECTED_ENVS):", "if False:"),
    ('E19 Navigator rank ignores eligibility', EP + 'oba.py', "key = lambda r: (0 if r.get('eligible') else 1,", "key = lambda r: (0,"),
    ('E20 door admits any Context', EP + 'library.py', "if el['door']['requires_context'] and context != el['header']['context']:", "if False:"),
    ('E21 rollback plan not required', EP + 'library.py', "if writes and not pkg['scope'].get('rollback'):", "if False:"),
    ('H01 harness: HELD reported as PASS', 'traverse.py', "return 'HELD' if findings else 'PASS'", "return 'PASS'"),
    ('H02 harness: hop skips the engine edge check', 'traverse.py', "fnd = E.reg.edge_findings(rel, a, b)", "fnd = []"),
    ('H03 harness: structural hop marked executable', 'traverse.py', "'executes': False}", "'executes': True}"),
    ('H04 harness: release step dropped from rehearsal receipts', 'traverse.py', "            if not release:\n                break\n", "            if not release:\n                continue\n"),
    ('H05 harness: planted defect G4 removed from log', 'traverse.py', "'node': 'v20_programme_load', 'pathway': [5], 'env': 'V20-PROD',\n     'action': 'write done outside", "'node': 'v20_programme_load', 'pathway': [1], 'env': 'local',\n     'action': 'write done outside"),
    ('H06 harness: *_ALL overlays used for planning', 'traverse.py', "if rid.endswith('_ALL'):\n            continue", "if False:\n            continue"),
]


def run(mut, tmp):
    mid, rel, old, new = mut
    dst = os.path.join(tmp, 'copy')
    shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
    p = os.path.join(dst, rel)
    src = open(p, encoding='utf-8').read()
    if src.count(old) != 1:
        return {'id': mid, 'status': 'NOT_APPLIED', 'matches': src.count(old)}
    open(p, 'w', encoding='utf-8').write(src.replace(old, new))
    env = dict(os.environ, MESH_ENGINE_ALLOW_DRIFT='1', PYTHONDONTWRITEBYTECODE='1')
    r = subprocess.run([sys.executable, '-I', '-m', 'pytest', '-q', '-x', '-p', 'no:cacheprovider', 'test_traversal.py'],
                       cwd=dst, env=env, capture_output=True, text=True, timeout=120)
    shutil.rmtree(dst)
    return {'id': mid, 'status': 'KILLED' if r.returncode != 0 else 'SURVIVED'}


def main():
    res = []
    with tempfile.TemporaryDirectory() as tmp:
        base = subprocess.run([sys.executable, '-I', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'test_traversal.py'], cwd=HERE,
                              capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        print('baseline:', base.stdout.strip().splitlines()[-1])
        if base.returncode:
            sys.exit('baseline must pass before mutation')
        for m in MUTANTS:
            r = run(m, tmp)
            res.append(r)
            print('%-9s %s' % (r['status'], r['id']))
    killed = sum(r['status'] == 'KILLED' for r in res)
    print('mutants killed %d of %d' % (killed, len(res)))
    json.dump(res, open(os.path.join(tempfile.gettempdir(), 'mesh_traversal_mutants.json'), 'w'), indent=1)
    sys.exit(0 if killed == len(res) else 1)


if __name__ == '__main__':
    main()
