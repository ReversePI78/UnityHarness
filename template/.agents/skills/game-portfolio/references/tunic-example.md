# Tunic 모작의 주요 구현 내용 정리 사례

Tunic 모작에서 실제 코드와 그래프 에셋을 바탕으로 내린 결정이다. 다른 프로젝트에 적용할 때는 기술 선택, 장수, 코드 분량을 해당 구현과 요청에 맞춘다.

| 항목 | 구조 | 구현 의도 | 구현 방식 |
| --- | --- | --- | --- |
| 플레이어 HFSM | `LifeFsm` → `AliveFsm·Dead` → `LocomotionFsm·CombatFsm·Hit`와 하위 상태를 텍스트 트리로 표현함. | 입력과 현재 상태에 따른 행동이 명확하고, 관련 상태를 하위 FSM으로 묶어 전이 관리를 단순화함. | draw.io로 상위 상태 전이와 행동 중단 규칙을 보여줌. 하위 상태 이름은 컨테이너 안에 표시하고 세부 전이를 모두 추가하지 않음. |
| 보스 Behavior Graph | 실제 `BossBT.asset`을 바탕으로 `On Start → Selector → 사망 감시 / Switch`와 다섯 상태를 BG처럼 배치함. `Chase·Combat`만 필요한 깊이까지 표현함. | 거리·쿨다운에 따른 행동 선택, 기본 노드 활용과 커스텀 확장, 실행 순서의 시각적 파악과 수정에 초점을 둠. | 전체 상태 선택, Chase의 병렬 거리 조절·공격 준비, Combat의 거리별 공격 선택을 별도 도식으로 설명함. |
| 전투 UI MVP | 역할·실제 클래스·책임을 표로 비교함. `Health·Status`, `HealthPresenter·StatusPresenter`, `GaugeView`, `HPBarUI·PlayerStatusUI`를 표시함. | Presenter가 중개해 **Model과 View의 결합도를 낮춤**. 공통 HP 표시를 재사용해 스태미나 표시로 확장함. | 한 장의 draw.io에서 Presenter → Model의 이벤트 구독, Model → Presenter의 변경 알림, Presenter의 현재값·최대값 조회와 View의 `SetGauge` 호출을 보여줌. UI 수명 관리는 코드에서 설명함. |

## 코드를 남긴 이유

- **HFSM**은 상태 등록과 전이가 C#에 있다. `LifeFsm`의 생존·사망 전이, `AliveFsm`의 하위 FSM과 피격·전투 전이, `LocomotionFsm`의 입력·애니메이션 종료 조건을 계층 순서대로 보여줌.
- **Behavior Graph**의 거리별 선택과 병렬 실행은 그래프에 있다. 커스텀 액션은 하나의 애니메이션 사례로 좁혀 재생 요청의 `Running`, 완료 판정의 `Running·Success`, 요청한 Animator 상태가 없을 때의 `Failure`를 보여줌. 돌진 전체와 NavMesh 검사는 상세도가 높아 제외함. `Success` 이후의 흐름은 부모 노드가 결정하므로 설명에서 항상 다음 행동이 실행된다고 단정하지 않음.
- **MVP**는 Presenter가 이벤트를 구독하고 Model의 현재값·최대값으로 View를 갱신하는 코드가 핵심이다. 생성자와 핸들러, `Awake·Start·OnDestroy`, `Dispose`의 구독 해제를 남김. 피해 계산과 Slider에 값을 대입하는 구현은 제외함.

## 편집 예시

- **피격 전이** — AliveFsm에서 피격 시 Hit로 즉시 전이함.
- **애니메이션 실행 불가** — 지정한 상태가 Animator에 없으면 Failure를 반환함.
- **이벤트 구독·게이지 갱신** — Presenter가 변경 알림을 받아 현재값·최대값을 View에 전달함.
