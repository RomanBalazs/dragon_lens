"""Finalize requested handover and portable ZIP after successful offline smoke."""
from pathlib import Path
import sys,json,re,hashlib,zipfile,shutil
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'.tools/native-verification/2.4.5'
build=(OUT/'build.txt').read_text(encoding='utf-8-sig')
match=re.search(r'(?m)^384 passed in [^\r\n]+',build)
assert match,'Expected the one successful final full suite in build.txt'
(OUT/'pytest.txt').write_text(build[:match.end()]+'\n',encoding='utf-8')
summary=json.loads((OUT/'summary.json').read_text());frozen=json.loads((OUT/'frozen-modules.json').read_text())
smoke=json.loads((OUT/'frozen-startup.json').read_text());assert smoke['passed'],smoke
report=ROOT/'CLAUDE_ATADASI_NAPLO_2.4.5.log'
assert 'BUILD LEZÁRÁS — 2.4.5' not in report.read_text(encoding='utf-8'),'Already finalized'
base=summary['benchmarks']['baseline-speed'];after=summary['benchmarks']['after-speed-deadline']
text='\n\nBUILD LEZÁRÁS — 2.4.5\n'
text+='Végső célzott teszt:87 passed in32.51s; a feldolgozási időt tartalmazó blank-deadline új tesztje is sikeres.\n'
text+='Teljes végső suite a scripts/build.py részeként egyszer futott: '+match.group(0)+'. Hibás teszt:NINCS.\n'
text+='Nyers teljes output:.tools/native-verification/2.4.5/pytest.txt; teljes build:build.txt.\n'
text+='A korábbi2 célzott hiba megőrizve focused-first.txt; ezen végleges forrásból nincs sikertelen teljes futás.\n'
text+='Végső törlési deadline kontroll:48 dispatch/24 backend, CPU37.95s/wall51.97s.\n'
text+='Mindhárom hátteren a scripted OCR mellett4/4 caption/ROI megjelent,1 és3 régióval is;\n'
text+='hosszú captionenként1 identity/layout/wording,0ms köztes eltűnés. Az egyszerű festési anchor nem ugrált.\n'
text+='Scripted valódi blank törlése névleges forrásváltástól321.08–370.29ms; a <=350ms cél NEM minden mintában teljesült.\n'
text+='A Windows ütemezés/100ms replay/OCR/festés ideje is része ennek; a forrás első határidő nem tolódik későbbre.\n'
text+='Valódi rögzített OCR replay a végső forrással:16 dispatch/8 backend, CPU36.25s/wall52.00s.\n'
text+='Háttér nélkül0/4, translucent/opaque2/4 caption/ROI lett helyes magyar overlay; a hibás minták nincsenek kiszűrve.\n'
text+='A felismert hosszú captionök első festés után0ms köztes eltűnés; a fel nem ismertből nem gyártunk eredményt.\n'
text+='A valóban látható backed caption végén330.56–456.08ms clear volt; a350ms cél itt is részben bukott.\n'
text+='Never-painted captionnél a summary clear=null: nincs mit eltüntetni, nem számít mesterségesen gyors clearnek.\n'
text+='A summary per-ROI/per-caption CPU/idő/geometry/style/identity adatokat és minden korábbi futást tartalmaz.\n'
text+='\nVÉGLEGES96-ESEMÉNYES KONTROLL (nem a korábbi leggyorsabb eredmény)\n'
for key in ('cache','cold'):
    b,a=base[key],after[key]
    text+=f'{key}: n{a["n"]}, P50 {b["p50_ms"]:.2f}→{a["p50_ms"]:.2f}ms ({(a["p50_ms"]/b["p50_ms"]-1)*100:+.1f}%), P95 {b["p95_ms"]:.2f}→{a["p95_ms"]:.2f}ms ({(a["p95_ms"]/b["p95_ms"]-1)*100:+.1f}%).\n'
