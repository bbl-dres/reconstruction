"""Regression checks for named source storeys with irregular local floor datums."""
import json
from pathlib import Path
import tempfile
import unittest
import x10_build_glb as export


class StoreyClassification(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.config={'buildingId':'test','modelId':'test-r1','namespace':'00000000-0000-0000-0000-000000000001','prefix':'T',
                     'buildingCodes':{'MAIN':{'id':'main','name':'Main'}},
                     'storeys':{'lower':{'elevation':4.58},'upper':{'elevation':8.46}},
                     'storeyLevelPatterns':{'upper':['^Upper(?:_|$)'],'lower':['^Lower(?:_|$)']}}
        self.path=Path(self.temp.name)/'config.json'
        self.load()

    def tearDown(self):
        self.temp.cleanup()

    def load(self):
        self.path.write_text(json.dumps(self.config),encoding='utf-8')
        export.configure(self.path)

    def classify(self,name,z,category='Floors',target='building'):
        return export.classify({'category':category,'level':name,'vm':{'T_Building':'MAIN'}},[[0,z-.03,0],[3,z,4]],z,target)

    def test_local_floor_below_nominal_upper_datum_keeps_its_source_storey(self):
        result=self.classify('Upper_FFL_8380',8.38)
        self.assertEqual(result['floors'],['upper'])
        self.assertEqual(result['primary'],'upper')
        self.assertEqual(result['storeyBasis'],'level-name-pattern')

    def test_local_floor_above_next_datum_can_retain_its_named_lower_storey(self):
        self.assertEqual(self.classify('Lower_FFL_8490',8.49)['primary'],'lower')

    def test_unmatched_levels_retain_existing_elevation_fallback(self):
        result=self.classify('Unmapped',8.38)
        self.assertEqual(result['primary'],'lower')
        self.assertEqual(result['storeyBasis'],'level-elevation')

    def test_configs_without_patterns_keep_existing_behavior(self):
        del self.config['storeyLevelPatterns'];self.load()
        self.assertEqual(self.classify('Upper_FFL_8380',8.38)['primary'],'lower')

    def test_surroundings_have_no_storey_membership(self):
        result=self.classify('Upper_FFL_8380',8.38,target='surroundings')
        self.assertEqual(result['floors'],[])
        self.assertIsNone(result['primary'])
        self.assertEqual(result['storeyBasis'],'not-applicable')

    def test_conflicting_name_mappings_fail_instead_of_selecting_arbitrarily(self):
        self.config['storeyLevelPatterns']['lower'].append('^Upper');self.load()
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            self.classify('Upper_FFL_8380',8.38)

    def test_unknown_storey_id_in_configuration_is_rejected(self):
        self.config['storeyLevelPatterns']['missing']=['^Missing']
        with self.assertRaisesRegex(ValueError,'Unknown storey'):
            self.load()


if __name__=='__main__':unittest.main()
