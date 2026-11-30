$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
. .\scripts\f_env.ps1
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ is required' }
}
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
if (-not (Test-Path -LiteralPath '.tools\tesseract\tesseract.exe')) { & .\scripts\fetch_ocr.ps1 }
& .\.venv\Scripts\python.exe scripts\build.py
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
