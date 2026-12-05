"""Real temporary-project tests; no Editor, packages or global registration."""
from pathlib import Path
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('installer', Path(__file__).with_name('setup_harness.py'))
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)


class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pwsh = h.find_pwsh()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='harness-tests-')
        self.base = Path(self.temp.name).resolve()
        self.original_package = h.PACKAGE
        self.package = self.base/'Different user 도구'/'Portable Harness'
        shutil.copytree(h.PACKAGE, self.package, ignore=shutil.ignore_patterns('.git', '__pycache__', '*.pyc'))
        h.PACKAGE = self.package
        self.root = self.base/'Unity 프로젝트 with spaces'
        self.make_project(self.root)
        self.backup = self.base/'backups'

    def tearDown(self):
        h.PACKAGE = self.original_package
        assert self.base.is_relative_to(Path(tempfile.gettempdir()).resolve())
        self.temp.cleanup()

    def make_project(self, root):
        (root/'ProjectSettings').mkdir(parents=True)
        (root/'Packages').mkdir()
        (root/'Assets/Scripts').mkdir(parents=True)
        (root/'ProjectSettings/ProjectVersion.txt').write_text('m_EditorVersion: 6000.3.6f1\n', encoding='utf-8')
        (root/'Packages/manifest.json').write_text(json.dumps({'dependencies': {'com.unity.test-framework': '1.6.0'}}), encoding='utf-8')

    def git(self, root, *args):
        return subprocess.run(['git', '-C', str(root), *args], capture_output=True, check=True).stdout.decode('utf-8').strip()

    def install(self, choice='no'):
        return h.apply(self.root, h.inspect(self.root), choice, self.backup)

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def write(self, rel, data):
        path = self.root/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_fresh_install_records_and_no_git_initialization(self):
        before = self.snapshot()
        result = self.install('yes')
        self.assertEqual('installed', result['status'])
        self.assertIsNone(result['git']['repository'])
        self.assertFalse((self.root/'.git').exists())
        for rel, b in before.items():
            self.assertEqual(b, (self.root/rel).read_bytes())
        self.assertIn(str(self.root), (self.root/'docs/ai/PROJECT.md').read_text(encoding='utf-8'))
        self.assertIn('com.unity.test-framework', (self.root/'docs/ai/PROJECT.md').read_text(encoding='utf-8'))
        self.assertEqual(b'', (self.root/'docs/ai/COMMANDS.md').read_bytes())
        skill_count = len(list((self.package/'template/.agents/skills').glob('*/SKILL.md')))
        self.assertIn(f'{skill_count} skills', result['validation'])
        state = json.loads((self.root/h.STATE).read_text(encoding='utf-8'))
        self.assertEqual(str(self.package), state['source'])
        self.assertEqual(h.encode((self.root/'AGENTS.md').read_bytes()), state['files']['AGENTS.md']['installed'])
        self.assertIsNone(state['repository'])

    def test_claude_settings_merge_preserves_private_settings_and_other_hooks(self):
        original = {'env': {'PERSONAL_SETTING': 'fixture'}, 'permissions': {'deny': ['Bash(rm *)']},
                    'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'echo personal-hook'}]}]}}
        self.write('.claude/settings.local.json', json.dumps(original).encode())
        plan = h.inspect(self.root)
        self.assertEqual('conflict', plan['files']['.claude/settings.local.json']['status'])
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'Unresolved conflict'):
            h.apply(self.root, plan, 'no', self.backup)
        self.assertEqual(before, self.snapshot())
        merged = json.loads((self.package/'template/.claude/settings.local.json').read_text(encoding='utf-8'))
        merged.update(env=original['env'], permissions=original['permissions'])
        merged['hooks']['Stop'] += original['hooks']['Stop']
        plan['files']['.claude/settings.local.json'].update(status='resolved', content=h.encode(json.dumps(merged).encode()))
        h.apply(self.root, plan, 'no', self.backup)
        actual = json.loads((self.root/'.claude/settings.local.json').read_text(encoding='utf-8'))
        self.assertEqual(original['env'], actual['env'])
        self.assertEqual(original['permissions'], actual['permissions'])
        self.assertEqual(2, len(actual['hooks']['Stop']))
        self.install()
        self.assertEqual(actual, json.loads((self.root/'.claude/settings.local.json').read_text(encoding='utf-8')))

    def test_both_clients_install_update_and_exclude_without_shared_gitignore_changes(self):
        self.git(self.root, 'init')
        ignore = self.write('.gitignore', b'/Library/\n')
        result = self.install('yes')
        for rel in ('CLAUDE.md', '.claude/settings.local.json', '.claude/.sync-claude.json',
                    '.claude/agents/unity_validator.md', '.claude/skills/bug-fix/SKILL.md', 'scripts/ai/sync-claude.ps1'):
            self.assertIn(rel, result['git']['ignored'])
        self.assertEqual(b'/Library/\n', ignore.read_bytes())
        source = self.package/'template/CLAUDE.md'
        source.write_bytes(source.read_bytes()+'\n공통 안내 갱신\n'.encode())
        self.install('yes')
        self.assertEqual(source.read_bytes(), (self.root/'CLAUDE.md').read_bytes())
        self.assertEqual(b'/Library/\n', ignore.read_bytes())
        self.assertEqual('unchanged', h.inspect(self.root)['files']['CLAUDE.md']['status'])

    def test_inspection_is_read_only_and_conflict_requires_resolution(self):
        self.write('AGENTS.md', b'# Existing project policy\n')
        before = self.snapshot()
        plan = h.inspect(self.root)
        self.assertEqual('conflict', plan['files']['AGENTS.md']['status'])
        with self.assertRaisesRegex(ValueError, 'Unresolved conflict'):
            h.apply(self.root, plan, 'no', self.backup)
        self.assertEqual(before, self.snapshot())
        self.assertFalse(self.backup.exists())

    def test_existing_config_semantic_merge_and_preserved_commands(self):
        config = b'model = "existing-model"\n# keep my comment\n[mcp_servers.private]\ncommand = "existing-tool"\n'
        self.write('.codex/config.toml', config)
        self.write('docs/ai/COMMANDS.md', b'My existing command\n')
        plan = h.inspect(self.root)
        prepared = self.base/'merged.toml'
        prepared.write_bytes(config.split(b'[mcp_servers')[0]+(self.package/'template/.codex/config.toml').read_bytes()+b'\n[mcp_servers.private]\ncommand = "existing-tool"\n')
        planfile = self.base/'plan.json'
        planfile.write_text(json.dumps(plan, ensure_ascii=False), encoding='utf-8')
        h.resolve(planfile, '.codex/config.toml', prepared)
        h.apply(self.root, h.load_plan(planfile), 'no', self.backup)
        self.assertEqual(prepared.read_bytes(), (self.root/'.codex/config.toml').read_bytes())
        self.assertEqual(b'My existing command\n', (self.root/'docs/ai/COMMANDS.md').read_bytes())

    def test_repeat_preserves_local_changes_updates_facts_and_syncs_claude(self):
        self.install()
        path = self.root/'.agents/skills/bug-fix/SKILL.md'
        path.write_bytes(path.read_bytes()+b'\nLocal project rule\n')
        record = self.root/'docs/ai/PROJECT.md'
        record.write_bytes(record.read_bytes()+b'\nMy game design\n')
        (self.root/'ProjectSettings/ProjectVersion.txt').write_text('m_EditorVersion: 6000.4.0f1\n')
        plan = h.inspect(self.root)
        self.assertEqual('preserve', plan['files']['.agents/skills/bug-fix/SKILL.md']['status'])
        h.apply(self.root, plan, 'no', self.backup)
        self.assertIn(b'Local project rule', path.read_bytes())
        self.assertIn(b'My game design', record.read_bytes())
        self.assertIn(b'6000.4.0f1', record.read_bytes())
        derived = '.claude/skills/bug-fix/SKILL.md'
        current = (self.root/derived).read_bytes()
        self.assertIn(b'Local project rule', current)
        state = json.loads((self.root/h.STATE).read_text(encoding='utf-8'))
        self.assertEqual(h.sha(current), state['files'][derived]['installed_hash'])

    def test_update_generates_claude_from_merged_skill(self):
        self.install()
        skill = '.agents/skills/bug-fix/SKILL.md'
        project_skill = self.root/skill
        source_skill = self.package/'template'/skill
        project_skill.write_bytes(project_skill.read_bytes()+b'\nLocal project rule\n')
        source_skill.write_bytes(source_skill.read_bytes().replace(b'name: bug-fix', b'name: bug-fix\nversion: 2', 1))
        result = self.install()
        generated = (self.root/'.claude/skills/bug-fix/SKILL.md').read_bytes()
        self.assertIn(b'Local project rule', generated)
        self.assertIn(b'version: 2', generated)
        self.assertIn('OK Claude', result['validation'])

    def test_claude_edit_stops_update_before_project_writes(self):
        self.install()
        derived = '.claude/skills/bug-fix/SKILL.md'
        path = self.root/derived
        path.write_bytes(path.read_bytes()+b'\nClaude customization\n')
        source = self.package/'template/CLAUDE.md'
        source.write_bytes(source.read_bytes()+b'\nPending upstream change\n')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, re.escape(derived)):
            self.install()
        self.assertEqual(before, self.snapshot())

    def test_failed_claude_check_restores_generated_files_and_install_state(self):
        self.install()
        path = self.root/'.agents/skills/bug-fix/SKILL.md'
        path.write_bytes(path.read_bytes()+b'\nLocal project rule\n')
        before = self.snapshot()
        real_sync = h.sync_claude

        def fail_last_check(root, pwsh, *, check=False):
            if check:
                self.assertIn(b'Local project rule', (root/'.claude/skills/bug-fix/SKILL.md').read_bytes())
                raise ValueError('fixture Claude check failed')
            return real_sync(root, pwsh)

        with patch.object(h, 'sync_claude', side_effect=fail_last_check):
            with self.assertRaisesRegex(RuntimeError, r'fixture Claude check failed.*rollback_pending=\[\]'):
                self.install()
        self.assertEqual(before, self.snapshot())

    def test_independent_update_merges_and_overlapping_update_conflicts(self):
        self.install()
        path = self.root/'.codex/AGENTS.md'
        source = self.package/'template/.codex/AGENTS.md'
        path.write_bytes(path.read_bytes()+b'\nLocal addition\n')
        initial_title = source.read_bytes().splitlines()[0]
        updated_title = b'# Updated source guide'
        source.write_bytes(source.read_bytes().replace(initial_title, updated_title, 1))
        plan = h.inspect(self.root)
        self.assertEqual('update', plan['files']['.codex/AGENTS.md']['status'])
        h.apply(self.root, plan, 'no', self.backup)
        self.assertIn(b'Local addition', path.read_bytes())
        self.assertIn(updated_title, path.read_bytes())
        path.write_bytes(path.read_bytes().replace(updated_title, b'# LOCAL TITLE'))
        source.write_bytes(source.read_bytes().replace(updated_title, b'# SOURCE TITLE'))
        self.assertEqual('conflict', h.inspect(self.root)['files']['.codex/AGENTS.md']['status'])

    def test_removed_source_files_are_retained(self):
        self.install()
        (self.package/'template/.codex/agents/.gitkeep').unlink()
        plan = h.inspect(self.root)
        self.assertIn('.codex/agents/.gitkeep', plan['retained_removed'])
        h.apply(self.root, plan, 'no', self.backup)
        self.assertTrue((self.root/'.codex/agents/.gitkeep').exists())

    def test_git_choice_switch_preserves_user_rules_and_tracked_files(self):
        self.git(self.root, 'init')
        exclude = Path(h.git_info(self.root)['exclude'])
        user = b'# user rule\r\n/custom-file\r\n/docs/ai/PROJECT.md'
        exclude.write_bytes(user)
        self.write('AGENTS.md', (self.package/'template/AGENTS.md').read_bytes())
        self.git(self.root, 'add', 'AGENTS.md')
        first = self.install('yes')
        self.assertIn('AGENTS.md', first['git']['tracked'])
        self.assertIn('docs/ai/PROJECT.md', first['git']['ignored'])
        self.assertTrue(exclude.read_bytes().endswith(user))
        self.assertNotIn(b'/docs/\n', exclude.read_bytes())
        second = self.install('no')
        self.assertEqual(user, exclude.read_bytes())
        self.assertIn('docs/ai/PROJECT.md', second['git']['ignored'])
        self.assertIn('AGENTS.md', second['git']['tracked'])
        self.assertNotIn('.agents/skills/bug-fix/SKILL.md', second['git']['ignored'])

    def test_nested_unity_root_excludes_only_its_files(self):
        repo = self.base/'Outer Repo'
        repo.mkdir()
        self.git(repo, 'init')
        self.root = repo/'Nested Unity 프로젝트'
        self.make_project(self.root)
        self.install('yes')
        exclude = Path(h.git_info(self.root)['exclude']).read_text(encoding='utf-8')
        self.assertIn('/Nested Unity 프로젝트/AGENTS.md', exclude)
        self.assertNotIn('/Nested Unity 프로젝트/docs/\n', exclude)

    def test_worktree_git_exclude_and_other_project_block_preservation(self):
        repo = self.base/'Main Repo'
        repo.mkdir()
        self.git(repo, 'init')
        self.git(repo, '-c', 'user.name=HarnessTest', '-c', 'user.email=test@example.invalid', 'commit', '--allow-empty', '-m', 'temporary fixture')
        worktree = self.base/'Linked Worktree'
        self.git(repo, 'worktree', 'add', '-b', 'fixture', str(worktree))
        self.root = worktree/'Game'
        self.make_project(self.root)
        self.install('yes')
        info = h.git_info(self.root)
        self.assertEqual(str((repo/'.git/info/exclude').resolve()), info['exclude'])
        first = Path(info['exclude']).read_bytes()
        self.root = repo/'AnotherGame'
        self.make_project(self.root)
        self.install('yes')
        self.assertEqual(2, Path(info['exclude']).read_bytes().count(b'# BEGIN CodexHarness'))
        self.install('no')
        self.assertEqual(first, Path(info['exclude']).read_bytes())

    def test_stale_project_source_and_facts_rejected_before_mutation(self):
        plan = h.inspect(self.root)
        self.write('AGENTS.md', b'new concurrent work')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'File/source changed'):
            h.apply(self.root, plan, 'no', self.backup)
        self.assertEqual(before, self.snapshot())
        (self.root/'AGENTS.md').unlink()
        plan = h.inspect(self.root)
        source = self.package/'template/.codex/AGENTS.md'
        source.write_bytes(source.read_bytes()+b'\nNew source\n')
        with self.assertRaisesRegex(ValueError, 'Project/source/version changed'):
            h.apply(self.root, plan, 'no', self.backup)
        plan = h.inspect(self.root)
        (self.root/'ProjectSettings/ProjectVersion.txt').write_text('m_EditorVersion: changed\n')
        with self.assertRaisesRegex(ValueError, 'State/Git/project facts changed'):
            h.apply(self.root, plan, 'no', self.backup)

    def test_failure_rolls_back_project_and_exclude(self):
        self.git(self.root, 'init')
        info = h.git_info(self.root)
        before = self.snapshot()
        old_exclude = Path(info['exclude']).read_bytes()
        with patch.object(h, 'verify', side_effect=ValueError('synthetic validation failure')):
            with self.assertRaisesRegex(RuntimeError, r'rollback_pending=\[\]'):
                self.install('yes')
        self.assertEqual(before, self.snapshot())
        self.assertEqual(old_exclude, Path(info['exclude']).read_bytes())
        self.assertTrue(list(self.backup.rglob('journal.json')))
        self.assertFalse(list(self.root.rglob('.harness-*')))

    def test_failed_update_restores_existing_installation_state(self):
        self.install()
        before = self.snapshot()
        p = self.package/'template/.codex/AGENTS.md'
        p.write_bytes(p.read_bytes()+b'\nNew source\n')
        with patch.object(h, 'verify', side_effect=ValueError('failure')):
            with self.assertRaises(RuntimeError):
                self.install()
        self.assertEqual(before, self.snapshot())

    def test_rollback_does_not_overwrite_concurrent_user_edit(self):
        def fail(*args):
            (self.root/'AGENTS.md').write_bytes(b'Concurrent user text')
            raise ValueError('failure with external edit')
        with patch.object(h, 'verify', side_effect=fail):
            with self.assertRaisesRegex(RuntimeError, 'AGENTS.md'):
                self.install()
        self.assertEqual(b'Concurrent user text', (self.root/'AGENTS.md').read_bytes())

    def test_invalid_runtime_has_no_target_writes(self):
        before = self.snapshot()
        env = {**os.environ, 'CODEX_HARNESS_POWERSHELL': str(self.base/'missing.exe')}
        with patch.object(os, 'environ', env):
            with self.assertRaisesRegex(ValueError, 'PowerShell 7 is unavailable'):
                self.install()
        self.assertEqual(before, self.snapshot())
        self.assertFalse(self.backup.exists())

    def test_git_choice_required_on_cli_and_invalid_paths_rejected(self):
        result = subprocess.run([sys.executable, str(self.package/'scripts/setup_harness.py'), 'apply', '--project', str(self.root), '--plan', str(self.base/'plan.json')], capture_output=True)
        self.assertNotEqual(0, result.returncode)
        self.assertFalse((self.root/'.codex').exists())
        for value in ['../escape', '/absolute', '.codex/../Assets/file', '.codex\\evil', 'NUL.txt', 'folder./file']:
            with self.assertRaises(ValueError):
                h.safe(self.root, value)

    def test_bundled_pwsh_without_path(self):
        home = self.base/'Other Windows 사용자'
        executable = home/'.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell/pwsh.exe'
        executable.parent.mkdir(parents=True)
        executable.touch()
        # 가짜 환경은 Python 조회에만 적용하고 하위 Git 프로세스의 실제 환경은 유지한다.
        env = {**os.environ, 'PATH': '', 'CODEX_HARNESS_POWERSHELL': '', 'CODEX_VERIFICATION_POWERSHELL': ''}
        with patch.object(os, 'environ', env), patch.object(h.Path, 'home', return_value=home), \
                patch.object(h.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as execute:
            self.assertEqual(str(executable), h.find_pwsh())
            self.assertEqual(str(executable), execute.call_args.args[0][0])

    def test_exclude_bom_and_metacharacters(self):
        original = b'\xef\xbb\xbf# user\r\n/custom'
        git = {'repo': str(self.base)}
        project = self.base/'Project [special]!'
        added = h.exclude_bytes(original, project, git, {'AGENTS.md'}, 'yes')
        self.assertTrue(added.startswith(b'\xef\xbb\xbf'))
        self.assertIn(b'/Project \\[special\\]\\!/AGENTS.md', added)
        self.assertEqual(original, h.exclude_bytes(added, project, git, {'AGENTS.md'}, 'no'))

    def test_real_structure_failure_rolls_back(self):
        plan = h.inspect(self.root)
        entry = plan['files']['AGENTS.md']
        entry['content'] = h.encode(h.decode(entry['content'])+b'\n[Missing](missing-document.md)\n')
        before = self.snapshot()
        with self.assertRaisesRegex(RuntimeError, 'Structure check failed'):
            h.apply(self.root, plan, 'no', self.backup)
        self.assertEqual(before, self.snapshot())

    def test_wrapper_and_relocated_source(self):
        plan = self.base/'plan with spaces.json'
        wrapper = self.package/'scripts/setup-harness.ps1'
        env = {**os.environ, 'CODEX_HARNESS_PYTHON': sys.executable}
        def cli(*args):
            return subprocess.run([self.pwsh, '-NoProfile', '-File', str(wrapper), *args], capture_output=True, text=True, encoding='utf-8', env=env)
        result = cli('inspect', '--project', str(self.root), '--plan', str(plan))
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(str(self.root), json.loads(result.stdout)['project'])
        result = cli('apply', '--project', str(self.root), '--plan', str(plan), '--git-exclude', 'no', '--backup-root', str(self.backup))
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual('installed', json.loads(result.stdout)['status'])
        result = cli('verify', '--project', str(self.root))
        self.assertEqual(0, result.returncode, result.stderr)

    def test_existing_record_merge_preserves_narrative_on_repeat(self):
        self.write('docs/ai/PROJECT.md', b'# Existing game\nUser design\n')
        plan = h.inspect(self.root)
        self.assertEqual('conflict', plan['files']['docs/ai/PROJECT.md']['status'])
        content = (self.root/'docs/ai/PROJECT.md').read_bytes()+b'\n'+(self.package/'template/docs/ai/PROJECT.md').read_bytes()
        content = h.replace_block(content, 'facts', h.block_content('facts', plan['facts'], plan['version']))
        plan['files']['docs/ai/PROJECT.md'].update(status='resolved', content=h.encode(content))
        h.apply(self.root, plan, 'no', self.backup)
        self.install()
        self.assertIn(b'User design', (self.root/'docs/ai/PROJECT.md').read_bytes())


if __name__ == '__main__':
    unittest.main(verbosity=2)
