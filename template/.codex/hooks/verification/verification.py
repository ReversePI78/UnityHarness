"""Personal Codex hooks. Standard library only; never execute project checks automatically."""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid

STORE = Path(os.environ.get('CODEX_VERIFICATION_STATE', str(Path(tempfile.gettempdir()) / 'CodexVerificationHooks-v1')))
SKIP = {'.git', 'Library', 'Temp', 'Logs', 'obj', 'bin', 'node_modules', '.venv', 'venv', '__pycache__', '.cache'}
LIMIT = 30000
CODE = {'.cs', '.py', '.js', '.jsx', '.ts', '.tsx', '.cpp', '.c', '.h', '.hpp', '.rs', '.go', '.java', '.kt', '.swift', '.sh', '.ps1', '.cmd', '.bat', '.shader', '.hlsl', '.cginc'}
UNITY = {'.unity', '.prefab', '.asset', '.mat', '.controller', '.anim', '.meta', '.uxml', '.uss'}
STRUCTURE = {'.md', '.txt', '.json', '.toml', '.yaml', '.yml', '.xml', '.ini', '.cfg', '.asmdef', '.asmref', '.props', '.csproj', '.sln'}
GUIDE = str(Path(__file__).resolve().with_name('README.md'))

KIND_CATEGORY = {'structure': 'structure', 'design': 'design', 'review': 'review', 'compile': 'code', 'test': 'code', 'unity': 'unity', 'diff': 'diff'}

def norm(value):
    return os.path.normcase(os.path.abspath(value))

def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def session_state_path(root, session, turn):
    session_key = root + '\n' + session
    session_file = STORE / 'sessions' / (digest(session_key) + '.json')
    if not turn:
        return session_file
    # 기존 설치에서 진행 중인 같은 턴은 파일과 부모 토큰을 그대로 사용한다.
    try:
        if json.loads(session_file.read_text(encoding='utf-8')).get('turn') == turn:
            return session_file
    except (OSError, ValueError, AttributeError):
        pass
    return STORE / 'sessions' / (digest(session_key + '\n' + turn) + '.json')

def file_hash(path):
    try:
        with open(path, 'rb') as stream:
            h = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(chunk)
        return h.hexdigest()
    except FileNotFoundError:
        return 'missing'

def category(path):
    # 기획 문서(docs/design 아래)는 하네스 구조 검사가 아니라 기획 형식 검사로 확인한다.
    parts = [part.lower() for part in Path(path).parts]
    if any(parts[i:i + 2] == ['docs', 'design'] for i in range(len(parts) - 2)):
        return 'design'
    suffix = Path(path).suffix.lower()
    if suffix in CODE:
        return 'code'
    if suffix in UNITY:
        return 'unity'
    if suffix in STRUCTURE or Path(path).name.lower() in {'dockerfile', 'makefile'}:
        return 'structure'
    return 'review'

def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        staging.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        os.replace(staging, path)
    finally:
        staging.unlink(missing_ok=True)

