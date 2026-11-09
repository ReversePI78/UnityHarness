<#
.SYNOPSIS
공통 하네스의 스킬·서브에이전트를 Claude Code 형식의 생성본으로 만든다.
.DESCRIPTION
- .agents/skills/<이름>/ -> .claude/skills/<이름>/ : 폴더째 복사한다. Codex 화면 전용 agents/openai.yaml은 제외하고,
  SKILL.md에는 생성본 표시 주석을 넣는다. 깊이가 같아 상대 링크가 그대로 유지된다.
- .codex/agents/<역할>.toml -> .claude/agents/<역할>.md : name·description·developer_instructions를 옮기고
  sandbox_mode를 도구 제한으로 바꾼다. 모델은 메인을 상속한다.
- 생성 목록과 해시를 .claude/.sync-claude.json에 기록하고, 원본에서 사라진 생성본만 정리한다.
- 생성본이 직접 수정됐거나 목록에 없는 같은 경로의 파일이 있으면 아무것도 쓰지 않고 중단한다(-Force로 덮어씀).
- Codex 원본, AGENTS.md, CLAUDE.md, .claude/settings*.json은 변경하지 않는다.
Windows PowerShell 5.1과 PowerShell 7에서 실행할 수 있다.
종료 코드: 0 = 완료 또는 최신 상태, 1 = -Check에서 차이 발견 또는 충돌로 중단, 2 = 입력 오류로 실행 불가.
.PARAMETER ProjectRoot
Unity 프로젝트 루트. 기본값은 이 스크립트의 두 단계 위이며 cwd와 무관하다.
.PARAMETER Check
파일을 쓰지 않고 생성본이 원본과 일치하는지만 확인한다.
.PARAMETER Force
직접 수정된 생성본이나 목록에 없는 같은 경로의 파일을 덮어쓰고, 수정된 오래된 생성본도 삭제한다.
#>
[CmdletBinding()]
param(
    # 5.1은 매개변수 기본값에서 $PSScriptRoot가 비어 있으므로 본문에서 기본값을 정한다.
    [string]$ProjectRoot = '',
    [switch]$Check,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8

$generator = 'scripts/ai/sync-claude.ps1'
# Codex 전용이라 Claude 생성본에 복사하지 않는 스킬 내부 파일(스킬 폴더 기준 상대 경로)
$excludedSkillFiles = @('agents/openai.yaml')
# 생성본이 놓일 수 있는 위치. 정리(삭제)는 이 아래의 목록 파일로만 제한한다.
$managedPrefixes = @('.claude/skills/', '.claude/agents/')

function Get-Sha256Hex([byte[]]$Bytes) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($Bytes)) -replace '-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

