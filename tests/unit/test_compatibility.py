from pathlib import Path
import tempfile
import unittest

from fettle.compatibility import assess_project
from fettle.workspace import initialize_project


class CompatibilityTests(unittest.TestCase):
    def test_reports_legacy_import_conflicting_pins_and_unknown_constraints_without_modifying(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            initialize_project(root, project_id='compat_test', name='Compatibility')
            (root / 'src' / 'legacy.py').write_text('from bittensor.core import subtensor\n')
            (root / 'requirements.txt').write_text('bittensor==10.0.0\nbittensor==11.3.11\nbittensor>=11\n')
            (root / 'pyproject.toml').write_text('[project]\nname="x"\nversion="1"\ndependencies=["bittensor==11.3.11"]\n')
            before = (root / 'requirements.txt').read_bytes()
            result = assess_project(root)
            kinds = {f['kind'] for f in result['findings']}
            self.assertTrue({'legacy-sdk-import', 'sdk-pin-mismatch', 'sdk-constraint-unresolved', 'distinct-exact-pins', 'conflicting-exact-pins'} <= kinds)
            self.assertEqual(before, (root / 'requirements.txt').read_bytes())
            self.assertFalse(result['execution_performed'])

    def test_comments_do_not_trigger_import_and_missing_pin_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            initialize_project(root, project_id='compat_test', name='Compatibility')
            (root / 'src' / 'note.py').write_text('# import bittensor.core\nvalue = "bittensor.core"\n')
            result = assess_project(root)
            self.assertEqual([f['kind'] for f in result['findings']], ['sdk-pin-not-found'])
