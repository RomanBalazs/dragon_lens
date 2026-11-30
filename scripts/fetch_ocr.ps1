$ErrorActionPreference = 'Stop'
$projectRoot = if ($env:DRAGONLENS_ROOT) { [IO.Path]::GetFullPath($env:DRAGONLENS_ROOT) } else { Split-Path -Parent $PSScriptRoot }
$toolDir = Join-Path $projectRoot '.tools'
New-Item -ItemType Directory -Force $toolDir | Out-Null
function Fetch-Verified($url, $file, $hash) {
    if (-not (Test-Path -LiteralPath $file)) {
        Invoke-WebRequest -Uri $url -OutFile $file -TimeoutSec 120
    }
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $hash) {
        throw "Checksum mismatch: $file"
    }
}
Fetch-Verified 'https://www.7-zip.org/a/7z2409-x64.exe' (Join-Path $toolDir '7z-setup.exe') 'BDD1A33DE78618D16EE4CE148B849932C05D0015491C34887846D431D29F308E' # pragma: allowlist secret -- public SHA256
Fetch-Verified 'https://www.7-zip.org/a/7zr.exe' (Join-Path $toolDir '7zr.exe') '256FECA8E274E5DA655E2A284FABAFD9F554365EB164862089DACD4E8276D282' # pragma: allowlist secret -- public SHA256
Fetch-Verified 'https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe' (Join-Path $toolDir 'tesseract-setup.exe') 'C885FFF6998E0608BA4BB8AB51436E1C6775C2BAFC2559A19B423E18678B60C9' # pragma: allowlist secret -- public SHA256
# Extract archives only. No installation, administrator rights or PATH changes.
& (Join-Path $toolDir '7zr.exe') x (Join-Path $toolDir '7z-setup.exe') ('-o' + (Join-Path $toolDir '7zip')) -y -bso0
if ($LASTEXITCODE -ne 0) { throw '7-Zip extraction failed' }
& (Join-Path $toolDir '7zip\7z.exe') x (Join-Path $toolDir 'tesseract-setup.exe') ('-o' + (Join-Path $toolDir 'tesseract')) -y -bso0
if ($LASTEXITCODE -ne 0) { throw 'Tesseract extraction failed' }
& (Join-Path $toolDir 'tesseract\tesseract.exe') --version
