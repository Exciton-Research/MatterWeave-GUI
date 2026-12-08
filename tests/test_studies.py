import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from matterweave_gui.studies import study_catalog, study_result
from matterweave_gui.workspace import Workspace


class StudyLayouts(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / 'workspace'
        self.root.mkdir()
        self.workspace = Workspace(self.root)
        self.addCleanup(self.workspace.close)

    def seed(self, engine, folder='paper'):
        protocol = engine / folder / 'copper-precision-protocol.json'
        protocol.parent.mkdir(parents=True)
        protocol.write_text('{"study":"Recorded copper"}', encoding='ascii')
        report = engine / 'benchmarks/results/copper-precision/analysis.json.gz'
        report.parent.mkdir(parents=True)
        report.write_bytes(gzip.compress(b'{"paths":[],"diagnostics":[]}'))
        return protocol, report

    def assert_report(self, protocol, report):
        study, = study_catalog(self.workspace)['studies']
        self.assertEqual(study['protocol'], str(protocol.relative_to(self.root)))
        relative_report = str(report.relative_to(self.root))
        self.assertEqual(study['available_reports'], [relative_report])
        self.assertEqual(study_result(self.workspace, 'copper-precision')['source'], relative_report)
        return study

    def test_micro_repo_with_relocated_experiments(self):
        engine = self.root / 'modules/matterweave'
        protocol, report = self.seed(engine, 'benchmarks/protocols')
        raw = self.root / 'experiments/engine/copper-precision/raw/case-1'
        raw.mkdir(parents=True)
        (raw / 'complete.json').touch()
        (engine / 'build').symlink_to('../../experiments/engine', target_is_directory=True)
        self.assertEqual(self.assert_report(protocol, report)['completed_local'], 1)

    def test_legacy_parent_layout(self):
        self.assert_report(*self.seed(self.root / 'matterweave'))

    def test_engine_only_layout(self):
        self.assert_report(*self.seed(self.root))

    def test_engine_symlink_outside_workspace_is_not_discovered(self):
        external = self.base / 'external'
        self.seed(external)
        (self.root / 'modules').mkdir()
        (self.root / 'modules/matterweave').symlink_to(external, target_is_directory=True)
        self.assertEqual(study_catalog(self.workspace), {'studies': []})
        with self.assertRaisesRegex(ValueError, 'not in this workspace'):
            study_result(self.workspace, 'copper-precision')
