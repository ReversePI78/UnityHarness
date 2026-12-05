# 개인 Unity 코딩 컨벤션 예시

이 문서는 [개인 코딩 컨벤션](CODING_CONVENTIONS.md)의 형식과 적용 방식을 확인하는 보조 자료다. 코드 작성·수정·리뷰에서 예시가 필요할 때 관련 절만 읽는다. 규칙과 적용 범위의 기준은 연결된 컨벤션 본문이며, 예시 자체가 게임 구현이나 추가 규칙을 뜻하지 않는다.

## 목차

- [대표 코드 예시](#대표-코드-예시)
- [메서드 내부의 지역 캐싱](#메서드-내부의-지역-캐싱)
- [델리게이트 공개 범위와 이름](#델리게이트-공개-범위와-이름)
- [에디터 전용 디버깅](#에디터-전용-디버깅-예시)
- [상속·제한된 setter](#상속제한된-setter-예시)
- [컬렉션 공개](#컬렉션-공개-예시)
- [역할별 인터페이스·Inspector 연결](#역할별-인터페이스와-inspector-연결-예시)
- [상속 깊이 계산](#상속-깊이-계산-예시)

## 대표 코드 예시

아래 코드는 형식 설명용이며 프로젝트에 구현된 게임 기능이 아니다. 실제 `.cs` 파일·폴더·자산으로 추가하지 않았다.
새로 작성한다면 파일명은 `TargetFacingExample.cs`다. 프로젝트의 기본 배치 기준에 맞는 기능 폴더에 두며, 번호형 구조를 선택한 프로젝트의 예는 `Assets/02_Scripts/01_Combat/TargetFacingExample.cs`다. 실제 경로에는 [폴더 배치 기준](unity/FOLDER_LAYOUT.md)에 따라 프로젝트에서 쓰는 이름과 번호를 적용한다.
자기 Transform과 선택 대상의 Transform은 여러 프레임에 쓰므로 필드에 보관한다. 예시에서 런타임 대상 교체는 `SetTarget`으로 처리해 원본 참조와 캐시를 함께 갱신한다.

```csharp
using System;
using UnityEngine;

/// <summary>선택 대상 방향으로 회전하며 참조 캐싱과 멤버 배치 기준을 보여주는 예시입니다.</summary>
public sealed class TargetFacingExample : MonoBehaviour
{
    private const float c_minDirectionSqrMagnitude = 0.0001f;

    [SerializeField, Tooltip("초당 회전 속도(도/초).")] private float turnSpeed = 180f;
    [SerializeField, Tooltip("선택 대상이며, 연결하지 않으면 회전하지 않습니다.")] private GameObject target;

    private Transform selfTransform;
    private Transform targetTransform;

    /// <summary>현재 선택 대상을 외부에 읽기 전용으로 제공합니다. 교체는 SetTarget으로 처리합니다.</summary>
    public GameObject Target => target;
    public event Action D_TargetChanged;

    /// <summary>여러 프레임에서 사용할 자기 참조와 대상 참조를 초기화합니다.</summary>
    private void Awake()
    {
        selfTransform = transform;
        RefreshTargetCache();
    }

    /// <summary>유효한 선택 대상이 있으면 캐싱된 참조로 회전합니다.</summary>
    private void Update()
    {
        if (targetTransform == null)
        {
            return;
        }

        Vector3 direction = targetTransform.position - selfTransform.position;
        if (direction.sqrMagnitude < c_minDirectionSqrMagnitude)
        {
            return;
        }

        Quaternion targetRotation = Quaternion.LookRotation(direction);
        selfTransform.rotation = Quaternion.RotateTowards(selfTransform.rotation, targetRotation, turnSpeed * Time.deltaTime);
    }

    /// <summary>대상을 교체하고 캐시를 갱신한 뒤 변경 이벤트를 알립니다.</summary>
    public void SetTarget(GameObject target)
    {
        if (this.target == target)
        {
            return;
        }

        this.target = target;
        RefreshTargetCache();
        D_TargetChanged?.Invoke();
    }

    /// <summary>선택 대상의 현재 Transform을 보관하거나 참조를 비웁니다.</summary>
    private void RefreshTargetCache()
    {
        targetTransform = target != null ? target.transform : null;
    }
}
```

### 델리게이트 공개 범위와 이름

직접 선언하는 델리게이트 멤버는 기본적으로 public event와 D_ 접두사를 사용한다. Action·Func·사용자 정의 delegate 타입 모두 해당한다.

```csharp
public event Action D_Damaged;
public event Func<int> D_HealthRequested;
```

외부 구독은 D_Damaged += HandleDamaged처럼 사용하고 발행은 선언한 타입 안에서 수행한다. Func의 반환값이 필요한 경우 구독 수·반환 결과 사용 방식을 해당 기능의 계약으로 정한다.

반드시 내부에서만 사용해야 하는 콜백 저장 멤버만 접근을 제한하고 d_ 접두사를 사용한다.

```csharp
private Action d_completed;
protected Func<int> d_getHealth;
```

내부 전용 예시는 선언 형식이며 이러한 멤버를 모든 클래스에 추가하라는 뜻은 아니다. 공개 이름의 접두사 뒤에는 PascalCase, 내부 이름의 접두사 뒤에는 camelCase를 사용한다. 일반 값 필드와 구독 처리 메서드는 기존 명명 규칙을 유지한다.

### 메서드 내부의 지역 캐싱

한 메서드에서만 반복 사용하는 경우에는 필드 대신 지역 변수로 보관한다. 아래는 메서드 본문의 일부를 비교한 예시다.

```csharp
// 반복 참조 캐싱 기준에 맞지 않는 접근
target.transform.position = position;
target.transform.rotation = rotation;
target.transform.localScale = scale;

// target의 유효성을 확인한 뒤, 해당 메서드 안에서만 반복 사용하는 참조를 보관
Transform targetTransform = target.transform;
targetTransform.position = position;
targetTransform.rotation = rotation;
targetTransform.localScale = scale;
```

### 에디터 전용 디버깅 예시

개발용 디버깅·진단은 로그 수준과 관계없이 모두 `#if UNITY_EDITOR`로 감싸며 Development Build에도 포함하지 않는다. 아래 보조 메서드는 위 클래스 본문에 넣는 형식 예시이며 런타임의 필수 처리를 포함하지 않는다.

```csharp
#if UNITY_EDITOR
/// <summary>에디터에서만 현재 대상 연결을 출력합니다.</summary>
private void LogDebugState()
{
    Debug.Log($"[{nameof(TargetFacingExample)}] 현재 대상: {target}", this);
}
#endif
```

이 메서드를 호출할 때는 호출부도 가드로 감싼다. 아래는 메서드 본문에 넣는 호출 예시다.

```csharp
#if UNITY_EDITOR
LogDebugState();
#endif
```

### 상속·제한된 setter 예시

아래 두 클래스는 같은 종류의 이동 동작을 확장하는 관계를 설명한다. 실제 파일로 작성한다면 각 클래스 이름과 같은 별도 파일을 사용하며, 문서 작성만으로 추가하지 않는다.
부모는 방향 구현이 필요한 추상 클래스이고, 상속 계획이 없는 자식은 sealed이다. 부모의 Transform 캐싱은 자식의 `base.Awake()` 호출로 유지한다.
`MoveSpeed`는 명시적인 private 필드를 사용하며 외부 읽기·자식 쓰기를 허용한다. setter의 범위 검사는 값 대입의 일부이고, 이동 실행은 별도 메서드로 제공한다.

```csharp
using UnityEngine;

/// <summary>자식이 정한 방향으로 이동하는 공통 동작을 제공하는 상속 예시입니다.</summary>
public abstract class MovementExampleBase : MonoBehaviour
{
    [SerializeField, Tooltip("초당 이동 거리(월드 단위/초). 음수는 0으로 제한합니다.")] private float moveSpeed = 1f;

    private Transform selfTransform;
    protected Vector3 moveDirection;

    /// <summary>초당 이동 거리입니다. 외부는 읽기만 가능하고 자식의 대입에는 범위 검사를 적용합니다.</summary>
    public float MoveSpeed
    {
        get => moveSpeed;
        protected set => moveSpeed = Mathf.Max(0f, value);
    }

    /// <summary>공통 Transform 참조를 보관하고 초기 속도 범위를 확인합니다.</summary>
    protected virtual void Awake()
    {
        selfTransform = transform;
        MoveSpeed = moveSpeed;
    }

    /// <summary>초기화된 참조와 자식이 정한 방향으로 주어진 시간만큼 이동합니다.</summary>
    public void MoveStep(float deltaTime)
    {
        if (selfTransform == null)
        {
            return;
        }

        Vector3 direction = GetMoveDirection();
        selfTransform.position += direction * moveSpeed * deltaTime;
    }

    /// <summary>자식이 이동 방향을 반드시 제공하도록 합니다.</summary>
    protected abstract Vector3 GetMoveDirection();
}

/// <summary>공통 초기화를 유지하면서 오른쪽 이동 방향을 정하는 구체 예시입니다.</summary>
public sealed class RightMovementExample : MovementExampleBase
{
    /// <summary>부모의 필수 초기화 후 직접 사용하는 protected 상태를 설정합니다.</summary>
    protected override void Awake()
    {
        base.Awake();
        moveDirection = Vector3.right;
    }

    /// <summary>매 프레임 부모의 공통 이동 동작을 사용합니다.</summary>
    private void Update()
    {
        MoveStep(Time.deltaTime);
    }

    /// <summary>자식이 정한 이동 방향을 반환합니다.</summary>
    protected override Vector3 GetMoveDirection() => moveDirection;
}
```

### 컬렉션 공개 예시

외부 직접 수정을 허용한 원본 목록과 보호가 필요한 목록을 구분한다. 읽기 전용 래퍼는 생성자에서 한 번 만들어 보관하므로 getter가 반복 할당하지 않는다.
`readonly` 필드는 목록 참조의 재대입을 제한하며 목록 내용의 변경 권한과는 별개다. 요소가 참조 타입이면 목록의 읽기 전용 보기만으로 요소 객체의 상태까지 보호되지는 않는다.

```csharp
using System.Collections.Generic;
using System.Collections.ObjectModel;

/// <summary>계약에 따른 원본 목록 공개와 읽기 전용 목록 제공을 비교하는 예시입니다.</summary>
public sealed class CollectionExposureExample
{
    private readonly List<int> sharedValues = new List<int>();
    private readonly List<int> managedValues = new List<int>();
    private readonly ReadOnlyCollection<int> managedValuesView;

    /// <summary>외부에서 항목의 추가·삭제·교체를 직접 수행할 수 있는 원본 목록입니다.</summary>
    public List<int> SharedValues => sharedValues;

    /// <summary>외부의 목록 변경을 제한하며 내부 변경은 반영되는 읽기 전용 보기입니다.</summary>
    public IReadOnlyList<int> ManagedValues => managedValuesView;

    /// <summary>반복 조회에서 재사용할 읽기 전용 보기를 한 번 생성합니다.</summary>
    public CollectionExposureExample()
    {
        managedValuesView = managedValues.AsReadOnly();
    }

    /// <summary>외부 직접 수정을 제한한 목록의 추가 작업을 제공합니다.</summary>
    public void AddManagedValue(int value)
    {
        managedValues.Add(value);
    }
}
```

### 역할별 인터페이스와 Inspector 연결 예시

아래 예시는 활성화·상태 초기화 역할을 각각 사용하는 소비자가 있는 상황을 가정한다. 공통 계약을 위한 부모 클래스를 추가하지 않고 구현 컴포넌트가 두 인터페이스를 직접 구현한다. 호출자는 활성화 기능만 필요하므로 캐시 타입으로 해당 인터페이스를 사용한다.
인터페이스와 클래스는 각각 타입과 이름이 같은 별도 파일에 둔다. 실제 배치 위치는 [파일 위치와 클래스 구성](CODING_CONVENTIONS.md#파일-위치와-클래스-구성)을 따른다. 아래 코드는 설명용 예시다.

```csharp
using UnityEngine;

/// <summary>활성화 기능만 필요한 호출자를 위한 계약입니다.</summary>
public interface IActivatableExample
{
    /// <summary>대상의 활성 상태를 설정합니다.</summary>
    public void Activate();
}

/// <summary>상태 초기화 기능만 필요한 호출자를 위한 독립 계약입니다.</summary>
public interface IResettableExample
{
    /// <summary>대상을 초기 상태로 되돌립니다.</summary>
    public void ResetState();
}

/// <summary>여러 역할을 직접 구현하며 추가 클래스 상속을 사용하지 않는 예시입니다.</summary>
public sealed class ActivationExample : MonoBehaviour, IActivatableExample, IResettableExample
{
    private bool isActive;

    /// <summary>현재 활성 상태를 외부에 읽기 전용으로 제공합니다.</summary>
    public bool IsActive => isActive;

    /// <summary>활성화 계약을 일반 public 메서드로 구현합니다.</summary>
    public void Activate() => isActive = true;

    /// <summary>독립적인 상태 초기화 계약을 구현합니다.</summary>
    public void ResetState() => isActive = false;
}

/// <summary>Inspector에서 지정한 구현 컴포넌트를 인터페이스로 캐싱하는 호출 예시입니다.</summary>
public sealed class ActivationCallerExample : MonoBehaviour
{
    [SerializeField, Tooltip("필수 참조입니다. IActivatableExample을 구현한 컴포넌트를 지정합니다.")] private MonoBehaviour targetComponent;

    private IActivatableExample target;

    /// <summary>연결된 구현 컴포넌트의 계약을 확인하고 반복 호출할 참조를 보관합니다.</summary>
    private void Awake()
    {
        RefreshTargetCache();
    }

    /// <summary>유효한 원본 컴포넌트와 캐시가 있을 때 활성화 계약을 호출합니다.</summary>
    public void ActivateTarget()
    {
        if (targetComponent == null || target == null)
        {
            return;
        }

        target.Activate();
    }

    /// <summary>런타임 대상을 교체하고 원본 참조와 인터페이스 캐시를 함께 갱신합니다.</summary>
    public void SetTarget(MonoBehaviour targetComponent)
    {
        this.targetComponent = targetComponent;
        RefreshTargetCache();
    }

    /// <summary>기존 캐시를 비우고 필수 연결과 요구한 계약의 구현 여부를 확인합니다.</summary>
    private void RefreshTargetCache()
    {
        target = null;
        if (targetComponent == null)
        {
#if UNITY_EDITOR
            Debug.LogError($"[{nameof(ActivationCallerExample)}] 필수 참조 {nameof(targetComponent)}가 연결되지 않았습니다.", this);
#endif
            return;
        }

        target = targetComponent as IActivatableExample;
#if UNITY_EDITOR
        if (target == null)
        {
            Debug.LogError($"[{nameof(ActivationCallerExample)}] 대상 컴포넌트가 IActivatableExample을 구현하지 않았습니다.", this);
        }
#endif
    }
}
```

런타임 대상 변경은 예시의 `SetTarget`을 통해 처리한다. 잘못된 연결로 변경되면 이전 인터페이스 캐시를 재사용하지 않으며, 대상이 파괴되면 원본 컴포넌트의 유효성 검사로 호출을 중단한다. 실제 프로젝트에서 Inspector의 Play 중 변경 등 다른 변경 경로를 허용할 경우 그 경로에서도 캐시를 갱신해야 한다.
예시의 필수 연결·계약 오류 진단 로그도 에디터 전용 가드로 감쌌다. 캐시 초기화·null 검사·인터페이스 변환·return은 가드 밖에 두어 빌드에서도 잘못된 대상을 호출하지 않도록 한다. 로그 메시지 생성도 빌드에서 제외된다. 컴포넌트 탐색·인터페이스 변환은 반복 호출 메서드에서 수행하지 않는다.

문서와 연결 구조의 검증은 상속 깊이의 자동 판정, 실제 Unity 컴파일·실행 또는 향후 Codex의 작성 행동 검증을 대신하지 않는다.

## 상속 깊이 계산 예시

[상속 깊이 기준](CODING_CONVENTIONS.md#상속-깊이)에 적용하는 계산 예시다.

아래 화살표는 부모에서 자식 또는 하위 계약으로의 상속 방향이다. 타입 이름은 계산용 가상 예시이며 실제 게임 구조가 아니다.

| 경로 또는 구현 관계 | 직접 작성한 타입 기준 | 판정 |
|---|---|---|
| `MonoBehaviour → Base → Intermediate → Concrete` | 클래스 3단계 | 깊이 기준 충족. 각 부모의 실제 필요성도 확인 |
| `MonoBehaviour → Base → MiddleA → MiddleB → Concrete` | 클래스 4단계 | 허용하지 않음. 컴포넌트·계약 분리로 변경 |
| `IRoot → IExtended → IComplete` | 인터페이스 3단계 | 깊이 기준 충족. 본질적인 계약 확장과 실제 사용 조건도 충족해야 함 |
| `IRoot → IExtended → IMore → IComplete` | 인터페이스 4단계 | 허용하지 않음. 독립 계약 조합으로 변경 |
| 클래스가 독립적인 `IRoleA`, `IRoleB`, `IRoleC`, `IRoleD`를 직접 구현 | 각 인터페이스 경로는 1단계 | 구현 개수 4를 상속 깊이 4로 계산하지 않음 |
