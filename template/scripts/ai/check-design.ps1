#Requires -Version 7.0
<#
.SYNOPSIS
Read-only format check for game design documents and CSV data under docs/design.
.DESCRIPTION
Checks status lines, required sections, README registration, local Markdown links,
unresolved markers in confirmed documents, CSV encoding/id columns and file#id references.
It does not judge rules, balance or fun.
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
# CSV 경로별 id 집합. 문서의 파일#id 링크 확인에 사용한다.
$csvIds = [System.Collections.Generic.Dictionary[string, System.Collections.Generic.HashSet[string]]]::new([StringComparer]::OrdinalIgnoreCase)

function Add-Issue([string]$Path, [string]$Reason) {
    $issues.Add(('{0}: {1}' -f [System.IO.Path]::GetRelativePath($root, $Path), $Reason))
}

# 엄격한 UTF-8로 읽는다. 엑셀의 일반 CSV(CP949) 저장은 여기서 실패한다.
function Read-Utf8([string]$Path) {
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    $offset = if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) { 3 } else { 0 }
    return $utf8.GetString($bytes, $offset, $bytes.Length - $offset)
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

function Get-Links([string]$Prose, [string]$BasePath) {
    $pattern = '\[[^\]\r\n]*\]\(\s*(?<target><[^>\r\n]+>|[^\s()]+)'
    foreach ($match in [regex]::Matches($Prose, $pattern)) {
        $target = $match.Groups['target'].Value.Trim('<', '>')
        if ($target -match '^(#|//)' -or ($target -match '^[a-zA-Z][a-zA-Z0-9+.-]*:' -and $target -notmatch '^[a-zA-Z]:[\\/]')) { continue }
        $parts = $target -split '#', 2
        if ([string]::IsNullOrWhiteSpace($parts[0])) { continue }
        [pscustomobject]@{
            Path     = [System.IO.Path]::GetFullPath((Join-Path $BasePath ([System.Uri]::UnescapeDataString($parts[0]))))
            Fragment = if ($parts.Count -gt 1) { [System.Uri]::UnescapeDataString($parts[1]) } else { '' }
        }
    }
}

function Test-Csv([System.IO.FileInfo]$File) {
    try { $text = Read-Utf8 $File.FullName }
    catch { Add-Issue $File.FullName "not UTF-8; in Excel save as 'CSV UTF-8 (comma delimited)'"; return }
    $lines = @([regex]::Split($text, '\r?\n') | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    if ($lines.Count -eq 0) { Add-Issue $File.FullName 'CSV is empty (needs a header starting with id)'; return }
    $header = @($lines[0] -split ',' | ForEach-Object { $_.Trim().Trim('"') })
    if ($header[0] -cne 'id') { Add-Issue $File.FullName "first column must be 'id' (found '$($header[0])')"; return }
    $duplicate = $header | Group-Object | Where-Object Count -gt 1 | Select-Object -First 1
    if ($duplicate) { Add-Issue $File.FullName "duplicate column '$($duplicate.Name)'"; return }
    $ids = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    $rowNumber = 1
    foreach ($row in @($lines | ConvertFrom-Csv)) {
        $rowNumber++
        $id = [string]$row.id
        if ([string]::IsNullOrWhiteSpace($id)) { Add-Issue $File.FullName "row $($rowNumber): id is empty" }
        elseif (-not $ids.Add($id.Trim())) { Add-Issue $File.FullName "row $($rowNumber): duplicate id '$id'" }
    }
    $csvIds[$File.FullName] = $ids
}

try {
    $root = (Resolve-Path -LiteralPath $ProjectRoot).ProviderPath
    $designRoot = Join-Path $root 'docs/design'
    $all = @(if (Test-Path -LiteralPath $designRoot -PathType Container) {
        Get-ChildItem -LiteralPath $designRoot -File -Recurse -Force | Where-Object Extension -in '.md', '.csv' | Sort-Object FullName
    })
    $files = @($all | Where-Object Extension -eq '.md')
    $csvFiles = @($all | Where-Object Extension -eq '.csv')
    if ($all.Count -eq 0) {
        Write-Output 'PASS design: no documents or CSV data under docs/design'
        exit 0
    }

    foreach ($csv in $csvFiles) { Test-Csv $csv }

    $readmePath = Join-Path $designRoot 'README.md'
    $registered = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($file in $files) {
        try { $text = Read-Utf8 $file.FullName }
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

        foreach ($link in Get-Links $prose $file.DirectoryName) {
            $script:linkCount++
            $shown = [System.IO.Path]::GetRelativePath($file.DirectoryName, $link.Path)
            if (-not (Test-Path -LiteralPath $link.Path)) { Add-Issue $file.FullName "missing local link: $shown"; continue }
            if ($file.FullName -eq $readmePath) { [void]$registered.Add($link.Path) }
            if ($link.Fragment -and $csvIds.ContainsKey($link.Path) -and -not $csvIds[$link.Path].Contains($link.Fragment)) {
                Add-Issue $file.FullName "id '$($link.Fragment)' not found in $shown"
            }
        }
    }

    if ($files.Count -gt 0 -and -not (Test-Path -LiteralPath $readmePath -PathType Leaf)) {
        Add-Issue $readmePath 'README.md (document index) is missing'
    }
    elseif ($files.Count -gt 0) {
        foreach ($file in $files | Where-Object { [System.IO.Path]::GetRelativePath($designRoot, $_.FullName) -match '^(systems|decisions)[\\/]' }) {
            if (-not $registered.Contains($file.FullName)) { Add-Issue $file.FullName 'not linked from docs/design/README.md' }
        }
    }

    if ($issues.Count -gt 0) {
        foreach ($issue in $issues) { Write-Output "FAIL $issue" }
        Write-Output "FAIL design: $($issues.Count) issue(s)"
        exit 1
    }
    Write-Output "PASS design: $($files.Count) documents; $($csvFiles.Count) CSV files; $linkCount local links"
    Write-Output 'Checked format, registration, links and CSV ids only; rules, balance and consistency need a separate review.'
    exit 0
}
catch {
    Write-Output "ERROR design: $($_.Exception.Message)"
    exit 2
}