text+=f'CPU{base["cpu_sec"]:.2f}→{after["cpu_sec"]:.2f}s; wall{base["wall_sec"]:.2f}→{after["wall_sec"]:.2f}s; OCR308→312; mockHTTP80,peak3.\n'
text+='Mind96 OCR pontos ezen egyszerűbb sebesség-korpuszon;78/96 painted,18 accepted-not-painted.\n'
text+='500/1000/1500ms24/24;250ms6/24,18 kimaradt. Nem lehet a megjelenített78 alapján96 sikerét állítani.\n'
text+='Hozzáadott stabilitás az első OCR end→accepted között: P50/P95 33.47/97.61→39.58/98.46ms(n96).\n'
text+='Capture46.70/88.80→33.74/82.29; OCR-queue40.72/133.47→41.47/135.33;\n'
text+='OCR45.30/62.49→47.39/60.00; ready→paint105.24/209.85→124.68/198.61ms.\n'
text+='Ezek átfedő minták szakasz-percentilisei, nem összeadandó teljes idők. Cache P95+21.8% maradt;\n'
text+='az első optimalizációk ellenére a sebességcél és a raw OCR/blank deadline nem teljesen zöld.\n'
text+='\nCSOMAG ÉS SMOKE\n'
text+='Windows x64 portable user onedir, DragonLens2.4.5, DEV_BUILD=False, _internal mellékelve.\n'
text+='EXE SHA256:'+frozen['exe_sha256']+'\n'
text+='Helyek:DragonLens.exe; release/DragonLens-Desktop/DragonLens.exe; dist/portable-user/DragonLens/DragonLens.exe.\n'
text+='A6 változott modul beágyazott bytecode-ja rekurzívan egyezik a végleges forrással,11 locale byte-pontosan egyezik.\n'
text+='Updater/demo/tools.dev nincs a user PYZ-ben. A tényleges release nem tartalmaz user_data/logs/.runtime mappát.\n'
text+='Fagyasztott offline indítás saját .runtime/frozen245 másolatból: natív2.4.5 magyar főablak megnyílt,\n'
text+='Felhasználó tab/Start/státusz látszik, forrás nélkül Start tiltott, Google kiválasztva. Normál Bezárás sikeres.\n'
text+='Fordítás/OBS/Start nem lett indítva, nincs bootstrap-error; appadat kizárólag az eldobható F:-es másolatban.\n'
text+='A vizuális indításellenőrzéshez computer-use skill használva; nem módosult OBS/Windows beállítás.\n'
text+='A Sky launch_app15s timeoutot adott, de az ablak létrejött; list_windows alapján folytattuk, nem indítottunk második példányt.\n'
text+='Az első koordinátás bezárás után még látszott az ablak; friss állapotból a Bezárás6 UIA-gomb zárta le, process sincs.\n'
text+='ZIP:release/DragonLens-Desktop-Windows-x64.zip. CRC/hash ellenőrizve; külső SHA256SUMS.txt és package-verification.json.\n'
text+='ZIP hash szándékosan nincs a ZIP saját naplójában (önhivatkozó hash elkerülése).\n'
text+='Korábbi2.4.4 root EXE/_internal/release a build időbélyeges .tools/previous-releases mappájában maradt.\n'
text+='README/függőségek/providerek/beállítások/OBS/locale változatlanok. Nincs commit/push/új hálózati próba.\n'
text+='Valódi játék, élő provider és OBS-szinkron manuálisan ellenőrzendő; a fenti fennmaradó hibák miatt nem teljes release-ready.\n'
with report.open('a',encoding='utf-8') as f:f.write(text)
shutil.copy2(report,ROOT/'CLAUDE_ATADASI_NAPLO.log')
release=ROOT/'release/DragonLens-Desktop'
for name in ('CLAUDE_ATADASI_NAPLO.log','CLAUDE_ATADASI_NAPLO_2.4.5.log'):shutil.copy2(ROOT/name,release/name)
zip_path=ROOT/'release/DragonLens-Desktop-Windows-x64.zip'
with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as bundle:
    for file in sorted(release.rglob('*')):
        if file.is_file():bundle.write(file,Path('DragonLens-Desktop')/file.relative_to(release))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
paths=[ROOT/'DragonLens.exe',ROOT/'dist/portable-user/DragonLens/DragonLens.exe',release/'DragonLens.exe',ROOT/'.runtime/frozen245/DragonLens.exe']
hashes={str(p.relative_to(ROOT)):sha(p) for p in paths};assert len(set(hashes.values()))==1
with zipfile.ZipFile(zip_path) as bundle:
    assert bundle.testzip() is None
    assert hashlib.sha256(bundle.read('DragonLens-Desktop/DragonLens.exe')).hexdigest()==frozen['exe_sha256']
    forbidden=[n for n in bundle.namelist() if any(p in ('user_data','logs','.runtime','.venv','.tools') for p in Path(n).parts)]
    assert not forbidden,forbidden
    count=len(bundle.namelist())
ziphash=sha(zip_path)
(ROOT/'release/SHA256SUMS.txt').write_text(ziphash+'  '+zip_path.name+'\n'+frozen['exe_sha256']+'  DragonLens.exe\n',encoding='ascii')
result=dict(version='2.4.5',full_tests=384,focused_tests=87,full_runs=1,exe_hashes=hashes,zip_sha256=ziphash,
    zip_crc_passed=True,zip_files=count,forbidden_paths=forbidden,frozen_startup=smoke,passed=True,
    acceptance_limitations=['raw OCR background gap','cache p95 +21.8%','blank target not universal','gameplay/live provider/OBS unverified'])
(OUT/'package-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2),flush=True)
