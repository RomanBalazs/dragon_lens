"""Dev-only public GitHub release checks and verified, staged portable updates."""
import hashlib
import json
from pathlib import Path,PurePosixPath
import re
import subprocess
import sys
import zipfile
import requests
from .mode import dev_enabled
from .version import VERSION

def error_reason(exc):
    status=getattr(getattr(exc,'response',None),'status_code',None)
    if status: return f'HTTP {status}'
    if isinstance(exc,requests.Timeout): return 'timeout'
    if isinstance(exc,requests.ConnectionError): return 'network'
    allowed={'SHA256 mismatch','Checksum entry missing','Release assets missing','Unsafe archive path',
             'Unexpected package root','Invalid portable package','Invalid SemVer','Invalid repository'}
    return str(exc) if isinstance(exc,ValueError) and str(exc) in allowed else type(exc).__name__


def semver(value):
    match=re.fullmatch(r'v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?',value)
    if not match: raise ValueError('Invalid SemVer')
    major,minor,patch=map(int,match.group(1,2,3)); pre=match.group(4)
    identifiers=tuple((0,int(p)) if p.isdigit() else (1,p) for p in pre.split('.')) if pre else ()
    return major,minor,patch,not bool(pre),identifiers

def check_release(repo):
    if not dev_enabled(): raise RuntimeError('Developer updates disabled')
    if not repo: return None
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',repo): raise ValueError('Invalid repository')
    response=requests.get(f'https://api.github.com/repos/{repo}/releases/latest',timeout=(3,10),headers={'Accept':'application/vnd.github+json'})
    if response.status_code==404: return None
    response.raise_for_status(); release=response.json()
    return release if semver(release['tag_name'])>semver(VERSION) else None

def verify_checksum(file,checksum_text):
    expected=None
    for line in checksum_text.splitlines():
        parts=line.strip().split()
        if len(parts)>=2 and parts[-1].lstrip('*')==file.name and re.fullmatch('[0-9a-fA-F]{64}',parts[0]): expected=parts[0].lower()
    if not expected: raise ValueError('Checksum entry missing')
    digest=hashlib.file_digest(file.open('rb'),'sha256').hexdigest()
    if digest!=expected: raise ValueError('SHA256 mismatch')
    return digest

def download_release(release,home):
    if not dev_enabled(): raise RuntimeError('Developer updates disabled')
    assets={a['name']:a['browser_download_url'] for a in release['assets']}
    zip_name='DragonLens-Desktop-Windows-x64.zip'
    if zip_name not in assets or 'SHA256SUMS.txt' not in assets: raise ValueError('Release assets missing')
    directory=Path(home)/'.runtime/update'; directory.mkdir(parents=True,exist_ok=True)
    checksum=requests.get(assets['SHA256SUMS.txt'],timeout=(3,10)); checksum.raise_for_status()
    temporary=directory/(zip_name+'.part'); final=directory/zip_name
    with requests.get(assets[zip_name],stream=True,timeout=(3,20)) as response:
        response.raise_for_status(); total=0
        with temporary.open('wb') as output:
            for chunk in response.iter_content(1024*1024):
                total+=len(chunk)
                if total>1024**3: raise ValueError('Update exceeds 1 GiB')
                output.write(chunk)
    # Match checksum under its release asset name before the staged file is finalized.
    text=checksum.text.replace(zip_name,temporary.name)
    verify_checksum(temporary,text); temporary.replace(final)
    stage=directory/'staged'
    if stage.exists():
        import time
        stage.rename(directory/f'previous-staged-{time.time_ns()}')
    stage.mkdir()
    with zipfile.ZipFile(final) as archive:
        if sum(i.file_size for i in archive.infolist())>2*1024**3: raise ValueError('Expanded update too large')
        for item in archive.infolist():
            path=PurePosixPath(item.filename.replace('\\','/'))
            if path.is_absolute() or '..' in path.parts or ':' in item.filename or (item.external_attr>>16)&0o170000==0o120000: raise ValueError('Unsafe archive path')
            if not path.parts or path.parts[0]!='DragonLens-Desktop': raise ValueError('Unexpected package root')
        archive.extractall(stage)
    package=stage/'DragonLens-Desktop'
    if not (package/'DragonLens.exe').is_file() or not (package/'_internal').is_dir(): raise ValueError('Invalid portable package')
    return package

