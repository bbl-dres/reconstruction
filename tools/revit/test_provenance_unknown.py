"""Run source parser and preflight without Autodesk; no Revit transaction is mocked as a successful clear."""
import ast,collections,math,re,unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT=Path(__file__).parent
def definitions(path,names,ns):
    tree=ast.parse(path.read_text(encoding='utf-8-sig'))
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    exec(compile(tree,str(path),'exec'),ns)
    return ns

class ProvenanceUnknown(unittest.TestCase):
    def setUp(self):
        base=definitions(ROOT/'rvt_base.py',['parse_tag'],{'TAG':'agent:cp'})
        self.V=NS(comment=lambda e:e.comment,mark=lambda e:'source-product',parse_tag=base['parse_tag'],
            RX_SOURCE=re.compile(r'CP-S\d+'),RX_DECISION=re.compile(r'CP-D\d+'),RX_STAGE=re.compile(r's\d+'))
        self.ns={'V':self.V,'DEF':{'tolh':.3,'tolv':.4},'CFG':{},'P':'CP','REPAIRED':[],
                 'host_of':lambda e:None,'math':math}
        definitions(ROOT/'provenance_stage.py',['pname','tolerance_value','validate_unknown_tolerances','values_from'],self.ns)
    def element(self,tokens,valued=False):
        return NS(comment='agent:cp:roof:panel|measured outline|'+tokens,
                  Category=NS(Name='Roofs'),Id=NS(Value=42),LookupParameter=lambda n:NS(HasValue=valued))
    def values(self,tokens):return self.ns['values_from'](self.element(tokens))[0]
    def test_explicit_unknown_never_falls_back(self):
        for token in ['unknown','unquantified','unset','null','none',' UNKNOWN ']:
            with self.subTest(token=token):
                v=self.values('tolh='+token+'|tolv='+token)
                self.assertIsNone(v['Tol_H']);self.assertIsNone(v['Tol_V'])
    def test_numeric_zero_is_not_unknown(self):
        v=self.values('tolh=0|tolv=.125');self.assertEqual(v['Tol_H'],0);self.assertEqual(v['Tol_V'],.125)
    def test_missing_token_keeps_explicit_project_default(self):
        v=self.values('src=CP-S011');self.assertEqual(v['Tol_H'],.3);self.assertEqual(v['Tol_V'],.4)
    def test_null_project_default_stays_unknown(self):
        self.ns['DEF']={'tolh':None,'tolv':'unknown'}
        v=self.values('src=CP-S011');self.assertIsNone(v['Tol_H']);self.assertIsNone(v['Tol_V'])
    def test_invalid_or_nonfinite_bound_is_rejected(self):
        for token in ['not-a-number','nan','inf','-inf','-.01','']:
            with self.subTest(token=token),self.assertRaises(ValueError):self.values('tolh='+token)
    def test_unknown_preserves_other_provenance(self):
        v=self.values('tolh=unknown|tolv=unknown|lod=300|method=measured|src=CP-S011|date=2012')
        self.assertEqual((v['LOD'],v['Method'],v['EvidenceSource'],v['StateDate']),(300,'measured','CP-S011','2012'))
    def test_unknown_rejects_stale_number(self):
        with self.assertRaisesRegex(ValueError,'retains a numeric value'):
            self.ns['validate_unknown_tolerances'](self.element('',True),{'Tol_H':None,'Tol_V':None})
    def test_unset_unknown_does_not_require_clear(self):
        self.ns['validate_unknown_tolerances'](self.element('',False),{'Tol_H':None,'Tol_V':None})
    def test_stale_number_fails_before_transaction(self):
        ns=dict(self.ns);calls=[]
        self.V.start=lambda *a:calls.append(a)
        ns.update(PARTS=['elements'],INP={},doc=object(),collections=collections,report={},
                  model_elements=lambda cats:[self.element('tolh=unknown|tolv=unknown',True)])
        tree=ast.parse((ROOT/'provenance_stage.py').read_text(encoding='utf-8-sig'))
        tree.body=[n for n in tree.body if isinstance(n,ast.If) and ast.unparse(n.test)=="'elements' in PARTS"]
        self.assertEqual(len(tree.body),1)
        with self.assertRaises(ValueError):exec(compile(tree,'fill-block','exec'),ns)
        self.assertEqual(calls,[])

if __name__=='__main__':unittest.main()
