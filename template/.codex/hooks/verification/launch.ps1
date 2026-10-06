param([switch]$PrintPython)
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding = $utf8
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8

try {
    $candidates = New-Object System.Collections.Generic.List[string]
    if (-not [string]::IsNullOrWhiteSpace($env:CODEX_VERIFICATION_PYTHON)) {
        $candidates.Add($env:CODEX_VERIFICATION_PYTHON)
    }
    else {
        if (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) {
            $bundled = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
            if (Test-Path -LiteralPath $bundled -PathType Leaf) { $candidates.Add($bundled) }
        }
        foreach ($name in @('python3', 'python')) {
            $application = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($null -ne $application) { $candidates.Add($application.Source) }
        }
    }
    $python = $null
    foreach ($candidate in $candidates) {
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
        try {
            & $candidate -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)' *> $null
            if ($LASTEXITCODE -eq 0) { $python = $candidate; break }
        }
        catch { continue }
    }
    if ($null -eq $python) { throw 'Python 3.12+ was not found. Set CODEX_VERIFICATION_PYTHON to an installed executable; no installation was attempted.' }
    if ($PrintPython) { Write-Output $python; exit 0 }
    $env:PYTHONUTF8 = '1'
    $reader = [IO.StreamReader]::new([Console]::OpenStandardInput(), $utf8)
    $payload = $reader.ReadToEnd()
    $payload | & $python (Join-Path $PSScriptRoot 'verification.py')
    exit $LASTEXITCODE
}
catch {
    if ($PrintPython) { Write-Error $_.Exception.Message; exit 1 }
    @{systemMessage=('Verification harness could not run: ' + $_.Exception.Message)} | ConvertTo-Json -Compress
    exit 0
}
