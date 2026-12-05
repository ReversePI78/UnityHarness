# Codex·Claude용 Unity 하네스

저장소의 [AGENTS.md](../AGENTS.md)가 시작 지침이다. [작업별 참고 자료](AGENTS.md)는 필요한 문서와 스킬을 찾을 때 사용한다. 프로젝트 설정은 [config.toml](config.toml), Unity 보조 역할은 [역할 안내](agents/README.md), 기록 방식은 [검증 훅 안내](hooks/verification/README.md)에 있다.

Claude 연결은 [CLAUDE.md](../CLAUDE.md)를 따른다. 공통 스킬·역할을 바꾸면 Unity 루트에서 `pwsh -NoProfile -File scripts/ai/sync-claude.ps1`과 같은 명령의 `-Check`를 실행한다.

다른 프로젝트에 적용할 때는 Unity·Git 루트와 기존 규칙을 확인한 뒤 UnityHarness 원본 README의 설치 절차로 필요한 파일을 병합한다. 실제 적용 확인은 대상 루트에서 시작한 새 세션의 스킬·역할 발견, 훅 신뢰와 호출을 각각 본다. MCP 등록·인증과 Editor 연결은 해당 PC에서 확인한다.
