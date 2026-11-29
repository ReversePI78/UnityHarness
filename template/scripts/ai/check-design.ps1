#Requires -Version 7.0
<#
.SYNOPSIS
Read-only format check for game design documents under docs/design.
.DESCRIPTION
Checks status lines, required sections, README registration, local Markdown links and
unresolved markers in confirmed documents. It does not judge rules, balance or fun.
Exit codes: 0 = passed (or no design documents), 1 = validation failed, 2 = could not run/read input.
.PARAMETER ProjectRoot
Unity project root. Defaults to two levels above this script, independent of cwd.
#>
[CmdletBinding()]
param([string]$ProjectRoot = (Join-Path $PSScriptRoot '../..'))

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$issues = [System.Collections.Generic.List[string]]::new()
$utf8 = [System.Text.UTF8Encoding]::new($false, $true)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$linkCount = 0
$statusPattern = '(?m)^상태:[ \t]*(?<value>초안|검토|확정)[ \t]*$'
$markerPattern = '미정|TODO|TBD|\?\?'
$requiredSections = @{
    'systems'   = @('목적', '규칙', '예외 상황', '연관 시스템')
    'decisions' = @('결정', '이유')
}

function Add-Issue([string]$Path, [string]$Reason) {
    $issues.Add(('{0}: {1}' -f [System.IO.Path]::GetRelativePath($root, $Path), $Reason))
}

# 코드 블록과 인라인 코드 안의 예시는 검사하지 않는다.
function Get-Prose([string]$Text) {
    $fence = $null
    $lines = foreach ($line in [regex]::Split($Text, '\r?\n')) {
        if ($null -eq $fence) {
            $match = [regex]::Match($line, '^\s{0,3}(?<fence>\x60{3,}|~{3,})')
            if ($match.Success) { $fence = $match.Groups['fence'].Value; ''; continue }
            [regex]::Replace($line, '\x60[^\x60\r\n]*\x60', '')
        }
        else {
            if ($line -match ('^\s{0,3}' + [regex]::Escape($fence.Substring(0, 1)) + '{' + $fence.Length + ',}\s*$')) { $fence = $null }
            ''
        }
    }
    return $lines -join [char]10
}

function Get-LinkTargets([string]$Prose, [string]$BasePath) {
    $pattern = '\[[^\]\r\n]*\]\(\s*(?<target><[^>\r\n]+>|[^\s()]+)'
    foreach ($match in [regex]::Matches($Prose, $pattern)) {
        $target = $match.Groups['target'].Value.Trim('<', '>')
        if ($target -match '^(#|//)' -or ($target -match '^[a-zA-Z][a-zA-Z0-9+.-]*:' -and $target -notmatch '^[a-zA-Z]:[\\/]')) { continue }
        $target = ($target -split '#', 2)[0]
        if ([string]::IsNullOrWhiteSpace($target)) { continue }
        [System.IO.Path]::GetFullPath((Join-Path $BasePath ([System.Uri]::UnescapeDataString($target))))
    }
}

try {
    $root = (Resolve-Path -LiteralPath $ProjectRoot).ProviderPath
    $designRoot = Join-Path $root 'docs/design'
    $files = @(if (Test-Path -LiteralPath $designRoot -PathType Container) {
        Get-ChildItem -LiteralPath $designRoot -Filter '*.md' -File -Recurse -Force | Sort-Object FullName
    })
    if ($files.Count -eq 0) {
        Write-Output 'PASS design: no Markdown documents under docs/design'
        exit 0
    }

    $readmePath = Join-Path $designRoot 'README.md'
    $registered = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($file in $files) {
        try { $text = [System.IO.File]::ReadAllText($file.FullName, $utf8) }
        catch { Add-Issue $file.FullName 'not valid UTF-8'; continue }
        $prose = Get-Prose $text

        $status = [regex]::Matches($prose, $statusPattern)
        if ($status.Count -ne 1) {
            Add-Issue $file.FullName "needs exactly one status line '상태: 초안|검토|확정'"
        }
        elseif ($status[0].Groups['value'].Value -eq '확정' -and $file.Name -ne 'open-questions.md' -and $prose -match $markerPattern) {
            Add-Issue $file.FullName "confirmed document still has an unresolved marker ($($Matches[0])); move it to open-questions.md"
        }

        $folder = [System.IO.Path]::GetRelativePath($designRoot, $file.DirectoryName).Replace('\', '/')
        if ($requiredSections.ContainsKey($folder)) {
            foreach ($section in $requiredSections[$folder]) {
                if ($prose -notmatch ('(?m)^##[ \t]+' + [regex]::Escape($section) + '[ \t]*$')) {
                    Add-Issue $file.FullName "required section '## $section' is missing"
                }
            }
        }

        foreach ($target in Get-LinkTargets $prose $file.DirectoryName) {
            $script:linkCount++
            if (-not (Test-Path -LiteralPath $target)) { Add-Issue $file.FullName "missing local link: $([System.IO.Path]::GetRelativePath($file.DirectoryName, $target))" }
            elseif ($file.FullName -eq $readmePath) { [void]$registered.Add($target) }
        }
    }

    if (-not (Test-Path -LiteralPath $readmePath -PathType Leaf)) {
        Add-Issue $readmePath 'README.md (document index) is missing'
    }
    else {
        foreach ($file in $files | Where-Object { $_.FullName -ne $readmePath -and [System.IO.Path]::GetRelativePath($designRoot, $_.FullName) -match '^(systems|decisions)[\\/]' }) {
            if (-not $registered.Contains($file.FullName)) { Add-Issue $file.FullName 'not linked from docs/design/README.md' }
        }
    }

    if ($issues.Count -gt 0) {
        foreach ($issue in $issues) { Write-Output "FAIL $issue" }
        Write-Output "FAIL design: $($issues.Count) issue(s)"
        exit 1
    }
    Write-Output "PASS design: $($files.Count) documents; $linkCount local links"
    Write-Output 'Checked format, registration and links only; rules, balance and consistency need a separate review.'
    exit 0
}
catch {
    Write-Output "ERROR design: $($_.Exception.Message)"
    exit 2
}
