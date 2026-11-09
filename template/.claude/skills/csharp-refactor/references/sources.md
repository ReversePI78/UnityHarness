# 참고 원본과 선별 범위

2026-10-10에 검토한 아래 공개 스킬의 판단 관점을 참고해 이 하네스용 지침을 새로 작성했다. 외부 스킬·도구를 설치하거나 원문을 배포하는 패키지가 아니며, 원본의 절차 전체를 채택하지 않는다.

| 원본 | 참고한 관점 | 제외한 내용 |
|---|---|---|
| [CSharp-Tutor](https://github.com/yappologistic/CSharp-Tutor) | 구체적인 코드 문제에서 최소 개선·적용하지 않을 조건·검증으로 연결 | 상위 튜터 의존과 여러 진입 스킬 전체, 학습 과제·연습 |
| [refactoring-safely](https://github.com/AnastasiyaW/codex-claude-code-config/blob/main/skills/development/refactoring-safely/SKILL.md) | 현재 행동 확인·안전망·작은 변환·단계별 확인 | 매 단계 커밋, 모든 변경에 같은 테스트 절차 |
| [unity-code-architecture](https://github.com/alpershin/claude-skill-unity-code-architecture) | Unity 참조 보호·책임/계약/의존성 진단·패턴 도입 비용 | 고정 계층·폴더·줄 수, MonoBehaviour 일괄 분리, 광범위한 자동 적용 |
| [code-complexity](https://github.com/AnastasiyaW/codex-claude-code-config/blob/main/skills/development/code-complexity/SKILL.md) | 인지 부담·변경 파급·중복된 규칙 분석 | 수치 기준으로 무조건 분리하거나 요청 밖을 정리 |
| [code-simplifier](https://github.com/centitenka/code-simplifier/blob/main/SKILL.md) | 불필요한 추상화 제거·가독성·중복 분석 | 짧은 함수·클래스 자체를 목표로 하는 제한 |
| [test-driven-development](https://github.com/openai/plugins/blob/main/plugins/superpowers/skills/test-driven-development/SKILL.md) | 관찰 가능한 행동을 테스트로 보호 | 기존 구현 삭제 후 재작성, 모든 리팩토링에 TDD 강제 |
| [requesting-code-review](https://github.com/openai/plugins/blob/main/plugins/superpowers/skills/requesting-code-review/SKILL.md) · [code-review](https://github.com/theWinterDojer/codex-skills/blob/main/simple-codex/skills/code-review/SKILL.md) | 최종 변경·회귀 위험에 대한 독립 검토 | 기존 리뷰 역할과 중복되는 스킬/위임, 리뷰 중 자동 수정 |
| [code-writing-guide](https://github.com/nowsprinting/unity-coding-skills/blob/master/skills/code-writing-guide/SKILL.md) | 구조 변경과 사용처·참조 갱신을 연결하는 도구 활용 | Rider MCP 필수 의존, 자동 Play 중단 |

## 재사용과 적용 한계

현재 파일은 선별한 아이디어를 자체 문장과 프로젝트 권한·검증 기준으로 구성했으며 외부 문구·스크립트를 직접 복사하지 않았다. 향후 원문이나 코드를 직접 재사용하면 해당 시점의 LICENSE·파일별 조건과 고지/배포 의무를 먼저 확인한다. 라이선스를 찾지 못한 자료를 자유 복사 가능으로 취급하지 않는다.

이 목록은 설계 관점의 출처이지 Unity API·C# 버전 동작의 보증 자료가 아니다. 기술적 동작이 불확실할 때는 대상 프로젝트의 설치 버전과 공식 문서·실제 구현을 확인한다. 하네스의 권한·컨벤션·에셋 범위·검증 절차가 외부 스킬의 상충하는 규칙보다 우선한다.
