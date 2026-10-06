"""Exercise the configured Windows command after copying to unrelated/nested paths."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

CODEX = Path(__file__).resolve().parents[2]

@unittest.skipUnless(os.name == 'nt', 'Native Windows command tests')
class PortabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='codex-harness-copy-')
        self.base = Path(self.temp.name).resolve()
        assert self.base.is_relative_to(Path(tempfile.gettempdir()).resolve())
        self.root = self.base / 'Other Unity 프로젝트'
        self.root.mkdir()
        self.sub = self.root / 'Assets' / 'Nested folder'
        self.sub.mkdir(parents=True)
        shutil.copytree(CODEX, self.root / '.codex', ignore=shutil.ignore_patterns('__pycache__'))
        self.env = {**os.environ, 'CODEX_VERIFICATION_STATE': str(self.base / 'state'), 'CODEX_VERIFICATION_PYTHON': sys.executable}
        self.config = json.loads((self.root / '.codex/hooks.json').read_text(encoding='utf-8'))

    def tearDown(self):
        assert self.base.is_relative_to(Path(tempfile.gettempdir()).resolve())
        self.temp.cleanup()

    def hook(self, event, **args):
        payload = {'hook_event_name': event, 'session_id': 'copy-smoke', 'turn_id': 'turn-1', 'cwd': str(self.root), **args}
        command = self.config['hooks'][event][0]['hooks'][0]['commandWindows']
        result = subprocess.run(command, shell=True, cwd=self.sub, input=json.dumps(payload, ensure_ascii=False), capture_output=True, text=True, encoding='utf-8', env=self.env, timeout=12)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(result.stdout.strip(), result.stderr)
        return json.loads(result.stdout)

    def test_nested_cwd_spaces_unicode_and_stop_once(self):
        pre = self.hook('PreToolUse', tool_name='Bash', tool_use_id='1')
        self.assertIn(str(self.root / '.codex/hooks/verification/README.md'), pre['hookSpecificOutput']['additionalContext'])
        path = self.root / '검증 안내.md'
        path.write_text('changed', encoding='utf-8')
        self.hook('PostToolUse', tool_name='Bash', tool_use_id='1', tool_response={'exit_code': 0})
        stop = self.hook('Stop')
        self.assertEqual('block', stop['decision'])
        self.assertIn('검증 안내.md', stop['reason'])
        self.assertNotIn('decision', self.hook('Stop', stop_hook_active=True))

    def test_moved_root_state_isolation(self):
        self.hook('PreToolUse', tool_name='Bash', tool_use_id='1')
        (self.root / 'changed.md').write_text('changed')
        self.hook('PostToolUse', tool_name='Bash', tool_use_id='1', tool_response={'exit_code': 0})
        other = self.base / 'AnotherRoot'
        shutil.copytree(self.root, other, ignore=shutil.ignore_patterns('__pycache__'))
        old_root, old_sub = self.root, self.sub
        self.root, self.sub = other, other / 'Assets/Nested folder'
        self.hook('PreToolUse', tool_name='Bash', tool_use_id='2')
        self.hook('PostToolUse', tool_name='Bash', tool_use_id='2', tool_response={'exit_code': 0})
        self.assertEqual({}, self.hook('Stop'))
        self.root, self.sub = old_root, old_sub
        self.assertEqual('block', self.hook('Stop')['decision'])

    def test_invalid_explicit_python_is_fail_open(self):
        self.env['CODEX_VERIFICATION_PYTHON'] = str(self.root / 'not-installed.exe')
        output = self.hook('PreToolUse', tool_name='Bash', tool_use_id='1')
        self.assertIn('Python 3.12+', output['systemMessage'])
        self.assertNotIn('decision', output)

    def test_installed_runtime_lookup_without_override(self):
        self.env.pop('CODEX_VERIFICATION_PYTHON')
        output = self.hook('PreToolUse', tool_name='Bash', tool_use_id='1')
        self.assertIn('hookSpecificOutput', output)

if __name__ == '__main__':
    unittest.main(verbosity=2)
