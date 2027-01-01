"""Validate an IFC file against the schema and all EXPRESS rules, on several processor cores.

python ifc_validate.py MODEL.ifc

The tests are those of ifcopenshell.validate with express_rules=True. Every worker opens the whole file and tests its share of the
instances; rules about the whole file and the uniqueness of the GlobalIds are tested on all of them. Used by export_ifc.py.
Exit code: 0 no finding, 1 findings.
"""
import collections, json, os, subprocess, sys
import ifcopenshell, ifcopenshell.validate
import ifcopenshell.express.rule_executor as executor

SMALL = 5_000_000      # bytes; below this one process is faster


class Share(ifcopenshell.file):
    """A file that hands out only every n-th instance to the loops of the validator. Inside a rule the file is whole."""
    share = (0, 1)

    def __iter__(self):
        k, n = self.share
        return (x for i, x in enumerate(super().__iter__()) if i % n == k)

    def by_type(self, *a, **kw):
        rows = super().by_type(*a, **kw); k, n = self.share
        return rows[k::n] if sys._getframe(1).f_code is executor.run.__code__ else rows


class Log(ifcopenshell.validate.json_logger):
    def log(self, level, message, *args): self.statements.append(dict(self.state, level=level, message=message % args if args else message))      # the texts of a model may hold a %


def part(file, k=0, n=1):
    """Findings of one share, as plain data"""
    f = ifcopenshell.open(str(file)); f.__class__ = Share; f.share = (k, n); log = Log(); ifcopenshell.validate.validate(f, log, express_rules=True); out = json.loads(json.dumps(log.statements, default=str))
    if k == 0 and n > 1:      # a share sees only its own GlobalIds
        count = collections.Counter(x.GlobalId for x in f.by_type('IfcRoot')); out += [dict(level='error', type='schema', attribute='IfcRoot.GlobalId', message=f'Rule IfcRoot.UR1: the GlobalId {g} is used {c} times') for g, c in count.items() if c > 1]
    return out


def validate(file, workers=None):
    """All findings of a file, each once. An empty list means valid."""
    n = workers or (1 if os.path.getsize(file) < SMALL else max(1, min(8, (os.cpu_count() or 2) // 2)))
    if n == 1: return part(file)
    runs = [subprocess.Popen([sys.executable, '-W', 'ignore', os.path.abspath(__file__), str(file), str(k), str(n)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}) for k in range(n)]; seen = {}
    try:
        for r in runs:
            text, error = r.communicate()
            if r.returncode: raise RuntimeError('Validation stopped: ' + error.decode('utf-8', 'replace')[-2000:])
            for x in json.loads(text): seen.setdefault(json.dumps(x, sort_keys=True), x)
    finally:
        for r in runs:
            if r.poll() is None: r.kill()
    return list(seen.values())


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) == 4: print(json.dumps(part(sys.argv[1], *map(int, sys.argv[2:])), ensure_ascii=False)); sys.exit(0)
    if len(sys.argv) != 2: sys.exit(__doc__)
    found = validate(sys.argv[1]); print(json.dumps(found, indent=1, ensure_ascii=False)); sys.exit(bool(found))
