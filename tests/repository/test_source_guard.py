"""Real Git-index/history regressions for accidental device-data publication."""
from pathlib import Path
import subprocess
import tempfile
import unittest

GUARD = Path(__file__).resolve().parents[2] / 'tools/check_repository.py'

class SourceGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.git('init', '-q', '--initial-branch=main')
        self.git('config', 'user.name', 'Source policy test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.git('config', 'core.hooksPath', '/dev/null')
    def tearDown(self):
        self.tmp.cleanup()
    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True)
    def check(self, option):
        return subprocess.run(['python3', str(GUARD), option], cwd=self.root, capture_output=True, text=True)
    def add(self, name, contents):
        p = self.root / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(contents)
        self.git('add', '-f', name)
    def test_text_source_is_accepted(self):
        self.add('main.c', b'int main(void) { return 0; }\n')
        self.assertEqual(self.check('--staged').returncode, 0)
    def test_force_added_encrypted_artifact_is_rejected(self):
        self.add('notes.enc', b'not a real key: synthetic encrypted artifact')
        self.assertEqual(self.check('--staged').returncode, 1)
    def test_binary_disguised_as_source_is_rejected(self):
        self.add('main.c', b'\x00\x01\x02')
        self.assertEqual(self.check('--staged').returncode, 1)
    def test_removed_artifact_remains_rejected_in_history(self):
        self.add('old.bin', b'synthetic device dump')
        self.git('commit', '-qm', 'Fixture with forbidden artifact')
        self.git('rm', '-q', 'old.bin')
        self.git('commit', '-qm', 'Remove fixture')
        self.assertEqual(self.check('--history').returncode, 1)
    def test_private_key_container_is_rejected_without_printing_contents(self):
        marker = b'-----BEGIN ' + b'PRIVATE KEY-----\n'
        self.add('example.c', marker + b'SYNTHETIC_TEST_CONTENT\n')
        result = self.check('--staged')
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('SYNTHETIC_TEST_CONTENT', result.stderr)
