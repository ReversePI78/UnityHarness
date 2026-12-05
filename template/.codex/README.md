# 복사 가능한 Unity 로컬 하네스

이 배포는 Claude Code용 `CLAUDE.md`·`.claude/`도 함께 제공한다. [Claude 대응 안내](../CLAUDE.md)를 따르며 공통 스킬·역할을 수정한 뒤 `scripts/ai/sync-claude.ps1`로 생성본을 갱신한다. MCP 등록·인증은 별도 PC 설정이다.

이 `.codex/` 폴더에 공통 지침·두 검증 기능·Unity 보조 역할 네 개·원본 하네스 리뷰어 한 개을 보관하고, Unity 맥락 스킬은 같은 하네스 루트의 `.agents/skills/unity-project-context/`에 둔다. 게임 구현·특정 프로젝트의 컨벤션·담당 영역·라이브러리 스택은 이 폴더의 공통 정책으로 고정하지 않는다.

## 구성

- [공통 AGENTS.md](AGENTS.md): 도구·문서·기존 설계 확인과 프로젝트별 개인 기록 절차를 연결한다. config의 지침에서 명시적으로 읽으며 파일 이름만으로 자동 주입을 가정하지 않는다.
- [unity-project-context 스킬](../.agents/skills/unity-project-context/SKILL.md): Codex의 프로젝트 스킬 발견 위치에 둔 공통 절차이다. 프로젝트별 CONTEXT 데이터는 이 복사 묶음에 포함하지 않는다.

- [config.toml](config.toml): 메인에게 운영 안내를 읽고 조건에 따라 위임하도록 요청한다. 에이전트 활성화·동시 자식 상한 2를 설정하고 모델/추론은 상속한다.
- [hooks.json](hooks.json): PreToolUse/PostToolUse 변경·검증 기록과 Stop의 한 번 보완 요청을 등록한다.
- [훅 안내](hooks/verification/README.md): Python 실행 환경, 실제 검사와 부모 영수증 승계 절차·한계.
- [역할 안내](agents/README.md): 네 TOML 역할의 호출 조건·읽기 전용/검증 경계·공통 반환 형식.

## 함께 복사되는 작업 정책

[공통 지침](AGENTS.md)의 짧은 실행 조건과 [맥락 스킬](../.agents/skills/unity-project-context/SKILL.md)의 관련 절에 다음 정책을 둔다.

- Unity 기능 구현 전 실제 Plan 모드를 확인하고 필요하면 한 번 선택을 묻는다. 요구사항·중요한 선택·완료 조건을 먼저 구체화하며, 이미 합의한 실행과 문서/하네스 정비에서는 같은 질문을 반복하지 않는다.
- 라이브러리의 관련 제공 기능/공식 패턴을 기존 설계·설치 버전과 비교해 충분히 활용하고 필요한 생명주기/정리/오류/성능 조건을 확인한다.
- 코드와 기존 객체의 필수 연결·확정된 값을 기본 범위로 삼는다. 프리팹 구성·씬 배치·다른 자산 생성/편집은 명시 요청 또는 구체적으로 승인한 계획에 포함됐을 때 수행하고 수동 설정이 남으면 구체적으로 안내한다.

이 정책은 조작 방법과 무관하게 에이전트의 작업 판단에 적용된다. 도구 차단이나 모드 자동 전환 기능은 아니다. 현재 프로젝트 지침과 사용자 요청을 함께 확인하며 충돌하면 작업 전에 알린다. 공통 정책은 이 복사 묶음에 포함하지만 프로젝트별 계획 기록·컨벤션·구현 사실·라이브러리 버전/사용처 데이터는 대상 프로젝트의 자료를 사용한다.

## 다른 프로젝트에서 사용

1. 대상 Unity 루트를 실제 `ProjectSettings/ProjectVersion.txt`와 `Packages/manifest.json`으로 확인한다. Git 루트와 같다고 추정하지 않는다.
2. 이 `.codex/` 폴더와 `.agents/skills/unity-project-context/`를 대상 Unity 루트의 같은 상대 위치에 함께 배치한다. `.codex/`만 복사하면 맥락 스킬이 빠진다. 대상의 기존 스킬도 비교·병합하고 덮어쓰지 않는다. 기존 `.codex`가 있으면 파일과 config 설정을 비교·병합하며 덮어쓰지 않는다. config의 developer_instructions가 이미 있으면 필요한 안내 문구를 기존 지침에 합친다. 기존 같은 이름의 역할·훅이 있으면 중복 실행 여부를 먼저 확인한다.
3. 대상 프로젝트의 AGENTS.md·컨벤션·기존 구조와 검증 절차를 우선한다. 기존 프로젝트의 docs/ai/PROJECT.md·HANDOFF.md·계획·담당 정책을 대상 프로젝트 사실로 복사하지 않는다. 이 재사용 템플릿의 나머지 작업 스킬·개인 컨벤션·Unity 보호 기준·계획 절차와 구조 검사도 함께 적용한다. PROJECT·HANDOFF는 기본 사실 양식이며 기존 문서와 병합한다. 적용과 원본 GitHub 관리는 배포 원본의 README.md, scripts/setup-harness.ps1 및 scripts/manage-harness.ps1을 따른다. 승인된 공통 개선의 역반영·검증·게시 기준은 [self-update 개선 안내](../.agents/skills/self-update/references/harness-improvement.md)를 참고한다.
4. Windows에서는 설치된 PowerShell 7과 Python 3.12 이상을 사용한다. 명령은 PATH 또는 현재 사용자 Codex 번들의 pwsh를 찾으며, 다른 위치라면 `CODEX_VERIFICATION_POWERSHELL`에 실행 파일을 지정한다. Python도 현재 사용자 Codex 번들 또는 PATH의 python3/python을 검사하며 `CODEX_VERIFICATION_PYTHON`으로 지정할 수 있다. 실행 정책을 바꾸거나 검사를 위해 설치하지 않는다. macOS/Linux용 command는 PATH의 Python 3.12 이상인 python3가 필요하며 이번 Windows 검증에 포함되지 않았다.
5. 프로젝트 설정이 신뢰되는 새 Codex 세션을 Unity 루트에서 시작하고 `/hooks`에서 이 프로젝트의 세 이벤트 정의를 검토·신뢰한다. 폴더 이동·복사 또는 명령 변경은 이전 신뢰를 자동 승계하지 않는다. 프로젝트 레이어 발견·훅 신뢰와 실제 도구 호출을 각각 확인한다.

폴더를 임의의 보관 위치에 두는 것만으로 대상 프로젝트에 적용되지 않는다. 활성 프로젝트 `.codex` 레이어의 config와 hooks.json이 사용되어야 한다. 복사된 프로젝트의 상태 기록은 실제 cwd/세션/작업 토큰으로 분리된다. 다른 프로젝트 검사 영수증을 가져오지 않는다.

현재 채팅처럼 이미 시작된 세션에는 이동 전 도구 목록·지침이 남아 있을 수 있다. 실제 로컬 스킬과 커스텀 역할 발견/호출을 새 세션에서 확인한다. 준비 상태·등록 사실·읽기 전용 검사만으로 Unity 컴파일·게임 동작 성공을 주장하지 않는다.

공식 구조 근거: [OpenAI Hooks](https://learn.chatgpt.com/docs/hooks), [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents). 조건부 위임과 부모 영수증 연결은 승인된 개인 운영 구성이다.
