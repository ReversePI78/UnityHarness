param([Parameter(ValueFromRemainingArguments=$true)][string[]]$CommandArgs)
$ErrorActionPreference = 'Stop'
try {
    $candidates = [System.Collections.Generic.List[string]]::new()
    if (-not [string]::IsNullOrWhiteSpace($env:CODEX_HARNESS_PYTHON)) {
        $candidates.Add($env:CODEX_HARNESS_PYTHON)
    }
    else {
        foreach ($name in @('python3', 'python')) {
            $application = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($null -ne $application) { $candidates.Add($application.Source) }
        }
        if (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) {
            $bundled = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
            if (Test-Path -LiteralPath $bundled -PathType Leaf) { $candidates.Add($bundled) }
        }
    }
    $python = $null
    foreach ($candidate in $candidates) {
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
        & $candidate -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)' *> $null
        if ($LASTEXITCODE -eq 0) { $python = $candidate; break }
    }
    if ($null -eq $python) { throw 'Python 3.12+ unavailable; set CODEX_HARNESS_PYTHON. No installation was attempted.' }
    $utf8 = [System.Text.UTF8Encoding]::new($false)
    [Console]::OutputEncoding = $utf8
    $OutputEncoding = $utf8
    $env:PYTHONUTF8 = '1'
    & $python (Join-Path $PSScriptRoot 'manage_harness.py') @CommandArgs
    exit $LASTEXITCODE
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
