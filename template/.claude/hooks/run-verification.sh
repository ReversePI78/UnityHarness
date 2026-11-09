#!/usr/bin/env bash
# Claude Code 훅 입력을 공통 검증 훅(.codex/hooks/verification/launch.ps1)에 전달한다.
# Codex hooks.json과 같은 순서(CODEX_VERIFICATION_POWERSHELL -> PATH의 pwsh -> Codex 번들)로 PowerShell 7을 찾는다.
# 실행할 수 없으면 경고만 출력하고 도구 호출은 막지 않는다. 설정·설치는 변경하지 않는다.

root="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}"
launcher="$root/.codex/hooks/verification/launch.ps1"

pw="${CODEX_VERIFICATION_POWERSHELL:-}"
if [ -z "$pw" ]; then
  pw="$(command -v pwsh 2>/dev/null)"
fi
if [ -z "$pw" ] && [ -n "$USERPROFILE" ]; then
  pw="$USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell/pwsh.exe"
fi

if [ ! -f "$launcher" ] || [ -z "$pw" ] || { [ ! -f "$pw" ] && ! command -v "$pw" >/dev/null 2>&1; }; then
  printf '%s\n' '{"systemMessage":"Verification hook could not start: PowerShell 7 or .codex/hooks/verification/launch.ps1 was not found. No settings were changed."}'
  exit 0
fi

# --failure: Claude는 실패한 도구 호출을 PostToolUseFailure로 따로 보낸다(Codex는 PostToolUse로 보냄).
# launch.ps1이 고른 같은 Python으로 변환기를 실행해 PostToolUse 형식으로 바꾼 뒤 같은 launch.ps1에 넘긴다.
if [ "$1" = "--failure" ]; then
  py="$("$pw" -NoLogo -NoProfile -NonInteractive -File "$launcher" -PrintPython 2>/dev/null | tr -d '\r')"
  adapter="$root/.claude/hooks/post-tool-failure.py"
  if [ -z "$py" ] || [ ! -f "$adapter" ]; then
    printf '%s\n' '{"systemMessage":"Verification failure hook could not start: Python 3.12+ or .claude/hooks/post-tool-failure.py was not found. No settings were changed."}'
    exit 0
  fi
  exec "$py" -I "$adapter" "$pw" "$launcher"
fi

exec "$pw" -NoLogo -NoProfile -NonInteractive -File "$launcher"
