"""Prepare OFL fonts while preserving the supplied, approved branding assets."""
from pathlib import Path
import requests
import os

root = Path(os.environ.get('DRAGONLENS_ROOT',Path(__file__).resolve().parent.parent)).resolve()
assets = root / 'dragonlens' / 'assets'
assets.mkdir(parents=True,exist_ok=True)
if not all((assets/name).is_file() for name in ('avatar.png','dragonlens.ico')):
    raise SystemExit('Approved avatar.png and multi-resolution dragonlens.ico are required; restore them before building.')
support_qr=assets/'support/revolut_qr.png'
print('Support QR:', 'present' if support_qr.is_file() else 'not supplied; dialog will show placeholder')
licenses = root / 'licenses' / 'fonts'
licenses.mkdir(parents=True, exist_ok=True)
fonts = {'Inter': ('inter', 'Inter[opsz,wght].ttf'),
         'Orbitron': ('orbitron', 'Orbitron[wght].ttf'),
         'JetBrainsMono': ('jetbrainsmono', 'JetBrainsMono[wght].ttf'),
         'NotoSansArabic':('notosansarabic',''),
         'NotoSansDevanagari':('notosansdevanagari','')}
for name, (folder, file) in fonts.items():
    if (assets/f'{name}.ttf').exists() and (licenses/f'{name}-OFL.txt').exists(): continue
    base = f'https://raw.githubusercontent.com/google/fonts/main/ofl/{folder}/'
    if not file:
        response=requests.get(f'https://api.github.com/repos/google/fonts/contents/ofl/{folder}',timeout=(3,30))
        response.raise_for_status()
        file=next(item['name'] for item in response.json() if item['name'].endswith('.ttf') and 'Italic' not in item['name'])
    response = requests.get(base + file, timeout=30)
    response.raise_for_status()
    (assets/f'{name}.ttf').write_bytes(response.content)
    response = requests.get(base + 'OFL.txt', timeout=30)
    response.raise_for_status()
    (licenses / f'{name}-OFL.txt').write_bytes(response.content)
    print('Font:', name)

print('Approved branding assets preserved')
