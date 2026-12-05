# UnityHarness 원본 관리

이 저장소는 배포 템플릿과 설치·관리 도구를 관리한다. 적용 프로젝트에서 확인한 공통 변경만 승인된 범위 안에서 반영하고, 게임 파일과 프로젝트별 기록·인증은 배포에서 제외한다.

- 설치·갱신 동작을 확인하거나 공통 변경을 게시할 때 [원본 관리 절차](docs/harness-maintenance.md)와 [README](README.md)를 참고한다.
- 공통 변경은 최신 main 기준 작업 브랜치에서 검증하고 VERSION·README 업데이트 내역을 맞춘다. main 대상 PR 머지 전에 [독립 검토](docs/harness-maintenance.md#unityharness-원본-pr의-독립-검토) 기준으로 이 저장소의 harness_reviewer를 호출한다.
- 승인 범위, 검증 결과, 남은 문제를 한국어로 보고한다.
