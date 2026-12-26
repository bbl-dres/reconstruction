"""Regression contract for newly generated shared accuracy definitions (CPython)."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


SPEC = importlib.util.spec_from_file_location('shared_parameters_under_test', Path(__file__).with_name('shared_parameters.py'))
GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)


class SharedAccuracyClearabilityTests(unittest.TestCase):
    def generate(self, directory, prefix='CP'):
        with mock.patch.object(sys, 'argv', ['shared_parameters.py', '--prefix', prefix, '--out', str(directory)]), contextlib.redirect_stdout(io.StringIO()):
            status = GENERATOR.main()
        return status, directory / (prefix + '_Provenance_SharedParameters.txt')

    def test_only_absolute_accuracy_fields_are_clearable_for_any_prefix(self):
        for prefix in ('CP', 'RH'):
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as tmp:
                status, path = self.generate(Path(tmp), prefix)
                self.assertEqual(status, 0)
                payload = path.read_bytes()
                self.assertTrue(payload.startswith(b'\xff\xfe'))
                text = payload.decode('utf-16')
                self.assertNotIn('\n', text.replace('\r\n', ''))
                rows = [line.split('\t') for line in text.splitlines() if line.startswith('PARAM\t')]
                self.assertEqual(len(rows), len(GENERATOR.PARAMS))
                clearable = {row[2] for row in rows if row[9] == '1'}
                self.assertEqual(clearable, {prefix + '_Tol_H', prefix + '_Tol_V'})
                for row in rows:
                    self.assertEqual(len(row), 10)
                    self.assertEqual(row[6], '1')
                    self.assertEqual(row[8], '1')
                    if row[2] in clearable:
                        self.assertEqual(row[3], 'NUMBER')

    def test_existing_file_and_guids_are_never_rewritten_implicitly(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            status, path = self.generate(directory)
            self.assertEqual(status, 0)
            original = path.read_bytes()
            status, same_path = self.generate(directory)
            self.assertEqual(status, 1)
            self.assertEqual(path, same_path)
            self.assertEqual(original, path.read_bytes())

    def test_legacy_nonclearable_definition_requires_explicit_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            _, path = self.generate(directory)
            lines = path.read_bytes().decode('utf-16').splitlines()
            legacy = []
            for line in lines:
                fields = line.split('\t')
                if fields[0] == 'PARAM' and fields[2] in ('CP_Tol_H', 'CP_Tol_V'):
                    fields[9] = '0'
                    line = '\t'.join(fields)
                legacy.append(line)
            payload = ('\r\n'.join(legacy) + '\r\n').encode('utf-16')
            path.write_bytes(payload)
            status, _ = self.generate(directory)
            self.assertEqual(status, 1)
            self.assertEqual(path.read_bytes(), payload)


if __name__ == '__main__':
    unittest.main()