function Get-RelativePath([string]$Base, [string]$Path) {
    # .NET Framework(5.1)에는 GetRelativePath가 없어 직접 계산한다.
    $baseFull = [IO.Path]::GetFullPath($Base).TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    $full = [IO.Path]::GetFullPath($Path)
    if (-not $full.StartsWith($baseFull, [StringComparison]::OrdinalIgnoreCase)) {
        throw "기준 폴더 밖의 경로입니다: $Path"
    }
    return $full.Substring($baseFull.Length).Replace('\', '/')
}

function ConvertTo-YamlDoubleQuoted([string]$Value) {
    return '"' + $Value.Replace('\', '\\').Replace('"', '\"') + '"'
}

function Get-TomlString([string]$Text, [string]$Key, [string]$File) {
    $match = [regex]::Match($Text, '(?m)^' + [regex]::Escape($Key) + '\s*=\s*"([^"\r\n]*)"\s*$')
    if (-not $match.Success) { throw "$File : '$Key' 문자열 값을 찾지 못했습니다." }
    $value = $match.Groups[1].Value
    if ($value.Contains('\')) { throw "$File : '$Key'의 TOML 이스케이프는 지원하지 않습니다." }
    return $value
}

function New-SkillFileBytes([string]$SourcePath, [string]$SkillName) {
    $bytes = [IO.File]::ReadAllBytes($SourcePath)
    $relative = Get-RelativePath $script:skillSourceRoot $SourcePath
    if (-not $relative.EndsWith('/SKILL.md') -or $relative.Split('/').Count -ne 2) { return ,$bytes }

    $text = $utf8.GetString($bytes).TrimStart([char]0xFEFF)
    $front = [regex]::Match($text, '\A---(\r?\n).*?\r?\n---(\r?\n|\z)', [Text.RegularExpressions.RegexOptions]::Singleline)
    if (-not $front.Success) { throw "$relative : SKILL.md 앞부분(frontmatter)을 찾지 못했습니다." }
    if ($front.Value -notmatch '(?m)^name\s*:' -or $front.Value -notmatch '(?m)^description\s*:') {
        throw "$relative : frontmatter에 name 또는 description이 없습니다."
    }
    $newline = $front.Groups[1].Value
    $marker = "<!-- 생성본: .agents/skills/$SkillName/SKILL.md를 $generator 로 복사했다. 이 파일 대신 원본을 수정하고 다시 생성한다. -->"
    $body = $text.Substring($front.Length)
    $closing = if ($front.Value.EndsWith("`n")) { '' } else { $newline }
    return ,$utf8.GetBytes($front.Value + $closing + $marker + $newline + $body)
}

function New-AgentFileBytes([string]$SourcePath) {
    $file = Split-Path -Leaf $SourcePath
    $text = $utf8.GetString([IO.File]::ReadAllBytes($SourcePath)).TrimStart([char]0xFEFF)
    $name = Get-TomlString $text 'name' $file
    $description = Get-TomlString $text 'description' $file
    $sandbox = Get-TomlString $text 'sandbox_mode' $file
    if ($name -notmatch '^[A-Za-z0-9_-]+$') { throw "$file : 사용할 수 없는 역할 이름입니다: $name" }

    $instructions = [regex]::Match($text, '(?s)(?m)^developer_instructions\s*=\s*"""\r?\n?(.*?)"""')
    if (-not $instructions.Success) { throw "$file : developer_instructions를 찾지 못했습니다." }
    $body = $instructions.Groups[1].Value.Trim()
    if ($body.Contains('\')) { throw "$file : developer_instructions의 TOML 이스케이프는 지원하지 않습니다." }
    $body = $body -replace "`r`n", "`n"

    # Codex sandbox_mode를 Claude 도구 제한으로 옮긴다. 역할의 추가 위임 금지는 Agent 도구 차단으로 반영한다.
    switch ($sandbox) {
        'read-only' {
            $disallowed = 'Write, Edit, MultiEdit, NotebookEdit, Agent'
            $sandboxNote = 'Claude Code에서는 쓰기 도구가 차단되어 있다. Bash·PowerShell도 조회 명령에만 사용하고 파일을 생성·수정·삭제하는 명령은 실행하지 않는다(원본 sandbox_mode = read-only).'
        }
        'workspace-write' {
            $disallowed = 'Agent'
            $sandboxNote = '원본 sandbox_mode = workspace-write. 위 지침이 허용한 통상 산출물 외의 파일은 만들거나 수정하지 않는다.'
        }
        default { throw "$file : 지원하지 않는 sandbox_mode입니다: $sandbox" }
    }

    $lines = @(
        '---',
        "name: $name",
        "description: $(ConvertTo-YamlDoubleQuoted $description)",
        "disallowedTools: $disallowed",
        'model: inherit',
        '---',
        '',
        "<!-- 생성본: .codex/agents/$file 을 $generator 로 변환했다. 이 파일 대신 원본을 수정하고 다시 생성한다. -->",
        '',
        $body,
        '',
        $sandboxNote,
        ''
    )
    return @{ Name = $name; Bytes = $utf8.GetBytes(($lines -join "`n")) }
}

function Assert-NotReparsePoint([IO.FileSystemInfo]$Item) {
    if ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "링크·junction은 지원하지 않습니다: $($Item.FullName)"
    }
}

function Assert-SafeDestination([string]$Relative) {
    # 생성 목록과 링크를 통해 프로젝트 밖 파일을 덮어쓰지 않는다.
    $full = [IO.Path]::GetFullPath((Join-Path $root $Relative))
    $boundary = [IO.Path]::GetFullPath($claudeRoot).TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    if (-not $full.StartsWith($boundary, [StringComparison]::OrdinalIgnoreCase) -or
        $Relative -match '(^|/)(\.\.?)(/|$)|\\|:') { throw "관리 범위 밖의 경로입니다: $Relative" }
    $candidate = $full
    while ($candidate -and $candidate.Length -ge $claudeRoot.Length) {
        if (Test-Path -LiteralPath $candidate) { Assert-NotReparsePoint (Get-Item -Force -LiteralPath $candidate) }
        $candidate = Split-Path -Parent $candidate
    }
}

try {
    if ([string]::IsNullOrWhiteSpace($ProjectRoot)) { $ProjectRoot = Join-Path $PSScriptRoot '../..' }
    $root = [IO.Path]::GetFullPath($ProjectRoot)
    $script:skillSourceRoot = Join-Path $root '.agents/skills'
    $agentSourceRoot = Join-Path $root '.codex/agents'
    $claudeRoot = Join-Path $root '.claude'
    $manifestPath = Join-Path $claudeRoot '.sync-claude.json'
    foreach ($required in @((Join-Path $root 'AGENTS.md'), $script:skillSourceRoot, $agentSourceRoot)) {
        if (-not (Test-Path -LiteralPath $required)) { throw "하네스 원본이 없습니다: $required" }
        Assert-NotReparsePoint (Get-Item -Force -LiteralPath $required)
    }
    Assert-SafeDestination '.claude/.sync-claude.json'

    # 1. 원본에서 생성본 목록(상대 경로 -> 내용)을 만든다.
    $desired = New-Object 'System.Collections.Generic.Dictionary[string,byte[]]' ([StringComparer]::OrdinalIgnoreCase)
    $skillNames = New-Object System.Collections.Generic.List[string]
    foreach ($skillDir in Get-ChildItem -LiteralPath $script:skillSourceRoot -Directory -Force | Sort-Object Name) {
        Assert-NotReparsePoint $skillDir
        if (-not (Test-Path -LiteralPath (Join-Path $skillDir.FullName 'SKILL.md') -PathType Leaf)) { continue }
        $skillNames.Add($skillDir.Name)
        foreach ($item in Get-ChildItem -LiteralPath $skillDir.FullName -Recurse -Force) {
            Assert-NotReparsePoint $item
            if ($item.PSIsContainer) { continue }
            $inSkill = Get-RelativePath $skillDir.FullName $item.FullName
            if ($excludedSkillFiles -contains $inSkill) { continue }
            $desired[".claude/skills/$($skillDir.Name)/$inSkill"] = New-SkillFileBytes $item.FullName $skillDir.Name
        }
    }
    $agentNames = New-Object System.Collections.Generic.List[string]
    foreach ($toml in Get-ChildItem -LiteralPath $agentSourceRoot -Filter '*.toml' -File -Force | Sort-Object Name) {
        Assert-NotReparsePoint $toml
        $agent = New-AgentFileBytes $toml.FullName
        if ($agentNames -contains $agent.Name) { throw "역할 이름이 중복됩니다: $($agent.Name)" }
        $agentNames.Add($agent.Name)
        $desired[".claude/agents/$($agent.Name).md"] = $agent.Bytes
    }
    if ($skillNames.Count -eq 0 -or $agentNames.Count -eq 0) { throw '원본 스킬 또는 서브에이전트가 없습니다.' }

    $desiredHashes = @{}
    foreach ($rel in $desired.Keys) { $desiredHashes[$rel] = Get-Sha256Hex $desired[$rel] }

    # 2. 이전 생성 목록을 읽는다.
    $previous = @{}
    if (Test-Path -LiteralPath $manifestPath -PathType Leaf) {
        $manifest = [IO.File]::ReadAllText($manifestPath, $utf8) | ConvertFrom-Json
        if ($manifest.schema -ne 1 -or $null -eq $manifest.files) { throw "생성 목록 형식이 올바르지 않습니다: $manifestPath" }
        foreach ($property in $manifest.files.PSObject.Properties) { $previous[$property.Name] = [string]$property.Value }
    }

    # 3. 생성·갱신·삭제·충돌을 분류한다.
    $create = New-Object System.Collections.Generic.List[string]
    $update = New-Object System.Collections.Generic.List[string]
    $remove = New-Object System.Collections.Generic.List[string]
    $conflict = New-Object System.Collections.Generic.List[string]
    $unchanged = 0
    foreach ($rel in $desired.Keys) {
        Assert-SafeDestination $rel
        $path = Join-Path $root $rel
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { $create.Add($rel); continue }
        $diskHash = Get-Sha256Hex ([IO.File]::ReadAllBytes($path))
        if ($diskHash -eq $desiredHashes[$rel]) { $unchanged++ }
        elseif ($previous.ContainsKey($rel) -and $previous[$rel] -eq $diskHash) { $update.Add($rel) }
        else { $conflict.Add($rel) }
    }
    foreach ($rel in $previous.Keys) {
        if ($desired.ContainsKey($rel)) { continue }
        $managed = $false
        foreach ($prefix in $managedPrefixes) { if ($rel.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { $managed = $true } }
        if (-not $managed -or $rel.Contains('..')) { throw "생성 목록에 관리 범위 밖의 경로가 있습니다: $rel" }
        Assert-SafeDestination $rel
        $path = Join-Path $root $rel
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
        if ((Get-Sha256Hex ([IO.File]::ReadAllBytes($path))) -eq $previous[$rel]) { $remove.Add($rel) } else { $conflict.Add($rel) }
    }
    $manifestStale = ($previous.Count -ne $desired.Count)
    if (-not $manifestStale) {
        foreach ($rel in $desired.Keys) { if (-not $previous.ContainsKey($rel) -or $previous[$rel] -ne $desiredHashes[$rel]) { $manifestStale = $true; break } }
    }

    $summary = "스킬 $($skillNames.Count)개, 서브에이전트 $($agentNames.Count)개 / 생성 $($create.Count), 갱신 $($update.Count), 삭제 $($remove.Count), 충돌 $($conflict.Count), 유지 $unchanged"
    foreach ($rel in $conflict) { Write-Output "충돌(직접 수정됐거나 생성 목록에 없는 파일): $rel" }

    if ($Check) {
        if ($create.Count + $update.Count + $remove.Count + $conflict.Count -gt 0 -or $manifestStale) {
            Write-Output "OUTDATED Claude 레이어: $summary. 'scripts/ai/sync-claude.ps1'을 실행해 다시 생성하세요."
            exit 1
        }
        Write-Output "OK Claude 레이어가 원본과 일치합니다: $summary"
        exit 0
    }
    if ($conflict.Count -gt 0 -and -not $Force) {
        Write-Output "중단: 충돌 파일이 있어 아무것도 쓰지 않았습니다. 원본(.agents/skills, .codex/agents)에 반영한 뒤 -Force로 다시 실행하세요. $summary"
        exit 1
    }

    # 4. 쓰기·정리 후 생성 목록을 갱신한다.
    $writes = @($create) + @($update)
    if ($Force) { $writes += @($conflict | Where-Object { $desired.ContainsKey($_) }) }
    foreach ($rel in $writes) {
        $path = Join-Path $root $rel
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $path))
        [IO.File]::WriteAllBytes($path, $desired[$rel])
    }
    $deletes = @($remove)
    if ($Force) { $deletes += @($conflict | Where-Object { -not $desired.ContainsKey($_) }) }
    foreach ($rel in $deletes) {
        $path = Join-Path $root $rel
        Remove-Item -LiteralPath $path -Force
        # 비게 된 상위 폴더만 관리 위치(.claude/skills, .claude/agents) 직전까지 정리한다.
        $dir = Split-Path -Parent $path
        $stops = $managedPrefixes | ForEach-Object { [IO.Path]::GetFullPath((Join-Path $root $_)).TrimEnd('\', '/') }
        while ($dir -and -not ($stops -contains $dir.TrimEnd('\', '/')) -and (Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force)) {
            Remove-Item -LiteralPath $dir -Force
            $dir = Split-Path -Parent $dir
        }
    }
    $sorted = [string[]]@($desired.Keys)
    [Array]::Sort($sorted, [StringComparer]::Ordinal)
    $files = [ordered]@{}
    foreach ($rel in $sorted) { $files[$rel] = $desiredHashes[$rel] }
    $json = [ordered]@{ schema = 1; generator = $generator; note = '이 목록의 파일은 생성본이다. 원본을 수정한 뒤 생성 스크립트로 다시 만든다.'; files = $files } | ConvertTo-Json -Depth 4
    [void][IO.Directory]::CreateDirectory($claudeRoot)
    [IO.File]::WriteAllText($manifestPath, $json + "`n", $utf8)

    # 5. 결과를 다시 대조한다.
    foreach ($rel in $desired.Keys) {
        $path = Join-Path $root $rel
        if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-Sha256Hex ([IO.File]::ReadAllBytes($path))) -ne $desiredHashes[$rel]) {
            throw "생성 후 대조 실패: $rel"
        }
    }
    $settings = Join-Path $claudeRoot 'settings.local.json'
    if (-not (Test-Path -LiteralPath $settings -PathType Leaf) -or -not ([IO.File]::ReadAllText($settings, $utf8).Contains('run-verification.sh'))) {
        Write-Output '참고: .claude/settings.local.json에 검증 훅 연결이 없습니다(이 스크립트는 훅 설정을 만들지 않습니다).'
    }
    Write-Output "DONE Claude 레이어 동기화: $summary"
    exit 0
}
catch {
    [Console]::Error.WriteLine('sync-claude 실행 불가: ' + $_.Exception.Message)
    exit 2
}