@contextlib.contextmanager
def lock(path):
    """OS-backed lock releases on process death; supports concurrent tool callbacks."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a+b') as stream:
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b'0')
            stream.flush()
        start = time.monotonic()
        while True:
            try:
                stream.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() - start > 4:
                    raise TimeoutError('verification state lock timeout')
                time.sleep(.025)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

def scan(root, explicit=()):
    """Metadata scan includes ignored files; no dependency on Git/Unity root layout."""
    result = {}
    issues = []
    started = time.monotonic()
    def add(path, content=False):
        key = norm(path)
        try:
            info = os.stat(key)
            if not os.path.isfile(key):
                return
            result[key] = [info.st_mtime_ns, info.st_size, file_hash(key) if content else None]
        except FileNotFoundError:
            if content:
                result[key] = [0, 0, 'missing']
        except OSError:
            issues.append('읽을 수 없는 파일: ' + key)
    def walk_error(error):
        issues.append('읽을 수 없는 폴더: ' + str(error.filename))
    for folder, dirs, files in os.walk(root, onerror=walk_error, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not os.path.islink(os.path.join(folder, d)) and not Path(folder, d).is_junction())
        for name in sorted(files):
            if len(result) >= LIMIT or time.monotonic() - started > 2:
                issues.append('파일 탐색 한도 초과: 명시적 수정 경로 외에는 변경 누락 가능')
                dirs[:] = []
                break
            if not os.path.islink(os.path.join(folder, name)):
                add(os.path.join(folder, name))
        if issues and ('한도' in issues[-1]):
            break
    for path in explicit:
        add(path, True)
    return result, sorted(set(issues))[:5]

def tool_input(payload):
    value = payload.get('tool_input', {})
    if isinstance(value, dict):
        return value
    return {'command': value if isinstance(value, str) else ''}

def explicit_paths(payload):
    args = tool_input(payload)
    root = norm(args.get('workdir') or args.get('cwd') or payload['cwd'])
    paths = []
    command = args.get('command', args.get('cmd', ''))
    if isinstance(command, str) and ('*** Begin Patch' in command):
        paths.extend(re.findall(r'^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$', command, re.M))
    for key in ('path', 'file_path', 'filePath', 'filename'):
        if isinstance(args.get(key), str):
            paths.append(args[key])
    return [norm(p if os.path.isabs(p) else os.path.join(root, p.strip())) for p in paths]

def fingerprints(state, cat=None):
    return {p: file_hash(p) for p in sorted(state['changed']) if cat is None or category(p) == cat}

def refresh(state, snapshot, issues):
    previous = state['snapshot']
    # Partial scans must not turn unseen files into apparent deletions.
    candidates = set(snapshot) | (set(previous) if not issues else set())
    changed = []
    for path in candidates:
        old, new = previous.get(path), snapshot.get(path)
        if old != new:
            # Adding explicit content hashes to an unchanged metadata entry is not a write.
            if old and new and old[:2] == new[:2] and (old[2] is None or new[2] is None):
                continue
            changed.append(path)
    state['changed'] = sorted(set(state['changed']) | set(changed))
    state['snapshot'] = {**previous, **snapshot} if issues else snapshot
    # 한 번 놓친 범위는 뒤의 전체 탐색만으로 검사 전 상태를 복원할 수 없다.
    state['issues'] = sorted(set(state['issues']) | set(issues))[:5]
    return changed

def response_text(response):
    return response if isinstance(response, str) else json.dumps(response, ensure_ascii=False)

def exit_code(response):
    if isinstance(response, dict):
        value = response.get('exit_code')
        if isinstance(value, int):
            return value
        # Local function output can be nested in a text content block.
        for block in response.get('content', []):
            if isinstance(block, dict) and isinstance(block.get('text'), str):
                found = exit_code(block['text'])
                if found is not None:
                    return found
    if isinstance(response, str):
        try:
            parsed = json.loads(response)
            if isinstance(parsed, dict):
                return exit_code(parsed)
        except ValueError:
            pass
        match = re.search(r'(?:Process exited with code|Exit code:)\s*(-?\d+)', response)
        if match:
            return int(match.group(1))
    return None

def auto_kind(command):
    """Only narrowly recognizable standalone checks; no echo/batch false passes."""
    command = command.strip()
    if any(token in command for token in ('\n', ';', '&&', '||', '|', '>', '`', '$(')):
        return None
    if re.search(r'(?:^|\s)(?:--help|-h|--version|--collect-only|--list-tests|--no-run|--list)(?:\s|$)', command, re.I):
        return None
    def pwsh_script(name):
        name = re.escape(name)
        return r'^(?:&\s+)?(?:"[^"]*pwsh(?:\.exe)?"|\x27[^\x27]*pwsh(?:\.exe)?\x27|pwsh(?:\.exe)?)\s+-NoProfile\s+-File\s+(?:"[^"]*' + name + r'"|\x27[^\x27]*' + name + r'\x27|\S*' + name + r')\s*$'
    patterns = (
        ('diff', r'^git(?:\s+-C\s+(?:"[^"]+"|\S+))?\s+diff\s+--check\s*$'),
        ('compile', r'^dotnet\s+build(?:\s+[^;&|<>]+)?$'),
        ('test', r'^(?:dotnet\s+test|pytest|python(?:3)?\s+-m\s+(?:pytest|unittest)|cargo\s+test|go\s+test|npm\s+test)(?:\s+[^;&|<>]+)?$'),
        ('compile', r'^cargo\s+check(?:\s+[^;&|<>]+)?$'),
        ('structure', pwsh_script('check-harness.ps1')),
        ('design', pwsh_script('check-design.ps1')),
    )
    return next((kind for kind, pattern in patterns if re.fullmatch(pattern, command, re.I)), None)

def record_check(state, kind, outcome, files, label, started, finished, receipt=None):
    results = state.setdefault('check_results', {})
    previous = results.get(kind)
    if previous and (previous['started'], previous['finished']) > (started, finished):
        return False
    record = {'kind': kind, 'outcome': outcome, 'files': files, 'label': label[:300], 'started': started, 'finished': finished}
    if receipt:
        record['receipt'] = receipt
    results[kind] = record
    state['checks'][KIND_CATEGORY[kind]] = record.copy()
    return True

def hook(payload):
    event = payload.get('hook_event_name')
    if event not in {'PreToolUse', 'PostToolUse', 'Stop'}:
        return {}
    root = norm(payload.get('cwd') or os.getcwd())
    session = payload.get('session_id')
    if not session:
        return {'systemMessage': '검증 훅: session_id가 없어 상태 기록을 건너뛰었습니다.'}
    turn = payload.get('turn_id') or ''
    state_path = session_state_path(root, session, turn)
    with lock(state_path.with_suffix('.lock')):
        state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else None
        if state and state['closed'] and event == 'Stop':
            return {}
        fresh = not state or state['closed']
        if fresh and event != 'PreToolUse':
            # A missing pre baseline cannot distinguish pre-existing user work.
            return {'systemMessage': '검증 훅: 수정 전 기준점이 없어 이번 호출의 변경을 자동 판정하지 않았습니다.'} if event == 'PostToolUse' else {}
        paths = explicit_paths(payload) if event != 'Stop' else []
        tracked = list(set(paths) | set(state['changed'] if state and not fresh else []))
        snapshot, issues = scan(root, tracked)
        if fresh:
            state = {'root': root, 'run_id': uuid.uuid4().hex, 'turn': turn, 'snapshot': snapshot, 'changed': [], 'checks': {}, 'pending': {}, 'continued': False, 'closed': False, 'issues': issues}
        else:
            # Pre callbacks also catch changes made between tools by another process.
            refresh(state, snapshot, issues)
        output = {}
        if event == 'PreToolUse':
            args = tool_input(payload)
            check_cwd = norm(args.get('workdir') or args.get('cwd') or root)
            state['pending'][payload.get('tool_use_id', 'latest')] = {'files': fingerprints(state), 'started': time.time(), 'cwd': check_cwd}
            if fresh:
                token = state_path.stem + ':' + state['run_id']
                output = {'hookSpecificOutput': {'hookEventName': event, 'additionalContext': '개인 검증 훅이 변경 추적을 시작했습니다. 부모 검증 토큰: ' + token + '. 위임 검사에는 check.py --parent-token <이 토큰> --kind <종류> -- <실제 명령>을 전달하고 완료 후 verification.py import-check --parent-token <토큰> --receipt <영수증 ID>로 승계하세요. 일반 검증은 check.py --kind structure|design|compile|test|unity|review -- <실제 명령>으로 기록합니다. 사용 안내: ' + GUIDE + '. 훅은 검사를 자동 실행하지 않습니다.'}}
        elif event == 'PostToolUse':
            pending = state['pending'].pop(payload.get('tool_use_id', 'latest'), None)
            response = payload.get('tool_response')
            command = str(tool_input(payload).get('command', tool_input(payload).get('cmd', '')))
            kind = auto_kind(command) if payload.get('tool_name') in {'Bash', 'exec_command'} else None
            outcome, label = None, ''
            if kind and pending and exit_code(response) is not None:
                outcome = 'pass' if exit_code(response) == 0 else 'fail'
                label = 'completed ' + kind + ' command'
            # Runner receipts are local execution records, not model-written "pass" text.
            for receipt_id in re.findall(r'CODEX_VERIFICATION_RECEIPT=([a-f0-9]{32})', response_text(response)):
                receipt_path = STORE / 'receipts' / (receipt_id + '.json')
                if not receipt_path.exists() or not pending:
                    continue
                receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
                if not receipt.get('parent_token') and receipt['cwd'] == pending['cwd'] and pending['started'] <= receipt['started'] <= time.time():
                    kind, outcome, label = receipt['kind'], receipt['outcome'], receipt['label']
                    break
            if kind and outcome and pending:
                cat = KIND_CATEGORY[kind]
                now = fingerprints(state, cat if cat != 'diff' else None)
                before = {p: h for p, h in pending['files'].items() if cat == 'diff' or category(p) == cat}
                # If a check generates or changes relevant files, its previous state isn't verified.
                stable = before == now
                result = outcome if stable else 'stale'
                recorded = record_check(state, kind, result, now if stable else before, label, pending['started'], time.time())
                output = {'hookSpecificOutput': {'hookEventName': event, 'additionalContext': f'검증 기록: {kind} / {result if recorded else "older result ignored"}. 검사 실행 중 관련 파일이 달라지면 통과 기록은 무효입니다.'}}
        else:
            files = fingerprints(state)
            missing = []
            for cat in sorted({category(p) for p in files}):
                needed = {p: h for p, h in files.items() if category(p) == cat}
                check = state['checks'].get(cat, {})
                if check.get('outcome') != 'pass' or check.get('files') != needed:
                    missing.append(cat + ':' + check.get('outcome', 'missing'))
                for kind, result in state.get('check_results', {}).items():
                    if KIND_CATEGORY[kind] == cat and result['files'] == needed and result['outcome'] != 'pass':
                        note = cat + ':' + kind + ':' + result['outcome']
                        if note not in missing:
                            missing.append(note)
            if state['issues']:
                missing.append('tracking:partial')
            if files and missing and not payload.get('stop_hook_active', False) and not state['continued']:
                state['continued'] = True
                paths_note = ', '.join(Path(p).name for p in files)[:600]
                output = {'decision': 'block', 'reason': '개인 검증 훅: 최종 변경본의 검증 근거를 보완하세요 (' + ', '.join(missing) + '). 변경: ' + paths_note + '. 기존 프로젝트 절차에 맞는 필요한 검사만 실행하세요. 검증 기록 방법은 ' + GUIDE + '를 참고하세요. 실제 Unity/MCP 결과를 얻었다면 그 근거를 보고하고, 도구·환경 부족 또는 범위상 실행할 수 없으면 이유와 미검증 범위를 최종 답변에 명시하세요. 통과를 만들어 쓰거나 설치·설정 변경으로 확대하지 마세요. 이 훅은 한 번만 보완을 요청합니다.'}
            else:
                state['closed'] = True
                state['continued'] = False
                state['pending'] = {}
                state['snapshot'] = {}
                if missing:
                    output = {'systemMessage': '개인 검증 훅: 남은 검증 상태 ' + ', '.join(missing) + '. 실제 검증 결과와 실패·불가·미검증 범위를 최종 답변에 명시하세요. 추가 자동 재시도는 없습니다.'}
                    if state['issues']:
                        output['systemMessage'] += ' 파일 탐색이 불완전해 감지하지 못한 변경이 있을 수 있습니다. 작업 범위와 실제 변경을 직접 확인하세요.'
        atomic_json(state_path, state)
        return output

def parent_path(token):
    if not re.fullmatch(r'[a-f0-9]{64}:[a-f0-9]{32}', token):
        raise ValueError('invalid parent token')
    return STORE / 'sessions' / (token.split(':')[0] + '.json')

def read_parent(path, token):
    state = json.loads(path.read_text(encoding='utf-8'))
    if state.get('closed') or state.get('run_id') != token.split(':')[1]:
        raise ValueError('parent task has ended or changed')
    if state.get('root') != norm(os.getcwd()):
        raise ValueError('run from the exact parent project cwd')
    snapshot, issues = scan(state['root'], state['changed'])
    refresh(state, snapshot, issues)
    atomic_json(path, state)
    if state['issues']:
        raise ValueError('parent file tracking is incomplete')
    return state

def parent_fingerprints(token, kind):
    path = parent_path(token)
    with lock(path.with_suffix('.lock')):
        state = read_parent(path, token)
        cat = KIND_CATEGORY[kind]
        return fingerprints(state, None if cat == 'diff' else cat)

def import_check(argv):
    parser = argparse.ArgumentParser(description='Import a completed delegated check into its still-active parent task.')
    parser.add_argument('--parent-token', required=True)
    parser.add_argument('--receipt', required=True)
    args = parser.parse_args(argv)
    try:
        path = parent_path(args.parent_token)
        if not re.fullmatch(r'[a-f0-9]{32}', args.receipt):
            raise ValueError('invalid receipt ID')
        receipt = json.loads((STORE / 'receipts' / (args.receipt + '.json')).read_text(encoding='utf-8'))
        if receipt.get('parent_token') != args.parent_token or receipt.get('cwd') != norm(os.getcwd()):
            raise ValueError('receipt belongs to another project or task')
        kind = receipt['kind']
        if kind not in KIND_CATEGORY or receipt.get('outcome') not in {'pass', 'fail', 'unavailable'}:
            raise ValueError('unsupported check result')
        if not isinstance(receipt.get('finished'), (int, float)) or not receipt['started'] <= receipt['finished'] <= time.time():
            raise ValueError('check has not completed')
        if receipt['outcome'] == 'pass' and receipt.get('exit_code') != 0:
            raise ValueError('successful process exit is missing')
        with lock(path.with_suffix('.lock')):
            state = read_parent(path, args.parent_token)
            cat = KIND_CATEGORY[kind]
            now = fingerprints(state, None if cat == 'diff' else cat)
            if not now or receipt.get('before') != receipt.get('after') or receipt.get('after') != now:
                raise ValueError('check scope or final file hashes changed')
            if not record_check(state, kind, receipt['outcome'], now, receipt['label'], receipt['started'], receipt['finished'], args.receipt):
                raise ValueError('a newer result for this check kind is already recorded')
            atomic_json(path, state)
        print('Imported delegated check: ' + kind + ' / ' + receipt['outcome'])
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print('Delegated check rejected: ' + str(error), file=sys.stderr)
        return 2

def run_check(argv):
    parser = argparse.ArgumentParser(description='Execute an explicitly chosen check and emit an execution receipt.')
    parser.add_argument('--kind', required=True, choices=KIND_CATEGORY)
    parser.add_argument('--label', default='')
    parser.add_argument('--unavailable', metavar='REASON')
    parser.add_argument('--parent-token', help='Exact token emitted by the parent PreToolUse hook; execute from the parent cwd.')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if args.unavailable and command:
        parser.error('--unavailable does not execute a command')
    if not command and not args.unavailable:
        parser.error('provide -- <command> or --unavailable <reason>')
    receipt = {'kind': args.kind, 'started': time.time(), 'cwd': norm(os.getcwd()), 'label': args.label or (Path(command[0]).name if command else args.unavailable)}
    if args.parent_token:
        try:
            receipt['before'] = parent_fingerprints(args.parent_token, args.kind)
        except (OSError, ValueError, KeyError) as error:
            print('Delegated check rejected before execution: ' + str(error), file=sys.stderr)
            return 2
        receipt['parent_token'] = args.parent_token
    try:
        code = subprocess.call(command) if command else 0
        receipt['outcome'] = 'unavailable' if args.unavailable else ('pass' if code == 0 else 'fail')
    except OSError as error:
        code = 127
        receipt['outcome'] = 'unavailable'
        receipt['label'] = str(error)
        print(str(error), file=sys.stderr)
    receipt['exit_code'] = code
    receipt['finished'] = time.time()
    if args.parent_token:
        try:
            receipt['after'] = parent_fingerprints(args.parent_token, args.kind)
        except (OSError, ValueError, KeyError) as error:
            receipt['after'] = None
            receipt['tracking_error'] = str(error)[:300]
    receipt_id = uuid.uuid4().hex
    atomic_json(STORE / 'receipts' / (receipt_id + '.json'), receipt)
    print('\nCODEX_VERIFICATION_RECEIPT=' + receipt_id, flush=True)
    return code

def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'check':
        return run_check(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'import-check':
        return import_check(sys.argv[2:])
    sys.stdin.reconfigure(encoding='utf-8')
    try:
        payload = json.loads(sys.stdin.read())
        output = hook(payload)
    except Exception as error:
        # Bookkeeping failures cannot block unrelated tools or loop a Stop continuation.
        output = {'systemMessage': '개인 검증 훅 기록 실패: ' + type(error).__name__ + '. 실제 검사 결과를 직접 확인·보고하세요.'}
    print(json.dumps(output, ensure_ascii=True), flush=True)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