def launch_updater(package,home,tag):
    """Independent Windows PowerShell helper waits for the PID; no secrets in its plan."""
    if not dev_enabled() or not getattr(sys,'frozen',False): raise RuntimeError('A developer EXE is required')
    import os
    directory=Path(home)/'.runtime/update'
    plan=directory/'plan.json'
    plan.write_text(json.dumps({'pid':os.getpid(),'home':str(Path(home).resolve()),'package':str(package.resolve()),'version':tag}),encoding='utf-8')
    helper=directory/'DragonLensUpdater.ps1'
    helper.write_text(HELPER,encoding='utf-8-sig')
    subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File',str(helper),'-Plan',str(plan)],cwd=home,creationflags=subprocess.CREATE_NO_WINDOW)

HELPER=r'''param([string]$Plan)
$ErrorActionPreference='Stop'
$p=Get-Content -LiteralPath $Plan -Raw | ConvertFrom-Json
$taskRoot=[IO.Path]::GetFullPath($p.home)
$package=[IO.Path]::GetFullPath($p.package)
$prefix=$taskRoot.TrimEnd('\')+'\.runtime\update\'
if (-not $package.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid staged path' }
$status=Join-Path $taskRoot 'user_data\update-result.json'
$log=Join-Path $taskRoot 'logs\updater.log'
function Trace($text) { Add-Content -LiteralPath $log -Value ((Get-Date -Format o)+' '+$text) }
$oldExe=Join-Path $taskRoot 'DragonLens.exe'
$oldInternal=Join-Path $taskRoot '_internal'
$backup=Join-Path $taskRoot ('.runtime\update\backup-'+[DateTime]::UtcNow.Ticks)
$exeMoved=$false; $internalMoved=$false
try {
 Trace 'Waiting for main process'; Wait-Process -Id $p.pid -ErrorAction SilentlyContinue
 New-Item -ItemType Directory -Path $backup -Force | Out-Null
 Move-Item -LiteralPath $oldExe -Destination (Join-Path $backup 'DragonLens.exe'); $exeMoved=$true
 Move-Item -LiteralPath $oldInternal -Destination (Join-Path $backup '_internal'); $internalMoved=$true
 Move-Item -LiteralPath (Join-Path $package '_internal') -Destination $oldInternal
 Move-Item -LiteralPath (Join-Path $package 'DragonLens.exe') -Destination $oldExe
 @{success=$true;version=$p.version} | ConvertTo-Json | Set-Content -LiteralPath $status -Encoding UTF8
 Trace ('Installed '+$p.version)
 Start-Process -FilePath $oldExe -WorkingDirectory $taskRoot -WindowStyle Hidden
} catch {
 Trace ('Update failed: '+$_.Exception.GetType().Name)
 $failed=Join-Path $backup 'failed'; New-Item -ItemType Directory -Path $failed -Force | Out-Null
 if ($internalMoved) {
  if (Test-Path -LiteralPath $oldInternal) { Move-Item -LiteralPath $oldInternal -Destination (Join-Path $failed '_internal') }
  Move-Item -LiteralPath (Join-Path $backup '_internal') -Destination $oldInternal
 }
 if ($exeMoved) {
  if (Test-Path -LiteralPath $oldExe) { Move-Item -LiteralPath $oldExe -Destination (Join-Path $failed 'DragonLens.exe') }
  Move-Item -LiteralPath (Join-Path $backup 'DragonLens.exe') -Destination $oldExe
 }
 @{success=$false;reason='Updater failed; previous version restored'} | ConvertTo-Json | Set-Content -LiteralPath $status -Encoding UTF8
 if (Test-Path -LiteralPath $oldExe) { Start-Process -FilePath $oldExe -WorkingDirectory $taskRoot -WindowStyle Hidden }
}
'''
