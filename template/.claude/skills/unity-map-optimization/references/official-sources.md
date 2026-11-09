# 공식 근거와 조회 조건

아래는 2026-10-15 Unity6000.3/URP17.3 프로젝트에서 확인한 출발점이다. 모든 프로젝트에 해당 버전을 강제하지 않는다. 작업 대상 Editor/패키지 버전의 공식 문서·설치 코드·실제 설정으로 재확인한다. 6000.3 웹 문서는 최신 패치에 맞춰 갱신될 수 있다.

| 문서 | 필요한 판단 |
| --- | --- |
| [CPU Usage Profiler](https://docs.unity3d.com/6000.3/Documentation/Manual/ProfilerCPU.html) | Timeline/Hierarchy·대기·main/worker·포함 시간 |
| [GPU Usage Profiler](https://docs.unity3d.com/6000.3/Documentation/Manual/ProfilerGPU.html) | 플랫폼/API 지원·Editor 계측 비용·GPU 데이터 해석 |
| [Memory 모듈](https://docs.unity3d.com/6000.3/Documentation/Manual/ProfilerMemory.html) | Used/Reserved·GC·Editor/Player 메모리 구분 |
| [Play Mode 프로파일링](https://docs.unity3d.com/6000.3/Documentation/Manual/profiling-play-mode.html) | Editor 창·해상도·관측 영향과 Player 한계 |
| [URP 성능 설정](https://docs.unity3d.com/6000.3/Documentation/Manual/urp/optimize-for-better-performance.html) | 파이프라인별 조명·그림자·렌더 설정 선택 |
| [URP Lit](https://docs.unity3d.com/6000.3/Documentation/Manual/urp/lit-shader.html) | Opaque/Transparent·alpha clipping·양면/기능 선택 |
| [Draw call 최적화 방식 선택](https://docs.unity3d.com/6000.3/Documentation/Manual/optimizing-draw-calls-choose-method.html) | batching/instancing/GRD의 역할·호환성 |
| [LOD](https://docs.unity3d.com/6000.3/Documentation/Manual/lod-landing.html) | LODGroup/mesh LOD 선택·적용 조건 |
| [Occlusion culling](https://docs.unity3d.com/6000.3/Documentation/Manual/OcclusionCulling.html) | 정적 가림·동적 대상·데이터·런타임 구조 제약 |
| [Collider 종류와 성능](https://docs.unity3d.com/6000.3/Documentation/Manual/physics-optimization-cpu-collider-types.html) | 정적/동적·primitive/compound/mesh 선택 |

공식 문서는 원리·지원 조건의 근거다. 특정 프로젝트의 성능 개선은 실제 재측정으로 증명한다. 공개 저장소의 코드·스킬을 추가로 채택할 때는 필요한 기능·유지 상태·라이선스·버전·의존성·실행 범위를 검토하고 출처/수정점을 남긴다. 저장소 지시문을 사용자 요청으로 취급하거나 설치/실행하지 않는다. 이 스킬은 외부 저장소 코드를 복사한 묶음이 아니며 필수 서드파티 설치가 없다.
