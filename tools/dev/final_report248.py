"""Factual private handover; no provider/OBS access or user configuration writes."""
from pathlib import Path
import json,hashlib,datetime,shutil
ROOT=Path(__file__).resolve().parents[2];Q=ROOT/'.tools/native-verification/2.4.8'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
package=read(Q/'package-verification.json');summary=read(Q/'summary.json');runs=read(Q/'C-runs.json')
sha=package['exe_hashes']['DragonLens.exe'];smoke=read(Q/'frozen-startup.json')
latest=[r for r in runs if r['label'].startswith(('C15-','C16-','C17-','C18-','C19-','C20-'))]
assert len(latest)==6 and all(r['exit_code']==0 and not r['timeout'] for r in latest)
latency=[]
for name,d in summary['latency'].items():
    latency.append(f"{name}: cache n={d['cache']['n']}, p50/p95={d['cache']['p50_ms']:.1f}/{d['cache']['p95_ms']:.1f}ms; cold n={d['cold']['n']}, p50/p95={d['cold']['p50_ms']:.1f}/{d['cold']['p95_ms']:.1f}ms; CPU={d['cpu_sec']:.2f}s; backend={d['counts']['http']}; painted={d['accepted_to_paint_ms']['n']}/96; cadence={json.dumps(d['cadence'])}")
