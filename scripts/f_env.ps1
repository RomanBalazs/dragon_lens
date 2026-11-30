$projectHome = if ($env:DRAGONLENS_ROOT) { [IO.Path]::GetFullPath($env:DRAGONLENS_ROOT) } else { Split-Path -Parent $PSScriptRoot }
$env:DRAGONLENS_ROOT = $projectHome
$env:TEMP = Join-Path $projectHome '.runtime\temp'
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $projectHome '.tools\pip-cache'
$env:PYINSTALLER_CONFIG_DIR = Join-Path $projectHome '.tools\pyinstaller-cache'
$env:PYTHONPYCACHEPREFIX = Join-Path $projectHome '.tools\pycache'
$env:DRAGONLENS_HOME = $projectHome
$env:PRE_COMMIT_HOME = Join-Path $projectHome '.tools\pre-commit'
$env:VIRTUALENV_OVERRIDE_APP_DATA = Join-Path $projectHome '.tools\virtualenv'
foreach ($folder in @($env:TEMP,$env:PIP_CACHE_DIR,$env:PYINSTALLER_CONFIG_DIR,$env:PYTHONPYCACHEPREFIX)) {
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
}
