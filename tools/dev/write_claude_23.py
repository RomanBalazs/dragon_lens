"""2.3 handoff assembled only from this release's actual local evidence."""
from pathlib import Path
import json,hashlib,re,sys
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.version import VERSION
qa=root/'.tools/native-verification'/VERSION
def report(name):
    p=qa/name
    if p.exists(): return json.loads(p.read_text(encoding='utf-8'))
    old=root/'.tools/native-verification/2.3.0'/name
    if name.startswith('obs/') or name=='output-guard.json':
        if old.exists(): return dict(historical_version='2.3.0',not_repeated_in=VERSION,result=json.loads(old.read_text(encoding='utf-8')))
    return {'status':'NOT YET VERIFIED'}
def pretty(data): return json.dumps(data,ensure_ascii=False,indent=2)
build=root/f'.tools/build-{VERSION}-user.log'
counts=re.findall(r'(\d+) passed',build.read_text(encoding='utf-8',errors='replace')) if build.exists() else []
digest=hashlib.sha256((root/'DragonLens.exe').read_bytes()).hexdigest()
text=f'''DRAGONLENS {VERSION} – CLAUDE ÁTADÁSI NAPLÓ
2026. november 25. – Europe/Budapest
Fejlesztő: Dragon989 / Dragon989 Labs
Munkagyökér: {root}
User EXE SHA256: {digest}
Automatizált tesztek: {counts[-1] if counts else 'lásd a tesztjelentést'} sikeres.

KIINDULÁS ÉS MEGMARADT FUNKCIÓK
2.3.1 KIEGÉSZÍTÉS (a kért 2.2.4-es Auto-javítás a 2.3.0-ra ráépítve):
Auto kiválasztásnál minden státuszüzenet előtt a tényleges aktív szolgáltató neve
látszik. Első munka előtt a rendelkezésre álló Auto-lánc első eleme jelenik meg.
Mentett DeepL-kulcs és kikapcsolt fizetős automatizmus esetén egy egysoros,
teljes tooltippel olvasható magyarázat a főképernyőn. Kulcs mentése nem módosítja
a kiválasztott fordítót, nem indít hálózati kérést és nem engedélyezi az Auto-t.
Részletek: Teljes idő + külön HTTP-idő és stabilitás-várakozás.
Teljes idő: a korábbi capture→fordítás-kész feldolgozási érték; a render külön mező.
HTTP-idő: perf_counter órával, a Session get/post ideje; nem tartalmazza a pool/sor/pacing
várakozását. Cache-találatnál0ms. Google batch-munkaszál továbbítja a feladatonkénti
időmérőket; a közös batch teljes HTTP-ideje minden érintett régiónál szerepel,
ezért a régiók HTTP-ideje nem adható össze. Hibás batch-szétválasztásnál a batch és
az adott régió külön kérésének ideje is beleszámít. Sikertelen HTTP is mérve van.
Fordítási algoritmus, szolgáltatói sorrend/backoff és Streamer-ütemezés nem változott.
Nem készült új éles hálózati sebesség-rangsor. Kilenc új célzott teszt: mentett kulcs,
kiválasztás, Auto név, időmezők, batch, fallback, cache0 és timeout. Friss natív
100/125/150% UI-próba és új WGC pipeline-regresszió a buildben.

Ez a 2.2.3 továbbfejlesztése, nem újraírás. Windows x64, natív Qt Widgets,
portable onedir EXE, az _internal mappával együtt használható. Python külön nem kell.
WGC explicit HWND+PID ablakrögzítés; DXGI monitor alternatíva. Forrásonként max.3
relatív régió, leválasztott források megmaradnak. Előnézetes régiószerkesztő,
húzás/méretezés, Enter/Esc, Ctrl+Alt+E, egy szintű Ctrl+Z törlés-visszavonás.
Windows OCR elsődleges, Tesseract tartalék. Stabilizátor, pre/post glossary,
SQLite-cache, epoch/generáció-ellenőrzés. Öt fordító és explicit Auto-lánc,
fizetős Auto csak külön engedéllyel. Egy Google publikus végpont, soros kérések,
legalább 1s távolság, batch/darabolás és 60/300/900s backoff. Kézi módban nincs
automatikus fordítóváltás. A kulcsok Windows Credential Managerben maradnak.
11 UI-nyelv, arab RTL, telepített OCR-forrásnyelvek, azonnali célnyelvváltás,
Stílus/Beállítások dialógusok, tálca és korábbi támogatás/hibajelentés gombok.
Játékstílus-becslés és kézi felülírás megmaradt. User buildben nincs updater-modul;
dev kapu megmaradt. Repó nincs megadva, éles GitHub-frissítés nem igazolt.

2.3 FELHASZNÁLÓ / STREAMER
A platform fölött két szöveges QTabBar tab. Új telepítésben Felhasználó az alap;
ui.mode=user|streamer mentődik. A két nézet ugyanazokat a vezérlőket és a futó
pipeline-t használja, a tabváltás nem törli a régiókat/nyelveket és nem restartol.
A Felhasználó overlay azonnali viselkedése megmaradt. Streamer nézetben plusz:
L (0–5000 ms, alap2000), p95+300ms ajánlás, Kimeneti ablak, OBS-segéd és Részletek.
A hibás L alap2000-re áll; a p95 ajánlás csak tájékoztat, nem állítja át a csúszkát.
A mintaablak maximum120 elkészült felirat. A helyi overlay soha nem vár L-re.

IDŐZÍTÉS ÉS ELAVULT SOROK
A WGC callback monoton ideje kerül a frame-mailboxba; OCR-változáskor capture_ts
rögzül. DXGI a capture ciklus kezdetét adja. A korábbi candidate_captured és a
generációellenőrzés megmaradt. SubtitleQueue: régiónként legfeljebb egy függő
frissítés. Új OCR-generáció a még fordítás alatt lévő szövegnél is kiejti a régit.
Üres törlés is capture_ts+L-re ütemezett; Stop/epoch/forráshiány/tabkilépés azonnal
ürít. A kész fordítás capture_ts+L előtt nem látszik a kimeneten; késői eredmény
azonnal látszik és a státusz +ms túllépést jelez. 5ms PreciseTimer üríti a sort;
Windows ütemezés és DWM miatt nem hard real-time. A termék monoton órájának
felbontása ezen a gépen kb.15,625ms; a mockolt órás teszt pontos határidőt igazol.

KIMENET ÉS OBS
DragonLens Output: külön mozgatható, keret nélküli normál ablak, nincs elrejtve
a streamer elől. Gomb nyitja, húzással mozgatható, jobb kattintás bezárja. A lezárás
nem állítja le a fordítást; a gomb újranyitja. Ne minimalizáld OBS-rögzítés közben.
streamer.output_size=regions|1080p. A régiók befoglaló mérete vagy fix1920x1080
vászon. A kijelölt régiók teljesen fedő hátteret kapnak; az üres vászon átlátszó.
A régió-koordináták a klienshez/monitorhoz és a vászonhoz arányosan képeződnek le.
A DPI és ablakmozgatás követése megmarad. Több monitor esetén a közös koordinátatér
befoglalója a forrás. Az aktuális globális stílus és a felirathoz eltett becslés
határozza meg a rajzolást. Monitor módban a külön kimenet is a DXGI-rejtési guard
része, így saját fordítást nem küld vissza az OCR-be; a rövid villanás itt megmarad.

Az OBS-segéd saját vektoros ábrát és lokalizált lépéseket mutat. Csak explicit
Másolás tesz szöveget a vágólapra, a program nem vezérel OBS-t. Játék Window Capture
Render Delay összesenL, második Window Capture=DragonLens Output, a játék fölött.
OBS Render Delay maximum500ms/szűrő: L2000=4x500ms. A Video Delay(Async) külön
szűrő, nem az Ablakrögzítésé. Kimenetre nem kerül késleltetés. A játékhang külön
szinkronizálandó. A globális Stream Delay opcionális, nem a szinkron alapja.
Hivatalos ellenőrzés: https://obsproject.com/kb/render-delay-filter/
500ms korlát: https://github.com/obsproject/obs-studio/blob/master/plugins/obs-filters/gpu-delay.c
Nincs OBS WebSocket, Browser Source, localhost szerver vagy nézői nyelvválasztó.

TESZTEK ÉS VALÓDI HELYI FELVÉTEL
A külön kimenet valódi DXGI guard-próbája:
{pretty(report('output-guard.json'))}
A takarás visszaállt és az angol forrást olvasta mind a négy rejtett mintán.
A rejtés 24–53ms, egy esetben capture_guard_slow figyelmeztetéssel. A két képkockás
maximum itt sem garantált; villanásmentes célhoz WGC ablakmód ajánlott.

Mockolt óra: határidő, két régió függetlensége, legújabb felirat, üres törlés,
túllépés. UI: közös nyelv/fordító, csúszka és mentés, azonnali helyi overlay,
opaque régió és üres vászon alpha, segéd szöveg és filterösszeg. Korábbi tesztek
megmaradtak. Natív elrendezés mindkét tabon100/125/150% ténylegesDPR-rel, Start és
státusz görgetés nélkül, rövid képernyőn a régiólista zsugorodik.
{pretty(report('layout.json'))}

Beállítások/Stílus elrendezés100/125/150%: az új kimenetméret-sor után a General
űrlap függőleges sorköze2px, így az alapnézetben nincs görgetősáv150%-on sem.
{pretty(report('dialogs.json'))}

Az OBS- és output-guard-próbák az alábbiakban történeti 2.3.0 bizonyítékok;
2.3.1 alatt nem indítottunk új felvételt. A Streamer-ütemezés és output kódja változatlan.
A felhasználó külön engedélyezte az OBS-tesztbeállítást és kizárólag helyi felvételt,
azzal, hogy az eredeti állapotot vissza kell állítani. Elkülönített portable OBS
teljes configja teszt előtt archiválva, teszt után hash-manifeszt szerint visszaállítva.
A felhasználó külön telepített OBS-profiljához nem nyúltunk. Csak saját szintetikus
Qt-játékablak szerepelt, nincs mikrofon/asztali hang/élő adás. Valódi WGC, Windows
OCR és pipeline; a fordító szándékosan determinisztikus tesztbackend80ms munkával.
Ez szinkronpróba, NEM valódi szolgáltatói késleltetésmérés és NEM Xbox/PS próba.

Régióméretű kimenet OBS eredménye:
{pretty(report('obs/result.json'))}

Fix1080p kimenet OBS eredménye:
{pretty(report('obs/result-fixed.json'))}

A nyers result.json, native.json, frame-analysis.json, output-referenciák és MKV
.tools/native-verification/2.3.0/obs/ alatt maradnak, nem kerülnek repóba vagy ZIP-be.
Az OBS-képkockákban mért váltási eltérés a teljes rögzítési/mintavételi/OBS-láncé;
nem állítunk képkockára pontos vagy fizikai fotonszintű szinkront.

KORÁBBI HÁLÓZATI MÉRÉS
CLAUDE_FORDITASI_SEBESSEG_TESZT.log a 2.2.3 valódi DeepL Free / Google publikus /
Auto mérését őrzi. 3 hálózati minta/mód:0,885/1,788/0,694s teljes Qt→Qt medián.
Auto akkor a Google már meleg sessionjét használta, ezért ez nem motor-rangsor.
9 HTTP200 és3cache-találat; ezt a 2.3 builddel nem ismételtük és nem tekintjük SLA-nak.

KIADÁSI ELLENŐRZÉS
User frozen:
{pretty(report('frozen-startup.json'))}
Dev frozen:
{pretty(report('frozen-dev-startup.json'))}
Forrás/frozen modulok és buildkapu:
{pretty(report('release-verification.json'))}

Indítás: DragonLens.exe + _internal. ZIP: release/DragonLens-Desktop-Windows-x64.zip,
dev: release/dev/DragonLens-Desktop-Windows-x64.zip. SHA256SUMS.txt integritás,
nem digitális aláírás; SmartScreen figyelmeztethet. Projekt/build/temp/cache minden
új írása a kijelölt munkagyökér alatt. A runtime-ban nincs fix meghajtóútvonal.
Kulcs, privát beállítás, cache, log vagy tesztfelvétel nem része a nyilvános forrásnak.
Valódi Xbox/PS, hallható játékhang szinkronja és éles stream nincs igazolva.
Támogatói QR és nyilvános hibajelentő URL még nincs megadva. GitHub repó továbbra sincs.
'''
(root/'CLAUDE_ATADASI_NAPLO.log').write_text(text,encoding='utf-8')
print('CLAUDE_ATADASI_NAPLO.log updated for '+VERSION)