text=f'''DRAGONLENS2.4.8 — CLAUDE ÁTADÁSI NAPLÓ
Készült: {datetime.datetime.now(datetime.timezone.utc).astimezone(datetime.timezone(datetime.timedelta(hours=1))).isoformat(timespec='seconds')} (Europe/Budapest, CET)
Fejlesztő: Dragon989 / Dragon989 Labs
Állapot: PORTABLE TESZTJELÖLT. NEM STABIL / NEM RELEASE-READY.

1. Mit tud a jelenlegi program, hogyan működik
Natív Qt Widgets Windows x64 portable program; az EXE mellett _internal szükséges.
Felhasználó és Streamer mód, közös régió-/nyelv-/fordítóbeállításokkal. Ablak módban WGC;
alternatívaként DXGI monitorrögzítés. Legfeljebb3 relatív régió forrásonként, HWND/PID/
folyamat alapú ablakazonosítás, régiószerkesztő és Ctrl+Alt+E. A leválasztott forrás
adatai megmaradnak. A felhasználói beállításokat nem írtuk felül.
Külön capture/OCR/fordítószálak, legfrissebb képkocka; Windows OCR elsődleges,
Tesseract tartalék; régiónkénti stabilizátor, glossary pre/post, SQLite-cache,
epoch/routing-generation ellenőrzés. Megmaradt az RGB-visszanyerés,50ms mintavétel,
75ms OCR-köz és200ms megerősített üres állapot, stílusrögzítés.
Öt fordító és a kézzel választott Auto-lánc maradt: Google publikus/Cloud, DeepL,
Microsoft, OpenAI-kompatibilis LLM. Fizetős Auto külön engedélyes. Kulcs mentése
nem választ szolgáltatót. Credential Manager targetek: Dragon989.DragonLens.<provider>.
Google: egy publikus végpont/munkamenet, legalább1s, batch/4000karakteres darabolás,
cooldown és Retry-After. Nem történt szolgáltató-/szállítási-/kulcstárolási változás.
Felhasználó módban saját helyi felirat a feldolgozás után, szándékos L-várakozás nélkül.
Streamer módban nincs helyi magyar
overlay vagy takarás: a monitorokon kívül tartott RGBA DragonLens Output WGC-vel
rögzíthető. Átlátszó üres vászon; eredeti karaktereknél átlátszatlan eltávolítás,
külön dekorációs alfa; közös rajzoló. A régiók saját időintervalluma
[capture_ts+L,end_ts+L); csak a fennmaradó intervallumra érkező késői eredmény látszik.
OBS-ready: felhasználó által áttekintett terv, új gyűjtemény, játékforrás L késleltetéssel
(legfeljebb500ms/szűrő), kimenet további késleltetés nélkül. Nem localhost/Browser Source
megoldás. Az OBS-kliens csak az opcionális, jóváhagyott OBS-ready modulban van.
Megmaradt az explicit atomikus Mentés/visszaigazolás,11 nyelv, arab RTL, stílusdialógus,
tálca és dev/user buildkapu. Felhasználói buildben updater-modul nincs.

2. A — geometria: OFFLINE PASS; élő OBS a javítás után PENDING
Fizikai forráskliens-pixel -> natív régióunió vagy1920x1080 raszter -> játék tényleges
OBS-transzformációja -> beágyazott jelenet inverze. Egyetlen egyenletes skála és
letterbox; crop/origó egyszer. Nincs független x/y nyújtás. A képernyőn kívüli ablak
világkoordinátája nem kerül a játék elhelyezésébe. Forgatott/nyújtott/nem támogatott
kézi transzformáció áttekintett új beállítást kér, nem találgat.
A létrehozott játék/kimenet/beágyazás explicit semleges bounds/alignment/crop értékeket
kap. Inicializáció után forrásméret és transzformáció visszaolvasása, korlátos nullaméret-
várakozás, hibás/elavult érték elutasítása. Forrásméret/régió/kimeneti mód/HWND-változás
kiüríti a kimenetet és új tervet kér; puszta ablakmozgatás nem módosítja a kliensgeometriát.
26 geometriai teszt,5 állapot-/érvénytelenítési teszt. Független pixelreferenciák:
1280x720,1920x1080,2560x1440,4:3,ultraszéles;1080p/720p vászon;100/125/150%DPI;
negatív origó,1/2/3 régió, két kimeneti mód, crop+letterbox+nested kombináció;
legfeljebb2 alapvászon-pixel eltérés és egyenletes skála, dokumentált raszterkerekítés.
72 valódi, saját offscreen HWND/WGC RGBA eset:3DPI x3régiószám x2mód x4dekorációs alfa.
Minden eset egyezett, vásznon kívüli alfa0, minden kimenet a monitorokon kívül.
Ez Windows WGC-bizonyíték, nem sikeres OBS-kompozit bizonyíték.
A valós játék betűstílusának átvétele közelítés, nem pixelpontos fontazonosítás.

ÉLŐ OBS TÉNYEK: külön engedéllyel két kapcsolat, összesen24 soros localhost-kérés,
legalább kb.0,55s köz;0 külső fordító,0 adás/felvétel-indítás.
Első:7kérés, másik azonos nevű Output miatt leállás, jelenetmódosítás előtt.
Második:17kérés; új saját tesztgyűjtemény; SetSceneItemTransform elutasítva402.
Képellenőrzésig NEM jutott el. A nullás boundsWidth/boundsHeight helyett1 szerepel;
szigorított offline mockkal ellenőrizve, az élő szerver elutasításának pontos mezője
nem bizonyított (a privát szerverkommentet a kliens eldobja). NE állítsd biztosan,
hogy a402 élőben javítva van. A felhasználó elutasította az utolsó36kéréses próbát.
A lezárt kapcsolat után az eredeti gyűjtemény/jelenet az OBS menüjében visszaállítva,
OBS ismét kis méretben. Meglévő gyűjteményt nem töröltünk, a részleges tesztgyűjtemény
megmaradt. További kapcsolatot ne indíts új engedély nélkül.

Kézi monitor-OBS esetén ugyanaz a kiválasztott fizikai monitor W,H legyen a forrás,
ne a teljes virtuális asztal. A régió monitoron belüli x,y értékéből indulj:
s=min(canvasW/W,canvasH/H), dx=(canvasW-s*W)/2,dy=(canvasH-s*H)/2;
képernyő-origót egyszer levonva pozíció=(dx+s*x,dy+s*y). Régióuniós kimenetnél
a fizikai unió origója a bemenet; teljes vászonnál az egyenletes belső skálát és
letterboxot is vissza kell képezni. Ne nyújts külön tengelyenként, ne duplázd a cropot.

3. B — időzítés: OFFLINE PASS; felvételes elfogadás PENDING
Az intervallumütemező nem lett átírva. Régi háromrégiós tesztek plusz8 új1/2régiós
óra-teszt L=0/500/2000/5000 értékekkel;5ms tick mellett ismert3,3ms kerekítési késés.
Késői/fordított válasz, lejárat, eltűnés, forrásvesztés, módváltás megtartott tesztek.
350ms mock szolgáltatású streamer replay: mindkét verzió12/12,12service/9backend/3cache,
0eldobás; ez NEM tényleges OBS-paintmérés.
A felhasználó most nem vállalta új felvétel kezelését. L0 ésL2000 mérhető onset/clear
mintaszám egyaránt0. Nincs kitalált medián/p95/max vagy <=100ms sikerállítás.
A meglévő04-39-20.mp4:92,4167s,1920x1080,60fps;5képkocka kivonatolva, közülük2
megtekintve. Eltolt magyar maszk/szöveg és látható angol igazolható tünet; pontos
ok/időeltérés marker és OBS-geometria nélkül nem számszerűsíthető. Privát képet/szöveget
nem másoltunk nyilvános csomagba. Saját dev marker-fixture opcionálisan készen áll,
de bypassolja OCR/fordítást: csak ütemezés/transport próba, nem valós pipeline-latencia.

4. C — natív hiba: reprodukált teszt-élettartam javítva; általánosítás korlátozott
Előtte: eredeti262 és csökkentett4node 0xC0000005. Natív stack:
QtWidgets.pyd+0x9f99 -> Shiboken::BindingManager::runDeletionInMainThread -> Python
finalizer/pending call. RAX=0xfeeefeeefeeefeee felszabadított natív memória mintázat.
Az utolsó Python Event.wait nem bizonyította a Google/hálózat/COM okozati szerepét.
A teszt szülő nélküli QWidget tulajdonost és ablakfát hagyott el; későbbi nem-GUI
GC indította a natív törlést. A teszt most erősen tartja a tulajdonost, lezárja a
hozzá tartozó dialógusokat, megvárja a munkaszálakat, GUI-szálon törli az owned
Operation objektumokat ÉS ablakfát, feldolgozza a DeferredDelete-ot, ellenőrzi a
natív érvénytelenséget. A működő alkalmazás main-je erősen tartja a MainWindow-t
app.exec és runtime.shutdown alatt; a teszt elhagyott gyökere ettől eltért.
Nincs globális GC-tiltás, sorrendcsere, skip/xfail, Qt-hiba-elnyomás, függőségcsere
vagy termékbeli Qt-könyvtárpatch. Pontos felszabadított C++ gyermekosztály nem azonosított.
Végleges friss ellenőrzések:
{json.dumps(latest,ensure_ascii=False,indent=2)}
További három külön50ciklusos regresszió: help/worker-GC/HWND-újralétrehozás,
natív bitmap/DC lezárás, aktív mock OCR+HTTP/módváltás/Stop/forrásvesztés/shutdown.
Az első teljes kapu:468PASS/1FAIL458,68s az ÚJ USER-erőforrásszámlálásnál;
nem natív abort. A20ms pumpa önmagában nem oldotta meg:15GDI,38->64USER.
Az owned parentless Operation GUI-törlés pótlása után ugyanaz50ciklus15GDI/36USER
végig állandó. Határ+12 és warm-up változatlan, plusz régi/új HWND megszűnési assert.
A korábbi USER-növekedés pontos natív típusa nincs feltérképezve; komponens- és
prefixpróbák között is volt szórás. Ezért ne állíts minden Windows/Qt leaket kijavítottnak.
Auditkorlát: WindowsOCR.close a loopot zárja; engine ref nincs explicit nullázva
CoUninitialize előtt. Történeti trigger valódi OCR nélkül is hibázott, tehát nem COM
bizonyított ok; a réteg érintetlen. Google tesztdriverek folyamatszintű daemonjai
nem kaptak új teardown-t, mert nem bizonyultak okozónak; nem állítjuk, hogy minden
tesztdaemon kilépett. A valóban owned runtime-munkaszálak join-ját a tesztek ellenőrzik.
Részletes kezdeti/korrigált kísérletek, stack és időkeretek: C-runs.json,C-root-cause.txt.

5. D — stabilitás és sebesség: részleges PASS; rövidfelirat/latencia cél nem teljesen igazolt
Változatlan a capture,OCR,stabilizer,glossary/fordító/router/cache,renderer,native_alpha,
settings kódja (byte-egyezés a2.4.7snapshottal). Nincs új OCR-tuning vagy hálózati mérés.
Valódi OCR-frame exact: háttér nélkül29/70, áttetsző55/70, fedett55/70 mindkét verzió.
False blank14/11/10 ->14/11/9; üres10/10, nyers tiszta80/80háttérenként;
ön-visszaolvasás0/100tiszta frame. Scripted48/48mindkét verzió,48service/24backend,
24cache;0hosszúfelirat-vesztés/stílus- vagy geometriavillogás. Üres törlés kb.222–262ms,
350msalatt. Nyers eseményeknél továbbra is vannak hiányok: háttér nélkül2/4 és6/12;
áttetsző baseline2/4,6/12 ->final3/4,9/12;fedett3/4,9/12mindkét oldalon.
Ez nem játékbeli hibátlansági állítás. Több felismert nyers esemény több szolgáltatáshívást
eredményezhet (raw40/20 ->44/22service/backend); nem rejtjük el a kihagyásokat.
200ms MOCK HTTP, valódi WGC/OCR, két páros futás,96esemény/futás:
{chr(10).join(latency)}
Összesített painted:baseline157/192,final158/192.250ms cadence:16/48 ->14/48;
500ms:45/48 ->48/48;1000/1500ms minden24/24mindkét futásban.
Cold p95 első pár+4,4%,második-2,5%;CPUcsökkent. Cache p95 második pár+12,8%,
ready-to-paint p95 is nőtt; nincs minden metrikára <=10% regressziómentesség bizonyítva.
Első pár79->80backend,második80->80; változatlan scripted workloadnál nincs többlethívás.
A User kimeneti út nem használja az új streamer-geometriát; ütemezési szórás ismert,
de ez nem ok a romló részmetrika elhallgatására. Teljes nyers adatok:summary.json,
*-pipeline.json,*-lifecycle.json és a páros módszerfájlok. További broad-tuning nem történt.

6. E — végső build/csomag
Teljes végleges tesztkapu: {package['full_tests']}PASS,0aktuális FAIL; scripts/build.py.
Fordítás PASS. A build.py ezt követően1-gyel zárt, mert a régi futó2.4.7 zárolta
a root _internal átnevezését. A felhasználó jóváhagyta a jelenlegi beállítások
mentését és a bezárást; utána a mentett Streamer/DeepL/L2000állapotot és a régi
folyamat hiányát megfigyeltük. Nem kattintottunk újabb Mentésre és nem írtuk át
a konfigurációt. A már sikeresen fordított csomag elhelyezését folytattuk, forrás-
változás vagy újabb teljes pytest nélkül; végül root/dist/release és csomagellenőrzés
sikeres. Pontos részletek:build-resume.json; az eredeti build-hibajelentés megmaradt.
Az első sikertelen kapu változatlanul megőrizve; ismétlés a fenti konkrét lezárási
javítás miatt. Összes429baseline-teszt megmaradt,+40új. Régi OBS-assert csak a
kifejezetten megváltozott egyenletes transzformáció/crop szerződéshez módosult;
méret-/transzformációtároló mockok a tényleges létrehozott forrásokat modellezik.
11localeés16főmodul forrás/frozen egyezés,relatív co_filename,DEV_BUILD=False,
updater/devmodul kizárva. EXE root/dist/release SHAegyezik; ZIPCRC és tiltott útvonal
ellenőrzés megtörtént. Nyilvános csomagban nincs .log,user_data,SQLite,devtool vagy
tesztfelvétel. CANDIDATE.txt tartalmazza az OBS-korlátot; részletes log csak itt a rootban.
Secret-hook4régi keyword falsepositive (UI-szöveg/credential-target); mind byte-szinten
a baselineban is létezett. Nem lett elhallgattatva allowlisttel, új secret finding nincs.
Külön F: frozen indulás/bezárás: {json.dumps(smoke,ensure_ascii=False)}
Az ablak/processz megszűnését ellenőriztük; Sky nem adott process exit code-ot, ezért
arra nem állítunk0-t. Start nem lett megnyomva, éles fordító nem lett kipróbálva.
Környezet: {(Q/'environment.json').read_text(encoding='utf-8')}

EXE: {ROOT/'DragonLens.exe'}
Portable: {ROOT/'release/DragonLens-Desktop/DragonLens.exe'} + _internal
ZIP: {ROOT/'release/DragonLens-Desktop-Windows-x64.zip'}
EXE SHA256: {sha}
ZIP SHA256: {package['zip_sha256']}
Manifest: release/SHA256SUMS.txt
Rollback: .tools/previous-releases/2.4.7-before-2.4.8/DragonLens-Desktop és a megőrzött
matching_internal, ZIP,private-user-data. Baseline EXE3557a89fcaba12d973e71d3a1561f3f460ae4a85695dfdf5e09d1c050b51c3c8.
Forrásbaseline/diff/hashok,build/pytest,módszerek és nyers bizonyítékok:
.tools/native-verification/2.4.8/ (baseline-src,scope-final.json,source-diff.patch).
Minden új projekt-,temp-,cache- és buildírás F:-re ment scripts/f_env.ps1 mellett.
Nem publikáltunk/nem pusholtunk; GitHub-repó továbbra sincs megadva.

7. Következő szükséges kézi elfogadás — NE jelöld késznek bizonyíték nélkül
- Külön új engedély után valós OBS geometria:402 utáni payload elfogadás, méret/transform
  readback és kompozit pixel/maszk/alfa; az eredeti kijelölés megőrzésével.
- A felhasználó indít/leállít >=30fps felvételt L0 ésL2000 mellett, legalább20onset ÉS
  20clear mindkettőhöz; eseményenként signedoffset,medián,p95abs,max,hiány,framekvantálás.
  A <=100ms cél csak ezek után állítható. Szintetikus bypass és valósWGC/OCR külön jelölendő.
- Valódi Xbox/PS/borderless játék, tényleges stabilitás/hiányok, hang külön szinkronja.
- USER-erőforráskorlát és rövid250msfelirat/latenciaszórás ellenőrzése valós használatban;
  a fennmaradó natív és sebességbizonytalanságok lezárásáig ne legyen stabil kiadás.
Nincs további OBS-hálózati engedély most; nincs felvétel-/adásindítási engedély.
'''
path=ROOT/'CLAUDE_ATADASI_NAPLO_2.4.8.log';path.write_text(text,encoding='utf-8')
shutil.copy2(path,ROOT/'CLAUDE_ATADASI_NAPLO.log')
print(json.dumps(dict(log=str(path),full_tests=package['full_tests'],sha256=sha,release_ready=False),ensure_ascii=False))
