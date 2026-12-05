---
name: unity-project-context
description: 새 Unity 프로젝트나 여러 시스템에 걸친 작업에서 환경과 기존 설계를 조사한다. 새 API, 에셋 작업, 복합 구현 계획에는 필요한 참고 문서를 찾는다.
---
<!-- 생성본: .agents/skills/unity-project-context/SKILL.md를 scripts/ai/sync-claude.ps1 로 복사했다. 이 파일 대신 원본을 수정하고 다시 생성한다. -->

# Unity 프로젝트 맥락 확인

관련 파일과 호출부에서 현재 구조를 먼저 확인한다. 작업 중 판단이 필요한 항목을 골라 해당 자료만 읽는다.

| 판단 | 참고 자료 |
| --- | --- |
| 처음 다루는 프로젝트 또는 여러 시스템의 연결 | [환경과 기존 설계](references/project-context.md) |
| 설치 도구, 새 API, 라이브러리 재사용 | [설치 도구와 문서 조회](references/library-use.md) |
| 범위가 넓거나 중요한 선택이 미정인 구현 | [요구사항과 계획](references/implementation-planning.md) |
| 프리팹·씬·Inspector·기타 자산 편집 | [자산 작업 범위](references/asset-boundaries.md) |
| Editor 대상과 준비 상태 확인 | [Editor 연결 확인](../../../docs/ai/UNITY.md#unity-editor-조작과-연결-확인) |

코드 설명과 국소 수정은 관련 코드·호출부를 기준으로 진행한다. Unity 버전·패키지·자산을 판단 근거로 사용할 때 실제 프로젝트와 설치 버전을 대조한다. 확인된 프로젝트 사실이나 다음 작업에 필요한 정보가 달라졌다면 저장소 지침에 따라 기록한다.
