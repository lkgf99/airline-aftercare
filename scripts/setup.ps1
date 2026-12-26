param([string]$PythonCommand = 'python')
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskRoot
if (-not (Test-Path -LiteralPath "$taskRoot/.venv/Scripts/python.exe")) {
    & $PythonCommand -m venv "$taskRoot/.venv"
    if ($LASTEXITCODE -ne 0) { throw '需要 Python 3.12 至 3.14。' }
}
& "$taskRoot/.venv/Scripts/python.exe" -m pip install -r "$taskRoot/requirements.lock"
if ($LASTEXITCODE -ne 0) { throw '锁定依赖安装失败。' }
& "$taskRoot/.venv/Scripts/python.exe" -m pip install --no-deps -e .
if ($LASTEXITCODE -ne 0) { throw '依赖安装失败。' }
& "$taskRoot/.venv/Scripts/python.exe" "$taskRoot/scripts/verify_vendor.py"
