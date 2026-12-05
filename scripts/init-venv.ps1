param([string]$Python = "python")

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $root ".venv"
$exe = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    & $Python -m venv $venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
& $exe -m pip --version
exit $LASTEXITCODE
