"""Claude Code의 PostToolUseFailure 입력을 공통 검증 훅의 PostToolUse 형식으로 바꿔 전달한다.

Codex는 실패한 도구 호출에도 PostToolUse를 보내지만, Claude는 실패를 PostToolUseFailure로 분리해 보낸다.
error 문자열(Bash는 'Exit code N' 다음에 명령 출력)을 tool_response.output에 담아 같은 launch.ps1로 넘기고,
응답의 hookEventName만 Claude 이벤트 이름으로 되돌린다. Codex 원본은 변경하지 않는다.

tool_response에 exit_code는 넣지 않는다. 성공한 Claude Bash 결과에도 종료 코드가 없으므로, 실패만 자동 인식되는
비대칭을 피하고 check.py 영수증(CODEX_VERIFICATION_RECEIPT)으로만 결과가 기록되게 한다.
실행 인수: <PowerShell 7 경로> <launch.ps1 경로>. 어떤 오류도 도구 호출을 막지 않고 경고만 출력한다.
"""
import json
import subprocess
import sys

CLAUDE_EVENT = 'PostToolUseFailure'


def emit(output):
    print(json.dumps(output, ensure_ascii=True), flush=True)


def main():
    if len(sys.argv) != 3:
        emit({'systemMessage': 'Claude 실패 훅 변환기: 인수가 올바르지 않아 기록을 건너뛰었습니다.'})
        return 0
    powershell, launcher = sys.argv[1], sys.argv[2]
    try:
        payload = json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))
        if not isinstance(payload, dict) or payload.get('hook_event_name') != CLAUDE_EVENT:
            emit({})
            return 0
        payload['hook_event_name'] = 'PostToolUse'
        payload['tool_response'] = {'output': str(payload.get('error') or '')}
        # Codex Windows 훅처럼 비ASCII를 \u 이스케이프로 넘겨 PowerShell 파이프의 인코딩 영향을 없앤다.
        result = subprocess.run(
            [powershell, '-NoLogo', '-NoProfile', '-NonInteractive', '-File', launcher],
            input=json.dumps(payload, ensure_ascii=True).encode('ascii'),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=25,
        )
        lines = [line for line in result.stdout.decode('utf-8', 'replace').splitlines() if line.strip()]
        output = json.loads(lines[-1]) if lines else {}
        if not isinstance(output, dict):
            output = {}
        specific = output.get('hookSpecificOutput')
        if isinstance(specific, dict):
            specific['hookEventName'] = CLAUDE_EVENT
        emit(output)
    except Exception as error:
        emit({'systemMessage': 'Claude 실패 훅 변환기 오류: ' + type(error).__name__ + '. 실패한 검사 결과를 직접 확인·보고하세요.'})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
