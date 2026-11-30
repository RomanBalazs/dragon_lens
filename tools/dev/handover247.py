"""Requested Claude handover from retained evidence; no live operations."""
from pathlib import Path
import sys,json,hashlib,re,importlib.metadata
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.7'
def read(name):
    path=QA/name
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
summary=read('summary.json');obs=read('obs-preview.json');a=read('A-report.json')
baseline=summary['latency']['baseline-pipeline'];final=summary['latency']['final-pipeline']
build=(QA/'build.txt').read_text(encoding='utf-8-sig') if (QA/'build.txt').exists() else ''
full=re.search(r'(?m)^\d+ passed in [^\r\n]+',build)
changed=[]
for folder in ('dragonlens','tests'):
    for path in sorted((ROOT/folder).rglob('*.py')):
        original=QA/'baseline-src'/path.relative_to(ROOT)
        if not original.exists() or original.read_bytes()!=path.read_bytes():changed.append(str(path.relative_to(ROOT)))
exe=ROOT/'DragonLens.exe';exe_hash=hashlib.sha256(exe.read_bytes()).hexdigest() if full and exe.exists() else 'PENDING BUILD'
lines=['DRAGONLENS 2.4.7 – CLAUDE ÁTADÁSI NAPLÓ','Dátum:2026-11-27 (Europe/Budapest)',
 'ÁLLAPOT: HORDOZHATÓ TESZTJELÖLT; NEM RELEASE-READY. A natív összeomlás nyitott P0.',
 'Nyilvános közzététel/push nem történt. Az összes új projekt-/ideiglenes/buildfájl F:-on, scripts/f_env.ps1 környezetben.',
 '', 'JELENLEGI MŰKÖDÉS',
 'Megmaradt a natív Qt Widgets UI, explicit Mentés,11 nyelv, Credential Manager,11 célnyelv, legfeljebb3 relatív ROI/forrás, régiószerkesztő és Ctrl+Z.',
 'Tiszta WGC ablakbemenet vagy DXGI monitorbemenet → Windows OCR (Tesseract tartalék) → stabilizátor → pre/post glossary →5 fordító/Auto →SQLite-cache →epoch/route-védett megjelenítés.',
 'Felhasználó: azonnali helyi felirat. Streamer: nincs helyi magyar szöveg/maszk; natív, monitorokon kívüli RGBA DragonLens Output, forrásintervallum+L ütemezéssel.',
 'OBS-opció meglévő WGC=2 ablakrögzítéssel, csak játékforrásra adott≤500ms-os Render Delay részekkel; nincs második kimeneti késleltetés.',
 'Google egy session,≥1s kérésköz, batching,60/300/900s cooldown/Retry-After és fizetős Auto opt-in változatlan. Nincs új szolgáltató/beállítás/dependency.',
 '', 'MÓDOSÍTÁSOK',
 'output_window.py: a QObject.destroyed jel a DIB/DC felületet GUI tulajdonos szálon zárja. Csak a felületet fogja a callback; nem tartja életben az ablakot.',
 'ocr.py: kizárólag üres első Windows OCR eredménynél, hiteles méretű/igazított világos vagy színes betűcsoportnál RGB élsimítást őrző háttérelnyomás. Legfeljebb2 extra OCR-olvasás gördülő500ms-onként/motor.',
 'A pozitív első eredmény érintetlen. Sötét/alacsony kontrasztú betűknél nincs kényszerített binarizálás. Koordináták változatlanok. A módszer korlátozott helyreállítás, nem általános OCR-megoldás.',
 'stabilizer.py: valódi blank megerősítése250→200ms, továbbra legalább2 friss olvasás; capture-időből számol, OCR/queue időt nem ad hozzá még egyszer.50ms sampling/75ms OCR gap változatlan.',
 'version.py:2.4.7. Meglévő blank-teszt szigorítva korábbi törlési határra;5 új OCR recovery és2 új50-ciklusos erőforrás/worker teszt.',
 'Production/módosított tesztfájlok:'+json.dumps(changed,ensure_ascii=False),
 'Új dev eszközök:'+json.dumps([str(p.relative_to(ROOT)) for p in sorted((ROOT/'tools/dev').glob('*247.py'))],ensure_ascii=False),
 '', 'A — FAIL, NYITOTT P0',
 'Kezdeti keret:12 alfolyamat (két célzott felület/lifecycle futással együtt),30percen belül. Utána csak A13 konkrét QtWidgets/worker-GC hipotézisre; nem lett újabb vak ismétlés.',
 'Történeti sorrend: test_streamer_246.py,test_streamer.py,test_native_pipeline.py,test_repair_244.py,test_stability_245.py,test_output_window.py,test_obs_ready.py,test_obs_help.py,test_google_public.py,test_save_232.py -q.',
 'Parancsok: .venv/Scripts/python.exe tools/dev/diagnose247.py <címke>; native_debug247.py <címke> --plain ugyanezt a pytest sorrendet futtatja helyi Windows Debug API/DbgHelp alatt.',
 'Pontos262 node ID:A01-historical-nodeids.json; környezet/időbélyeg/thread/Qt események:*events.jsonl; exitkódok/timeoutok:A-runs.json; teljes stderr külön fájlokban.',
 'Előtte:A01 PASS262,A03 0xC0000005,A04 PASS262. A02 hibás --plain launcher miatt rossz gyűjtés, kézzel leállítva; nem natív reprodukció és nem végső full-suite futás.',
 'Kisebb csoportok:A05 késői GUI+Google130 PASS; A06 korai GUI+Google139 PASS.',
 'Bizonyított külön hiba:A07 HWND törlése után a DIB/DC még élt (teszt FAILED). Javítás után A08 2 PASS:50 natív törlés +50 aktív OCR/fordítás route-váltás/Stop/source-loss/shutdown ciklus, worker-ek kilépnek, backendek saját szálon zárulnak.',
 'Javítás UTÁN kötelező3 friss történeti ismétlés:A09 PASS262;A10 ésA11 0xC0000005, a mockolt Google429 teszt Event.wait környezetében. Ez2/3 abort, a felületjavítás nem oldotta meg a P0-t.',
 'A12 kisebb, kényszerített worker-GC változat Google első tesztje ELŐTT is0xC0000005-t adott. Megbízható natív felső PC:QtWidgets.pyd+0x9f99; teljes szimbolikus natív verem/ok nincs. Ez instrumentált variáció, nem bizonyítja a történeti hibával azonos okot.',
 'A13 új hipotézis:Google/capture nélküli saját MainWindow+worker-GC50 ciklus PASS. Nem elegendő oksági bizonyíték, ezért nincs spekulatív fixture/production javítás. tests/conftest.py érintetlen.',
 'Audit:QApplication életben tartása a246 fixture-ben megmaradt; a célzott stresszben queued eredmények epoch/route után nem festenek vissza,7 worker kilép,OCR backend close saját létrehozó szálon. A Google-mockok/órafoltok pytest-monkeypatch által helyreállnak; az új recovery teszt csak saját monotonic aliasát patch-eli,nem a globális time modult.',
 'Nyitott auditnyom:WindowsOCR.close jelenleg az asyncio loopot zárja,az engine Python-referenciája a worker COM-uninitialize után is élhet a lokális backendben. A történeti csoport OCR-je túlnyomórészt mock,ezért ez nem igazolt ok;nem történt erre spekulatív módosítás. A Google teszt-driver daemon szálai is megmaradhatnak;a production globális driver/teszt-lifetime külön vizsgálandó,nem lett elhallgatva vagy átírva.',
 'Nincs skip,xfail,tesztsorrend-módosítás,figyelmeztetés-elnyomás vagy natív kivétel elnyelése. Nincs külső debugger/szimbólum letöltés vagy teljes processdump.',
 '', 'B — RÉSZLEGES: MÉRT JAVULÁS, OCR-KORLÁT MEGMARAD',
 'Azonos saját RGB/képkockák,3 mozgó háttér,színes beszélőjelölés,egy/két sor,101→102,tagadás,Go!/No!,ismétlések/blank;1 és3 ROI; valódi Windows OCR/WGC, mock200ms fordító. Nincs felhasználói párbeszéd/adat.',
 'Alap: megőrzött final2.4.6; source és tesztek:baseline-src, hashlista:baseline-source.json. Eredeti240 képkockás Windows-only mérés mellett illesztett AutoOCR-baseline is készült; mindkettő ugyanazt az eredményt adta.',
 'Bináris/gray jelöltek elutasítva: írásjelet/színes betűt rontottak. Csak az RGB-halo változat került be. A nyers mintákat és mindhárom jelölt eredményét megőriztem.',
 'Nyers OCR pontos feliratos képkockák/70:háttér nélkül2→29,áttetsző31→55,sötét31→55. Téves üres olvasás47→14,38→10,37→9. Valódi üres10/10 mindegyik feltételnél; tiszta forrás80/80 mindegyiknél,0/100% saját dekoráció mellett is tiszta.',
 'Rövid feliratok kis-/nagybetű- és egyéb OCR-hibái megmaradnak; nincs állítás hibamentes OCR-ről/pontos fontfelismerésről.',
 'Scriptelt zajos kontroll48/48 helyes esemény,0 téves eltűnés a hosszú változatlan feliratokon,1 szöveg/layout/stílus/elfogadott előfordulás,48 service és24 backend hívás,24 tényleges cache-hit; nincs duplikált backendkérés ugyanarra a változatlan előfordulásra.',
 'Raw visszajátszás pontos szöveggel festett eseményei:0/4→2/4(no background,1ROI),2/4→3/4(backed,1ROI),0/12→6/12(none,3ROI),6/12→9/12(backed,3ROI). Nem szűrtem ki a hibás/kihagyott rövid eseményeket.',
 'Blank→látható törlés:scripted222–258ms,raw224–322ms; valamennyi megfigyelt valódi blank≤350ms. Baseline scripted329–371ms,illesztett raw342–371ms (a korábbi245-adatos raw egy439ms-os esetét is külön megőriztem). A baseline none állapotban nem volt elfogadott látható szöveg,így ott nem állítottam blank-clear mérést. Detektálás/határ/paint timestamp a lifecycle JSON-ban külön.',
 'Páros96-eseményes latency corpus,200ms mock,0 éles HTTP:mindkettő96/96 OCR-exact,78 festett,18 elfogadott-de-nem-festett.500/1000/1500ms cadence24/24;250ms6/24 mindkettőben.',
 'Cache tényleges16 festett hit:p50/p95 '+str(baseline['cache'])+' → '+str(final['cache']),
 'Cold62 festett:p50/p95 '+str(baseline['cold'])+' → '+str(final['cold']),
 'Backend80 hívás ésmax3 párhuzamos mindkettőben. A kívánt warm flag nem számít cache-hitnek; csak a tényleges cache_hit adat.',
 'Normál pipeline CPU37.89→38.25s,wall31.34→31.53s,csúcs working set~298→296MB; a páros latency nem romlott10%-ot. Recovery nyers OCR probe CPU27.38→31.55s,wall48.51→49.38s,peak~192→193MB; több helyreállítás többlet CPU-t igényel.',
 'Raw lifecycle CPU~33.7→39.45s,peak~167→170MB; ez a korábban fel nem ismert események aktív feldolgozását is tartalmazza. Minden nyers CPU/wall/memóriaadat:*resources.json és summary.json.',
 'Történeti244 kontextus172/286ms cache,460/575ms cold; current cache-p50 még lassabb a történeti értéknél, a p95 javult. A külön régi/hardver-terhelési mérés nem az illesztett gate.',
 '350ms mock/1250ms kezdeti worker-hold Streamer replay:mindkettő12/12 kiválasztott,12 service,9 backend,3 cache,0 scheduler drop/expired; a scheduler nem OBS-paint igazolás. Onset felderítés és ütemezett capture_ts külön a raw eseményekben.',
 '', 'C1 — OFFLINE/NATÍV',
 '72 valódi offscreen layered HWND/WGC RGBA eset PASS:100/125/150%DPI ×1/2/3ROI ×region/1080p ×0/25/50/100% dekoráció. Fizikai méret,opaque RGB és teljes alpha egyezik,alpha0 a sorokon kívül,üres kimenet0.',
 '16 fake-clock eset,48 intervallum,L=0/500/2000/5000ms,[start+L,end+L),5ms tick késéskorláttal. Csak játékdelay,összegL,részek≤500;nem valós OBS szinkron.',
 'Friss DXGI source-feedback próba PASS,eredeti angol olvasható rejtés közben,magyar visszaáll;19–36ms rejtés,2 slow warning is megmaradt, nincs elhallgatva. WDA nincs.',
 'A történeti csoportok meglévő natív position/minimize/recreate/epoch/OBS mock lifecycle assertionjei megmaradtak. Valódi monitor kihúzás vagy Windows globális felbontásváltás nem történt.',
 '', 'C2 — ENGEDÉLYEZETT ELŐNÉZET RÉSZBEN PASS; TELJES ELFOGADÁS FÜGGŐBEN',
 'Külön aktuális felhasználói engedéllyel egy új tesztgyűjtemény készült; meglévő jelenethez/outputbeállításhoz nem nyúltam. Adás/felvétel indítás/leállítás nem történt.',
 'Egy localhost kapcsolat,57 soros kérés,38.219s,min~546ms kérésköz (≤2/s),0 providerhívás;kapcsolat lezárva,eredeti gyűjtemény/jelenet visszaállítva:'+str(obs.get('restored')),
 'Natív Output minden monitoron kívül,OBS method2,4×500ms csak játékforráson,outputon0 szűrő;L0 külön tesztforráson0 szűrő. Valódi PNG pixelek:angol game source pink0,magyar kompozit pink>0/white0,output külsőalpha0;üres kimenet teljesenalpha0;fordítás nélkül a kompozitban az eredeti fehér angol látszik.',
 'OBS PNG-k vizuálisan ellenőrizve:obs-L2000-n3-composite.png,obs-L0-empty-composite.png. Nem csak source-status alapján állítottam sikert.',
 'Dev próba lezárása után volt egy már törölt QObject-ra küldött hide() kivétel;ekkor OBS már visszaállt és a socket bezárt. Dev validity guard javítva,új éles kapcsolat/próba nem történt. Offline fixture első paintjének inicializálási NameErrorját is javítottam;ismételt2ROI3s startup/close PASS,exit0. Ezek dev-harness hibák,nem a történeti C0000005 javításai.',
 'NEM IGAZOLT:≥20 átmenet/L,≥30fps valós kompozit timing és≤100ms eltérés;OBS alatti HWND-újralétrehozás/fókusz/source-resize teljes mátrixa,2ROI és háttér/stílusvezérlők teljes élő mátrixa,igazi gameplay,Xbox/PS,élő fordítók és audio sync. Durva screenshotból nincs időzítési sikert állító adat.',
 'Következő kézi lépés:HU/EN útmutató:OBS_MANUAL_HU_EN.md;python tools/dev/fixture247.py --latency-ms 0 --regions 3 (ismétlés:--latency-ms 2000;ROI-szám:1/2/3). Felvételt kizárólag a felhasználó indíthat/leállíthat külön engedéllyel;≥30fps,legalább20 megjelenés/eltűnés mindkétL-nél,egyedi offsetek/max/kimaradások/képkocka-bizonytalanság és külön hangpróba.',
 '', 'BUILD / CSOMAG',
 'Teljes suite a meglévő scripts/build.py gate részeként egyszer a végleges forráson: '+(full.group(0) if full else 'PENDING'),
 'Build teljes kimenet:build.txt;nyers teljes pytest:pytest.txt;nem lett teszt kikapcsolva. Build előtt csak célzott futások történtek.',
 'EXE SHA256:'+exe_hash,
 'Új kimenetek:DragonLens.exe +_internal;release/DragonLens-Desktop/DragonLens.exe;release/DragonLens-Desktop-Windows-x64.zip;release/SHA256SUMS.txt.',
 'USER/DEV_BUILD=False,16 releváns frozen modul forrásegyezése,11 locale byte-egyezés,kizárt updater/devtools/user_data/logs,ZIP CRC/hash:package-verification.json (véglegesítés után).',
 'Offline fagyasztott startup/bezárás elkülönített F:.runtime/frozen247-ből:frozen-startup.json (ha nincs vagy pending,nem igazolt). Nincs Start/OBS/fordító használat az EXE smoke során.',
 'Rollback teljes2.4.6 csomag/ZIP/_internal/naplók:.tools/previous-releases/2.4.6-before-2.4.7;baseline EXE hash8a8bbe5dbac5ea9d6613e8c020c2f21086ecd8e3e24df337c52126ba35c0b952. Build saját archív eljárása is megmaradt.',
 'ZIP hash külső manifestben van,nem a ZIP saját naplójában (önhivatkozás elkerülése). Nincs publikálás vagy release-ready állítás.',
 '', 'ÖSSZES RÉSZLETES MÉRÉS ÉS KORLÁT:.tools/native-verification/2.4.7/summary.json,A-report.json,A-runs.json,obs-preview.json,output-matrix-*.json,package-verification.json.',
 'VÉGSŐ KIADÁSI BLOKKOLÓ: okságilag nem javított natív P0;teljesC2 időzítés/játék/audio elfogadás hiánya. Az összes teszt zöld eredménye sem oldja fel ezeket.']
smoke=read('frozen-startup.json')
if smoke:lines.append('EXE startup eredmény:'+json.dumps(smoke,ensure_ascii=False))
text='\n'.join(lines)+'\n'
(ROOT/'CLAUDE_ATADASI_NAPLO_2.4.7.log').write_text(text,encoding='utf-8')
(ROOT/'CLAUDE_ATADASI_NAPLO.log').write_text(text,encoding='utf-8')
print('Handover written;full suite='+str(bool(full))+';source files='+str(len(changed)))
