# 선택형 스킬

기본 설치는 `template/`의 파일을 적용한다. 아래 스킬은 필요한 경우 폴더 전체를 각 설치 위치로 복사하고, 기존 설치가 있으면 내용을 비교해 병합한다.

| 스킬 | 설치 위치 |
| --- | --- |
| `game-portfolio`, `intuitive-explainer` | Codex 개인 스킬 폴더 |
| `game-design`, `assemble-modular-map`, `unity-map-optimization`, `git-workflow` | 사용하는 프로젝트의 `.agents/skills/` |

프로젝트 스킬의 상대 링크는 설치 위치를 기준으로 한다. 프로젝트에 추가한 경우 Unity 루트에서 `scripts/ai/sync-claude.ps1`을 실행해 Claude 생성본을 갱신한다. 예전 설치에 이미 있는 선택형 스킬과 사용자 변경은 해당 프로젝트에서 확인한 뒤 정리한다.

제출용 Excel을 함께 관리할 프로젝트는 기존 파일이나 [빈 기획서 양식](assets/portfolio-design-template.xlsx)을 사용한다. `game-design`을 추가한 뒤 프로젝트의 기획 색인에 현재 파일 링크와 버전 기준을 등록한다. [Excel 반영 절차](skills/game-design/references/portfolio-workbook.md)는 프로젝트에 설치한 스킬 경로를 기준으로 한다.
