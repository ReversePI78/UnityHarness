"""Transactional project harness installation; Python 3.12+, standard library only."""
from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid

PACKAGE = Path(__file__).resolve().parents[1]
STATE = '.codex/harness-install.json'
SCHEMA = 1
RECORDS = {'docs/ai/PROJECT.md': 'facts', 'docs/ai/HANDOFF.md': 'status'}
CLAUDE_INPUTS = ('.agents/skills', '.codex/agents')
CLAUDE_OUTPUTS = ('.claude/skills', '.claude/agents')
CLAUDE_MANIFEST = '.claude/.sync-claude.json'
CLAUDE_SYNC = 'scripts/ai/sync-claude.ps1'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return base64.b64encode(data).decode('ascii')


def decode(data):
    return base64.b64decode(data, validate=True)


def read(path):
    return path.read_bytes() if path.is_file() else None


def digest(path):
    data = read(path)
    return sha(data) if data is not None else None


def safe(root, rel, *, directory=False):
    """Reject traversal, Windows aliases and symlinks/junctions before following them."""
    parts = PurePosixPath(rel).parts
    if not parts or str(PurePosixPath(rel)) != rel or any(
        p in {'.', '..'} or '\\' in p or ':' in p or p.endswith((' ', '.'))
        or re.match(r'^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)', p, re.I)
        for p in parts
    ) or PurePosixPath(rel).is_absolute():
        raise ValueError(f'Unsafe relative path: {rel}')
    path = root
    for part in parts:
        path = path / part
        if path.exists() or path.is_symlink():
            stat = path.lstat()
            if path.is_symlink() or getattr(stat, 'st_file_attributes', 0) & 0x400:
                raise ValueError(f'Linked path is not supported: {path}')
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'Path escapes project: {rel}')
    if path.exists() and not (path.is_dir() if directory else path.is_file()):
        raise ValueError(f'Expected a {"directory" if directory else "file"}: {path}')
    return path


def project_root(project):
    root = Path(project).resolve(strict=True)
    if not (root/'ProjectSettings/ProjectVersion.txt').is_file() or not (root/'Packages/manifest.json').is_file():
        raise ValueError('Specify the actual Unity root (ProjectSettings and Packages are required). '
                         'For a new game repository, create an empty Unity project there first (README: 새 게임 저장소에서 기획부터 시작할 때).')
    if root == PACKAGE or root.is_relative_to(PACKAGE):
        raise ValueError('The source package cannot be an installation target.')
    return root


def inventory():
    result = {}
    root = PACKAGE/'template'
    for path in sorted(root.rglob('*')):
        if '__pycache__' in path.parts or path.suffix == '.pyc':
            continue
        if path.is_file() or path.is_symlink():
            rel = path.relative_to(root).as_posix()
            safe(root, rel)
            result[rel] = path.read_bytes()
    if 'AGENTS.md' not in result or STATE in result:
        raise ValueError('Invalid source template.')
    return result


def source_id(files):
    return sha(json.dumps({p: sha(b) for p, b in files.items()}, sort_keys=True).encode())


def git_info(root):
    git = shutil.which('git')
    if not git:
        if any((p/'.git').exists() for p in [root, *root.parents]):
            raise ValueError('This project has Git metadata but the git executable is unavailable.')
        return None
    def query(*args):
        p = subprocess.run([git, '-C', str(root), *args], capture_output=True, text=True, encoding='utf-8')
        return p.stdout.strip() if p.returncode == 0 else None
    repo = query('rev-parse', '--show-toplevel')
    if not repo:
        if any((p/'.git').exists() for p in [root, *root.parents]):
            raise ValueError('Git metadata exists but the repository could not be inspected.')
        return None
    exclude = query('rev-parse', '--path-format=absolute', '--git-path', 'info/exclude')
    if not exclude:
        raise ValueError('Git exclude path could not be inspected.')
    path = Path(exclude)
    # The Git-provided path may be outside a linked worktree. Do not infer it from .git.
    for part in [path, *path.parents]:
        if part.exists() and (part.is_symlink() or getattr(part.lstat(), 'st_file_attributes', 0) & 0x400):
            raise ValueError(f'Linked Git exclude path is not supported: {path}')
    return {'repo': str(Path(repo).resolve()), 'exclude': str(path.resolve()), 'hash': digest(path)}


def facts(root):
    version = (root/'ProjectSettings/ProjectVersion.txt').read_text(encoding='utf-8-sig').strip()
    dependencies = json.loads((root/'Packages/manifest.json').read_text(encoding='utf-8-sig')).get('dependencies', {})
    folders = sorted(p.name for p in (root/'Assets').iterdir() if p.is_dir()) if (root/'Assets').is_dir() else []
    return {'root': str(root), 'version': version, 'direct_packages': dependencies, 'asset_folders': folders}


def block_content(kind, info, version):
    if kind == 'facts':
        lines = ['## 적용 시 확인한 기본 사실', f"- Unity 루트: `{info['root']}`", f"- 버전 파일: `{info['version'].replace(chr(10), '; ')}`",
                 '- Assets 주요 폴더: ' + (', '.join(info['asset_folders']) or '없음'), '- manifest의 직접 패키지 선언:']
        lines += [f'  - `{k}`: `{v}`' for k, v in sorted(info['direct_packages'].items())]
        lines += ['- 패키지 선언은 설치·컴파일·실행 성공의 근거가 아니다. 상세 설계와 사용처는 작업 시 확인한다.']
    else:
        lines = ['## 하네스 적용 상태', f'- 적용한 원본 버전: `{version}`', '- 기본 경로·버전·직접 패키지·주요 폴더를 확인했다.',
                 '- 파일 배치·구조 검사와 실제 훅 신뢰·새 세션 스킬/역할 로딩은 구분한다.', '- 게임 컴파일·실행은 이 적용 작업의 확인 대상이 아니다.']
    return '\n'.join(lines)


def replace_block(data, kind, body):
    start, end = f'<!-- harness:{kind}:start -->', f'<!-- harness:{kind}:end -->'
    text = data.decode('utf-8-sig')
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        return None
    pattern = re.escape(start) + r'.*?' + re.escape(end)
    return re.sub(pattern, lambda _: start+'\n'+body+'\n'+end, text, flags=re.S).encode('utf-8')


def merge_lines(base, local, incoming):
    """Merge only independent textual edits; semantic/overlapping changes go to Codex."""
    try:
        b, l, n = [x.decode('utf-8').splitlines(keepends=True) for x in (base, local, incoming)]
    except UnicodeDecodeError:
        return None
    def edits(other):
        return [(a, z, other[c:d]) for tag, a, z, c, d in difflib.SequenceMatcher(None, b, other, autojunk=False).get_opcodes() if tag != 'equal']
    le, ne = edits(l), edits(n)
    for a, z, value in le:
        for c, d, replacement in ne:
            if (a, z, value) == (c, d, replacement):
                continue
            if max(a, c) < min(z, d) or (a == z and c <= a <= d) or (c == d and a <= c <= z):
                return None
    combined = le + [e for e in ne if e not in le]
    result = b[:]
    for a, z, value in sorted(combined, key=lambda e: (e[0], e[1]), reverse=True):
        result[a:z] = value
    return ''.join(result).encode()


def syntax(rel, data):
    if rel.endswith('.toml'):
        tomllib.loads(data.decode('utf-8-sig'))
    elif rel.endswith('.json'):
        json.loads(data.decode('utf-8-sig'))


def claude_generated(rel):
    return rel == CLAUDE_MANIFEST or rel.startswith(tuple(folder+'/' for folder in CLAUDE_OUTPUTS))


def claude_snapshot(root):
    def fail(error):
        raise error

    files = {}
    for rel in ('AGENTS.md', CLAUDE_SYNC, CLAUDE_MANIFEST):
        data = read(safe(root, rel))
        if data is not None:
            files[rel] = data
    for folder in (*CLAUDE_INPUTS, *CLAUDE_OUTPUTS):
        start = safe(root, folder, directory=True)
        if not start.exists():
            continue
        for current, dirs, names in start.walk(on_error=fail):
            for name in dirs:
                safe(root, (current/name).relative_to(root).as_posix(), directory=True)
            for name in names:
                rel = (current/name).relative_to(root).as_posix()
                files[rel] = safe(root, rel).read_bytes()
    return files


def sync_claude(root, pwsh, *, check=False):
    command = [pwsh, '-NoProfile', '-File', str(safe(root, CLAUDE_SYNC))]
    if check:
        command.append('-Check')
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        reason = 'Claude 생성본 검사 실패' if check else 'Claude 생성본 준비 실패'
        raise ValueError(f'{reason}:\n{result.stdout}{result.stderr}')
    return result.stdout.strip()


def prepare_claude(snapshot, prepared, pwsh):
    # 병합 결과와 현 프로젝트의 생성 목록을 함께 복사해 덮어쓰기 충돌을 먼저 확인한다.
    staged = snapshot.copy()
    sources = tuple(folder+'/' for folder in CLAUDE_INPUTS)
    staged.update({rel: data for rel, data in prepared.items()
                   if rel in {'AGENTS.md', CLAUDE_SYNC} or rel.startswith(sources)})
    with tempfile.TemporaryDirectory(prefix='harness-claude-') as temporary:
        root = Path(temporary).resolve()
        for rel, data in staged.items():
            target = safe(root, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        sync_claude(root, pwsh)
        after = claude_snapshot(root)
    managed = set(json.loads(after[CLAUDE_MANIFEST])['files']) | {CLAUDE_MANIFEST}
    if any(not claude_generated(rel) or rel not in after for rel in managed):
        raise ValueError('Claude 생성 목록의 경로나 파일이 올바르지 않습니다.')
    changes = {rel: after.get(rel) for rel in snapshot.keys() | after.keys()
               if claude_generated(rel) and after.get(rel) != snapshot.get(rel)}
    return managed, changes


def repository_metadata():
    """Record a real source checkout; never export Git credentials into project state."""
    config = PACKAGE/'harness-repository.json'
    if not config.is_file() or not shutil.which('git'):
        return None
    def query(*args):
        result = subprocess.run(['git', '-C', str(PACKAGE), *args], capture_output=True)
        return result.stdout.decode('utf-8').strip() if result.returncode == 0 else None
    root = query('rev-parse', '--show-toplevel')
    if not root or Path(root).resolve() != PACKAGE.resolve():
        return None
    value = json.loads(config.read_text(encoding='utf-8'))
    repository = value['repository']
    if '://' in repository and ('@' in repository or '?' in repository or '#' in repository):
        raise ValueError('Source URL must not contain credentials or query parameters.')
    origin = query('remote', 'get-url', 'origin')
    branch = query('symbolic-ref', '--short', 'HEAD')
    if not origin or origin.rstrip('/').removesuffix('.git').casefold() != repository.rstrip('/').removesuffix('.git').casefold() or branch != value['branch']:
        raise ValueError('Source repository/branch differs from its connection configuration.')
    return {'schema': 1, 'repository': repository, 'branch': value['branch'],
            'commit': query('rev-parse', '--verify', 'HEAD'), 'dirty': bool(query('status', '--porcelain'))}


def inspect(project):
    root = project_root(project)
    files = inventory()
    version = (PACKAGE/'VERSION').read_text(encoding='utf-8').strip()
    state_path = safe(root, STATE)
    prior = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {'schema': SCHEMA, 'project': str(root), 'files': {}}
    if prior.get('schema') != SCHEMA or prior.get('project') != str(root):
        raise ValueError('Installation state belongs to another project or unsupported schema.')
    info = facts(root)
    entries = {}
    for rel, raw in files.items():
        current = read(safe(root, rel))
        desired = raw
        old = prior['files'].get(rel)
        if rel in RECORDS:
            desired = replace_block(raw, RECORDS[rel], block_content(RECORDS[rel], info, version))
            if desired is None:
                raise ValueError(f'Record template has no unique managed block: {rel}')
        status, candidate = 'conflict', None
        if claude_generated(rel):
            status = 'generate'
        elif current is None:
            status, candidate = 'create', desired
        elif rel in RECORDS:
            candidate = replace_block(current, RECORDS[rel], block_content(RECORDS[rel], info, version))
            if candidate is not None:
                status = 'unchanged' if candidate == current else 'update'
        elif rel == 'docs/ai/COMMANDS.md':
            status = 'preserve'
        elif current == desired:
            status = 'unchanged'
        elif old and decode(old['source']) == raw:
            status = 'preserve'
        elif old:
            candidate = merge_lines(decode(old['source']), current, desired)
            if candidate is not None:
                status = 'unchanged' if candidate == current else 'update'
        if candidate is not None:
            try:
                syntax(rel, candidate)
            except (ValueError, UnicodeError):
                status, candidate = 'conflict', None
        entries[rel] = {'expected': sha(current) if current is not None else None, 'source': encode(raw),
                        'status': status, 'content': encode(candidate) if candidate is not None else None}
    return {'schema': SCHEMA, 'project': str(root), 'source': str(PACKAGE), 'source_id': source_id(files),
            'version': version, 'repository': repository_metadata(), 'state_hash': digest(state_path), 'git': git_info(root), 'facts': info,
            'files': entries,
            'retained_removed': sorted(rel for rel in prior['files'].keys()-files.keys() if not claude_generated(rel))}


def load_plan(path):
    plan = json.loads(Path(path).read_text(encoding='utf-8'))
    if plan.get('schema') != SCHEMA:
        raise ValueError('Unsupported plan schema.')
    return plan


def resolve(plan_path, rel, content_file):
    plan = load_plan(plan_path)
    if rel not in plan['files'] or plan['files'][rel]['status'] != 'conflict':
        raise ValueError('Resolve only a conflicting file listed by inspect.')
    data = Path(content_file).read_bytes()
    syntax(rel, data)
    plan['files'][rel].update(status='resolved', content=encode(data))
    Path(plan_path).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')


def find_pwsh():
    explicit = os.environ.get('CODEX_HARNESS_POWERSHELL') or os.environ.get('CODEX_VERIFICATION_POWERSHELL')
    candidates = [explicit] if explicit else [shutil.which('pwsh'), str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell/pwsh.exe')]
    for item in candidates:
        if not item or not Path(item).is_file():
            continue
        p = subprocess.run([item, '-NoProfile', '-Command', 'if ($PSVersionTable.PSVersion.Major -ge 7) { exit 0 } else { exit 1 }'], capture_output=True)
        if p.returncode == 0:
            return item
    raise ValueError('PowerShell 7 is unavailable. Set CODEX_HARNESS_POWERSHELL; no installation was attempted.')


def verify(project, pwsh=None):
    root = Path(project).resolve()
    for rel in inventory():
        if claude_generated(rel):
            continue
        path = safe(root, rel)
        if not path.is_file():
            raise ValueError(f'Missing installed file: {rel}')
        syntax(rel, path.read_bytes())
    command = [pwsh or find_pwsh(), '-NoProfile', '-File', str(root/'scripts/ai/check-harness.ps1'), '-ProjectRoot', str(root)]
    p = subprocess.run(command, cwd=root, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode:
        raise ValueError('Structure check failed:\n'+p.stdout+p.stderr)
    return p.stdout.strip()


def exclude_bytes(original, project, git, paths, choice):
    identity = sha(str(project).casefold().encode())[:24]
    start, end = f'# BEGIN CodexHarness {identity}', f'# END CodexHarness {identity}'
    data = original or b''
    bom = b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b''
    data = data[len(bom):]
    text = data.decode('utf-8')
    if text.count(start) != text.count(end) or text.count(start) > 1:
        raise ValueError('Malformed or duplicate installer exclude block.')
    pattern = re.compile(rb'(?m)^'+re.escape(start.encode())+rb'\r?\n.*?^'+re.escape(end.encode())+rb'(?:\r?\n|$)', re.S)
    if start in text and not pattern.search(data):
        raise ValueError('Malformed installer exclude block.')
    rest = pattern.sub(b'', data)
    if choice == 'no':
        return bom+rest if original is not None else None
    repo = Path(git['repo'])
    lines = []
    for rel in sorted(paths):
        posix = (project/rel).relative_to(repo).as_posix()
        escaped = ''.join('\\'+c if c in '\\*?[]!' else c for c in posix)
        if escaped.endswith(' '):
            escaped = escaped[:-1]+'\\ '
        lines.append('/'+escaped)
    return bom+(start+'\n'+'\n'.join(lines)+'\n'+end+'\n').encode()+rest


def atomic_write(path, data, created):
    missing = []
    parent = path.parent
    while not parent.exists():
        missing.append(parent)
        parent = parent.parent
    for directory in reversed(missing):
        directory.mkdir()
        created.append(directory)
    handle, temp = tempfile.mkstemp(prefix='.harness-', dir=path.parent)
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(data)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def git_report(root, git, paths):
    if not git:
        return {'repository': None, 'tracked': [], 'ignored': [], 'note': 'Git repository absent; no initialization or exclude editing.'}
    rels = [(root/p).relative_to(Path(git['repo'])).as_posix() for p in sorted(paths)]
    command = [shutil.which('git'), '-C', git['repo']]
    tracked = subprocess.run([*command, 'ls-files', '-z', '--', *rels], capture_output=True, check=True).stdout.decode('utf-8').split('\0')
    ignored = subprocess.run([*command, 'check-ignore', '-z', '--stdin'], input=('\0'.join(rels)+'\0').encode(), capture_output=True)
    if ignored.returncode not in (0, 1):
        raise ValueError('Git ignore status could not be checked.')
    return {'repository': git['repo'], 'tracked': [p for p in tracked if p], 'ignored': [p for p in ignored.stdout.decode('utf-8').split('\0') if p]}


def apply(project, plan, choice, backup_root=None):
    root = project_root(project)
    files = inventory()
    if plan.get('project') != str(root) or plan.get('source') != str(PACKAGE) or plan.get('source_id') != source_id(files) or plan.get('version') != (PACKAGE/'VERSION').read_text().strip():
        raise ValueError('Project/source/version changed; run inspect again.')
    if set(plan['files']) != set(files):
        raise ValueError('Plan inventory changed; run inspect again.')
    for rel, entry in plan['files'].items():
        if decode(entry['source']) != files[rel] or digest(safe(root, rel)) != entry['expected']:
            raise ValueError(f'File/source changed; inspect again: {rel}')
        if entry['status'] == 'generate' and claude_generated(rel):
            continue
        if claude_generated(rel) or entry['status'] not in {'create', 'update', 'resolved', 'unchanged', 'preserve'}:
            raise ValueError(f'Unresolved conflict: {rel}')
        if entry['status'] in {'create', 'update', 'resolved'} and entry['content'] is None:
            raise ValueError(f'No prepared content: {rel}')
    state_path = safe(root, STATE)
    if digest(state_path) != plan['state_hash'] or git_info(root) != plan['git'] or facts(root) != plan['facts'] or repository_metadata() != plan.get('repository'):
        raise ValueError('State/Git/project facts changed; inspect again.')
    pwsh = find_pwsh()  # Required verification runtime is checked before any mutation.
    git = plan['git']
    prior = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {'files': {}}
    prepared = {rel: decode(entry['content']) for rel, entry in plan['files'].items()
                if entry['status'] in {'create', 'update', 'resolved'}}
    claude_before = claude_snapshot(root)
    generated, claude_changes = prepare_claude(claude_before, prepared, pwsh)
    managed = {rel for rel in files.keys() | prior['files'].keys() if not claude_generated(rel)} | generated | {STATE}
    for rel in managed:
        safe(root, rel)
    changes = [(safe(root, rel), data) for rel, data in prepared.items()
               if plan['files'][rel]['expected'] != sha(data)]
    changes.extend((safe(root, rel), data) for rel, data in sorted(claude_changes.items()))
    exclude_path = Path(git['exclude']) if git else None
    if git:
        desired = exclude_bytes(read(exclude_path), root, git, managed, choice)
        if desired is not None and desired != read(exclude_path):
            changes.append((exclude_path, desired))
    base = Path(backup_root) if backup_root else Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.local/share')/'CodexHarness/backups'
    base = base.resolve()
    if base.is_relative_to(root) or base.is_relative_to(PACKAGE):
        raise ValueError('Backups must be outside both project and source package.')
    project_backup = base/sha(str(root).casefold().encode())[:24]
    project_backup.mkdir(parents=True, exist_ok=True)
    lock_path = project_backup/'apply.lock'
    lock = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    backup = project_backup/uuid.uuid4().hex
    journal, written, created = [], [], []
    try:
        backup.mkdir()
        before = [(p, read(p), b) for p, b in changes]+[(state_path, read(state_path), None)]
        for index, (p, original, desired) in enumerate(before):
            if original is not None:
                (backup/f'{index}.before').write_bytes(original)
            journal.append({'path': str(p), 'before': sha(original) if original is not None else None,
                            'backup_file': f'{index}.before' if original is not None else None})
        (backup/'journal.json').write_text(json.dumps({'project': str(root), 'files': journal}, ensure_ascii=False, indent=2), encoding='utf-8')
        # Recheck all planned files and Git immediately before writing, after backup.
        for rel, entry in plan['files'].items():
            if digest(safe(root, rel)) != entry['expected']:
                raise ValueError(f'Concurrent change: {rel}')
        if claude_snapshot(root) != claude_before:
            raise ValueError('동기화 준비 후 공통 원본 또는 Claude 생성본이 변경됐습니다. 다시 inspect 하세요.')
        if digest(state_path) != plan['state_hash'] or git_info(root) != git:
            raise ValueError('Concurrent state/Git change.')
        for p, original, desired in before[:-1]:
            if digest(p) != (sha(original) if original is not None else None):
                raise ValueError(f'Concurrent change: {p}')
            written.append((p, original, desired))
            if desired is None:
                p.unlink()
            else:
                atomic_write(p, desired, created)
        validation = '\n'.join((verify(root, pwsh), sync_claude(root, pwsh, check=True)))
        reporting = git_report(root, git, managed)
        records = {rel: entry for rel, entry in prior['files'].items() if not claude_generated(rel)}
        for rel in sorted({rel for rel in files if not claude_generated(rel)} | generated):
            current = read(safe(root, rel))
            records[rel] = {'source': encode(files.get(rel, current)), 'installed': encode(current),
                            'installed_hash': sha(current)}
        state = {'schema': SCHEMA, 'project': str(root), 'version': plan['version'], 'git_exclude': choice,
                 'source': str(PACKAGE), 'repository': plan.get('repository'),
                 'source_commit': (plan.get('repository') or {}).get('commit'), 'backup': str(backup), 'files': records}
        encoded = json.dumps(state, ensure_ascii=False, indent=2).encode()
        written.append((state_path, before[-1][1], encoded))
        atomic_write(state_path, encoded, created)
        return {'status': 'installed', 'version': plan['version'], 'changed': [str(p) for p, _, _ in written],
                'backup': str(backup), 'validation': validation, 'git': reporting,
                'retained_removed': plan['retained_removed'], 'runtime': 'Hook trust and new-session skill/role loading remain separate checks.'}
    except BaseException as error:
        pending = []
        for p, original, desired in reversed(written):
            current = read(p)
            if current == original:
                continue
            if current != desired:
                pending.append(str(p))
                continue
            try:
                if original is None:
                    p.unlink()
                else:
                    atomic_write(p, original, [])
            except OSError:
                pending.append(str(p))
        for directory in reversed(created):
            try:
                directory.rmdir()  # Empty directories only, never recursive deletion.
            except OSError:
                pass
        raise RuntimeError(f'{error}; rollback_pending={pending}; backup={backup}') from error
    finally:
        os.close(lock)
        lock_path.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    pre = commands.add_parser('inspect', help='Read-only target inspection; write a plan outside the project.')
    pre.add_argument('--project', required=True)
    pre.add_argument('--plan', required=True)
    res = commands.add_parser('resolve', help='Codex supplies a reviewed merge for a conflicting file.')
    res.add_argument('--plan', required=True)
    res.add_argument('--file', required=True)
    res.add_argument('--content-file', required=True)
    install = commands.add_parser('apply', help='Apply a prepared plan only after the human Git choice.')
    install.add_argument('--project', required=True)
    install.add_argument('--plan', required=True)
    install.add_argument('--git-exclude', required=True, choices=['yes', 'no'])
    install.add_argument('--backup-root', help='Optional installed backup location outside project and source.')
    check = commands.add_parser('verify')
    check.add_argument('--project', required=True)
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        raise ValueError('Python 3.12+ is required.')
    if args.command == 'inspect':
        plan = inspect(args.project)
        output = Path(args.plan).resolve()
        if output.is_relative_to(Path(plan['project'])) or output.is_relative_to(PACKAGE):
            raise ValueError('The inspection plan must be outside the project and source package.')
        output.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'plan': str(output), 'project': plan['project'], 'version': plan['version'], 'git': plan['git'],
                          'files': {p: e['status'] for p, e in plan['files'].items()}, 'retained_removed': plan['retained_removed']}, ensure_ascii=False, indent=2))
    elif args.command == 'resolve':
        resolve(args.plan, args.file, args.content_file)
        print('Prepared merge recorded; project files unchanged.')
    elif args.command == 'apply':
        print(json.dumps(apply(args.project, load_plan(args.plan), args.git_exclude, args.backup_root), ensure_ascii=False, indent=2))
    else:
        root = Path(args.project).resolve()
        pwsh = find_pwsh()
        print(verify(root, pwsh))
        print(sync_claude(root, pwsh, check=True))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
