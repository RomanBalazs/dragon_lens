"""Generate an honest 2.2.1 handoff from whitelisted local verification reports."""
from pathlib import Path
import hashlib,json,re,sys
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.version import VERSION
if VERSION.startswith('2.3.'):
    import runpy
    runpy.run_path(str(root/'tools/dev/write_claude_23.py'),run_name='__main__')
    raise SystemExit()

def report(name):
    path=root/name
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
def compact(data,keys): return {k:data.get(k) for k in keys}
def pretty(data): return json.dumps(data,ensure_ascii=False,indent=2)
base='.tools/native-verification/'+VERSION+'/'
desktop=report('.tools/native-verification/2.2/desktop-results.json')
obs=report('.tools/native-verification/2.2/obs/obs-results.json')
live=report(base+'google-live.json') or report('.tools/native-verification/2.2.1/google-live.json')
compact_ui=report('.tools/native-verification/'+VERSION+'/compact-ui.json')
regions=report(base+'regions.json'); manual_regions=report(base+'manual-regions.json'); dialog_checks=report(base+'dialogs.json')
frozen=report(base+'frozen-startup.json'); dev=report(base+'frozen-dev-startup.json')
verification=report(base+'release-verification.json')
build=(root/('.tools/build-'+VERSION+'-user.log')).read_text(encoding='utf-8',errors='replace')
tests=re.findall(r'(\d+) passed',build); count=tests[-1] if tests else 'lásd pytest-jelentés'
with (root/'DragonLens.exe').open('rb') as handle: digest=hashlib.file_digest(handle,'sha256').hexdigest()
last=live.get('samples',[{}])[-1]
text=rf'''DRAGONLENS {VERSION} — CLAUDE ÁTADÁSI ÁLLAPOTNAPLÓ
2026. november 25. · Europe/Budapest
Fejlesztő: Dragon989 / DragonHU / Dragon989 Labs
Munkagyökér: {root}
User EXE SHA256: {digest}

A 2.2.2 továbbfejlesztése. A 2.2.3 a régió-gatinget, a HWND-azonosítást és a csatolt dialógusleírás szerinti felületet javítja. Ez a napló a korábbi átadást váltja.
A működő funkciót, a mockkal igazolt protokollt és a nem igazolt éles fordítást
külön kell kezelni. A Google hálózati próba nem volt sikeres fordítás.

1. KIADÁS ÉS INDÍTÁS

Windows x64, natív Qt Widgets, portable PyInstaller onedir. Külön Python vagy
Tesseract nem kell. Windows 11-en ellenőrzött. DragonLens.exe az _internal/
mappával együtt fut; a teljes ZIP-et kell kibontani. Nincs kódaláírás, SmartScreen
jelezhet. A SHA256SUMS.txt integritásellenőrzés, nem digitális aláírás.

DragonLens.exe                           a gyökérben, közvetlenül indítható
release/DragonLens-Desktop-Windows-x64.zip felhasználói csomag
release/dev/DragonLens-Desktop-Windows-x64.zip külön dev kiadás
release/SHA256SUMS.txt                    user EXE és ZIP hash
CLAUDE_ATADASI_NAPLO.log                  jelen átadás, a ZIP-ben is
README.md / VERIFY.md                    használat, ellenőrzési korlátok

Minden új projekt-/build-/temp-/cache-írás az F:-es munkagyökér alatt történt.
A runtime kód nem tartalmaz beégetett meghajtóútvonalat. Forrásban DRAGONLENS_ROOT,
frozen módban mindig az EXE melletti mappa a gyökér; a ROOT/HOME override nem
irányítja a portable app adatait máshova. A meglévő rendszer/Python/Windows vault
kezelése az OS-é, azt nem másoltuk át és nem töröltük. A korábbi forrás és kiadás
.tools/ alatt megőrzött. CLI kizárólag normál indulás vagy --tray; nincs user demo.

2. MEGMARADT TÖMÖR FŐABLAK ÉS TÁMOGATÁS

A főoldalon nincs QScrollArea vagy függőleges görgetősáv. Alap480x860 logikai px
100%-on; a képernyő elérhető magasságához igazodik, minimumát a tartalom számítja.
14px vízszintes margó,8px elemköz,32px gomb/legördülő,44px Start,110px régiólista.
Start alatt egy sorban egyenlő szélességű Támogatás és Hiba jelentése,8px közzel.
Az alsó státusz egysoros, hosszú szöveget elide-ol, teljes szöveg tooltipben és
accessibilityben. A külön Google-figyelmeztető sor nincs a főoldalon; a címke/súgó
megmaradt. A kulcshiány és hibák továbbra is az állapotsorban látszanak.

Az élő régiókártyák külön Részletek QDialogban maradtak meg: régió-dupla kattintás,
vagy Beállítások → Részletek. A pipeline és overlay rajzolása ettől függetlenül fut.
Nincs új fül. Az aktuális Qt-DPI natív folyamatokban100/125/150%-ra ellenőrzött,
a Windows rendszer skálázását nem módosítottuk. Minimum ablakkeret magassága:
{pretty(compact_ui)}

Támogatás: SupportDialog, magyar megadott szöveg, többi nyelv EN fallback,240x240
logikai px QR-hely, Bezárás/Esc. Saját QR nem volt csatolva; nincs generálás vagy
letöltés, a hiányzó QR helyén a kért szöveg áll. Későbbi saját asset helye:
dragonlens/assets/support/revolut_qr.png. Ez PNG-kivétel a .gitignore-ban, a build
az assets könyvtárral csomagolja; a prepare_assets csak jelenlétét ellenőrzi.

Hiba jelentése: build_info.SUPPORT_ISSUES_URL, alap üres, ezért letiltott, magyarázó
tooltippel. Nem settings.json mező. Buildhez DRAGONLENS_SUPPORT_ISSUES_URL adható,
vagy a build-konstans kitölthető; csak HTTPS, hitelesítési adat nélküli URL.
A runtime újra ellenőrzi, és kizárólag gombnyomásra QDesktopServices.openUrl-t hív.
Nem történt valódi böngészőnyitás, nyilvános repó továbbra sincs megadva.

2A. RÉGIÓ-GATING, ELŐNÉZET ÉS DIALÓGUSOK (2.2.3)

Diagnózis a módosítás előtt: UI process+title hash, amely Stop állapotban címváltozásnál
elveszett a window_choices-ból. Nem a WGC bizonyult rossznak. source_state.evaluate
külön ad gomb-/diagnosztikai okokat: no_source, hwnd_missing, window_minimized,
window_hidden, no_frame_yet, capture_error, region_limit_reached, select_region.
A még nem kért előnézet nem tiltja a látható, érvényes HWND-n a Hozzáadást.
A Snapshot UI-adapter a meglévő WindowCapture osztályt hívja munkaszálon, 3s UI-deadline-nal.
Friss aktív pipeline-frame újrahasználható. Timeout után a Frissítés új próbát enged.
Az ok tooltipben, Részletekben és percenként deduplikált WARNING-ban, ismétlésszámmal.
Log csak folyamatnév és biztonságos WGC-kód, nem ablakcím vagy nyers kivétel.

Az új rekord HWND/PID mezőket tárol a meglévő window_sources rekordban. A source-id
stabil marad; cím és ablakméret változása nem töröl régiót. Legacy explicit újraválasztás
megtarthatja a kiválasztott régi régiókat. Nincs automatikus másik HWND-re ugrás,
és nincs automatikus ablak-visszaállítás. Minimalizált/rejtett/bezárt ablaknál a Start
nem indul, a meglévő runtime hibaága elrejti az overlayt.

Régióelőnézet: a forrás kliens-területére pozicionált QDialog, WGC-kép a háttérben,
rajzolás, húzás, élek/sarkok; 100ms pozíciókövetés. Enter ment, Esc sem új régiót,
sem félkész koordinátát nem ment. Nulla kliensméretnél elveti a szerkesztést.
A szülő MainWindow-t korábban a RegionEditor eldobta; most valódi tulajdonos,
így a modalitás és a billentyűfókusz helyes. A védett capture/pipeline/OCR/fordító
modulok változatlanok, a windows.py azonosítósegédje és a GUI módosult.

A felhasználó külön kérte a törlés Ctrl+Z visszavonását: egy szint, csak munkamenetben.
A legutóbbi törlés visszaállítható, ha az eredeti id/hely még szabad és nincs 3 régió;
másik törlés felülírja az egyetlen visszavonási rekordot. Nincs új főoldali gomb.

A főablak teljes keretét a munkaterületre igazítja; rövid képernyőn a régiólista
belső magassága csökken, a Start/állapot/gombok megmaradnak. A dialógusok
640x820 /640x760 alap, 560x600 minimum a képernyő korlátjával, max90% kliensméret.
Érvényes hely/méret ui.dialog_geometry, képernyőn kívüli mentést nem állít vissza.
Beállítások két fő csoportban, szóközök/rugalmas mezők, Mentés/Teszt80px;
LLM/Azure részletek és szótár/napló lenyitható, új tab nincs. A kezdeti, összecsukott
állapot100/125/150%-on sáv nélkül fér. Kibontott kiegészítőknél belső scroll lehetséges,
az alsó gombsor mindig kívül van rajta. 150%-on a Settings kisebb logikai betűt használ.

Stílus: ajánlott telepített fontok a QFontComboBox elején, hat súly, külön italic,
négy slider+szám (8..120px,0..8px,0..100%,.40..1.00), szinkron mindkét irányban.
Cover opacity100 zárt, WGC mód választó zárt. Swatch+HEX, invalid HEX nem mentődik,
piros kerettel. 150px valódi renderelő előnézet, 50ms összefogott frissítés;
Mentés flush, Mégse eredeti stílus/arány/override. A bold migrálódik400/700-ra,
hiányzó weight400, invalid outline/ratio alapra áll, eredeti JSON-backup megmarad.

Natív és kézi ellenőrzés:
{pretty(regions)}
{pretty(manual_regions)}
Dialógusok:
{pretty(dialog_checks)}
A kézi CUA-próba a saját Qt-forráson és az ellenőrzött Brave-ablakon húzott és
Enterrel mentett régiót. Browser címet, URL-t, tartalmat nem exportál a jelentés.
A korábbi parent nélküli editorban a helper nem tudott vezérelni; a parent/fókusz
javítása után mindkét próba sikeres. Ez régiópróba, nem élő fordításmérés.

3. A MEGMARADT 2.2 PIPELINE

Egyoldalas főablak, Stílus és Beállítások dialógus, tálca, 11 UI-/célnyelv,
magyar első, Windows UI-nyelv szerinti auto, arab RTL. Egyes új üzenetek a nem
magyar/angol nyelveken angol fallbackkal jelennek meg; a JSON-kulcskészlet teljes.
Az autostart és bezárás utáni tálcán maradás új telepítésben KI.

Alap rögzítés: explicit HWND Windows Graphics Capture (windows-capture 2.0.1),
csak a kiválasztott ablak kliens-területe. Nincs monitoros alpha-rejtés vagy
capture_guard ezen az úton, a külön HWND overlay nincs a nyers képben.
Forrásválasztás látható folyamat+cím listából, nem platformprofil szerinti keresés.
A kiválasztás HWND+PID+folyamat alapján élő; címsor csak megjelenítéshez mentett.
Eltűnt HWND helyett nem választ másikat, még azonos címmel/folyamattal sem.
Régi rekord megmarad, de a felhasználónak explicit újra kell választania a forrást. Minimalizálás/bezárás/
nem rögzíthetőség esetén overlay elrejtés, státusz és újrakeresés.

Alternatíva DXcam 0.3.0 DXGI monitor capture. Tartós EDD interface-ID alapú
monitorazonosító, leválasztott monitor rekordja megmarad. Monitoronként és
ablakforrásonként legfeljebb 3 régió, relatív koordinátákkal, külön mentett listák.
Régiószerkesztő: húzás/élek/sarkok, Enter ment, Esc elvet, Ctrl+Alt+E.
Xbox/egyéb új régió alsó20%, PS22%. Módváltás csak Stop és bezárt editor mellett.
Monitor mód: alpha=0/UI-ack/DwmFlush/friss DXGI frame/finally restore; lassú vagy
nem igazolt ciklus figyelmeztet, nincs csendes Nem takar váltás. Saját overlay
visszaolvasásának gyanúja elrejti az érintett overlayt. A rejtés két frame-en
belüli befejezése minden terhelésnél nem garantált, OBS-ben villanás lehet.

Windows OCR az elsődleges, Tesseract az angol tartalék. A forrásnyelvek telepített
Windows OCR-csomag szerint engedélyezettek. OCRResult sorszintű határokkal;
Windows esetén szóhatárok uniója, Tesseract image_to_data sorcsoportok.
A preprocess scale/border és Windows OCR maximumméret visszaszámolt.
Takarás sorszintű doboz +4 fizikai px, alpha1, a régió többi része átlátszó.
WGC csak Takar, monitorban kézzel Nem takar is. Nincs SetWindowDisplayAffinity.
OBS-hez Display Capture kell, Window/Game Capture nem tartalmazza a külön overlayt.
Nincs Browser Source, localhost szerver, OBS WebSocket vagy WebView.

N=2 stabilizálás, N=1 csak kísérleti kapcsolóval; alap .2s mintavétel (.1..1).
96x32 RGB BLAKE2 crop hash: változatlan kép nem hív új OCR-t, tárolt szöveggel
új mintát stabilizálhat. Régiónként latest job, epoch/generáció ellenőrzi az
elavult válaszokat. Glossary pre/post, SQLite WAL/NORMAL ahol elérhető, rövid
1024 elemű memória-LRU, single-flight azonos cache-kulcsokra. Régi Google/DeepL
cache-kulcsok kompatibilisek. LLM cache-ben URL/modell/preset is szerepel.
A cache újraépíthető; OS/áramhiba a legutolsó WAL/NORMAL bejegyzést elveszítheti.

Játékstílus alapból BE: háttér szél-medián, Lab ΔE szerinti fő szövegszín,
körvonalgyűrű, sor magasság*arány méret (új alap .6, .4..1.), becsült vastagság. 3 azonos becslés,
max1Hz, csak RAM-ban. Nem ismeri fel az eredeti fontot és nem inpainting.
Kézi stílus felülír; Visszaállítás játékstílusra visszaenged, Mégse visszaállít.
Részletek: capture/OCR/stabilizálás/fordítás/render ms. Render szoftveres paint,
nem fotonidő; latency_ms nem hang-/játék-end-to-end mérés.

4. MEGMARADT GOOGLE PUBLIKUS TRANSZPORT

Saját új modul: dragonlens/google_public.py. A régi deep-translator HTML és JSON
közötti átváltás megszűnt, deep-translator kikerült a runtime függőségekből.
Egy konfigurálható HTTPS végpont, egy persistent requests.Session, egy worker.
Alap URL a korábbi DragonLens saját JSON-útjának címe; nincs rejtett másik cím,
redirect követése tiltott. Beállítás: google_public_endpoint, szerkeszthető a
Beállításokban. URL-ben felhasználó/jelszó/query/fragment nem engedélyezett.

Egyszerre1 kérés, legalább1.0s kezdési időköz, 3s kapcsolat +5s olvasás timeout.
Legfeljebb4000 karakter kérésenként, nagyobb szöveg whitespace-közeli darabolással.
Rövid40ms gyűjtési ablak, azonos endpoint/nyelvpár batch UUID-jelölővel, ha elfér.
A jelölő pontos száma és minden rész nem üres volta kötelező; hibás szétválasztásnál
külön soros kérések, ugyanazzal a pacinggel és backoffal. Változó OCR-idők miatt nem
minden, egy capture-tickből eredő régió jut feltétlenül ugyanabba a batch-be.

A latest ROI-mailbox mellett is_current callback ellenőriz küldés előtt, pacing
után és válaszátadás előtt. A már elküldött HTTP-hívás nem szakítható meg azonnal,
de az elavult válasz sem cache-be, sem overlayre nem kerül. A még el nem küldött
régi sor kimarad, és nem fogyaszt kérést. Három fordítóworker megmaradt a többi
szolgáltatóhoz; a Google publikus driver ezeket sorosítja/batch-eli.

403 vagy429 MINDEN tényleges hibás kérés után 60/300/900s backoff; siker reseteli.
Ez alatt nincs hálózati hívás. A státusz rövid okkal másodperces visszaszámlálást ad.
Timeout és hálózati hiba külön ok, nem kezeljük 429-ként. Két egymást követő hiba:
„A Google most nem válaszol. Adj meg Google Cloud- vagy DeepL-kulcsot.”
A kézzel választott fordító nem változik. Egy batch egy hibát számol, a backoff
helyi elutasítása nem új HTTP-hiba. A meglévő per-signature60s naplólimit és
ismétlésszám marad, nincs nyers felirat, válaszbody, kivétel-URL vagy kulcs a logban.
Hibánál a Részletek a legutolsó tényleges HTTP-kérés idejét is mutatja; a cooldown
elutasítás nem írja ezt felül egy félrevezető0ms hálózati méréssel.

5. KÉZI VÁLASZTÁS, CLOUD ÉS AUTO

Kulcs nélkül Google publikus az alap. Cloud-kulcs esetén új/nem kifejezett
választásnál Google Cloud az elsődleges; [HIVATALOS][KULCS SZÜKSÉGES]. Kifejezetten
kiválasztott publikus Google megmarad. Cloud Basic v2 változatlan hivatalos út,
kulcs csak Credential Managerből, hitelesítési fejlécben. Nincs éles kulcsos mérés.

A felhasználó külön pontosította: kizárólag a FŐKÉPERNYŐN KIVÁLASZTOTT Auto
válthat szolgáltatót. Kézzel választott Google/Cloud/DeepL/Microsoft/LLM nem vált.
Auto alaplánc: rendelkezésre álló Cloud, majd Google publikus. Két hiba után
léphet tovább. A fizetős automatizmus alapból KI: allow_paid_auto=False.
A Beállítások „Fizetős szolgáltatók automatikus használata” kapcsolója bővíti
DeepL/Microsoft/LLM irányba. Konzervatívan minden DeepL- és LLM-preset külön
engedélyezést kér az Auto-lánchoz. Ez nem pénzügyi limit, Cloud is számlázhat
keret felett. Kulcs mentése önmagában nem indít/aktivál fizetős szolgáltatót.
A 2.2.0 nem kifejezetten kiválasztott paid-defaultját migráció visszateszi Google-re;
a kifejezett kézi választásokat megőrzi. A régi fallback_backend JSON-mezőt
kompatibilitásból olvassa, de az új láncot nem vezérli, nincs ilyen régi UI-választó.

DeepL/Microsoft/egyesített LLM transzport megmaradt, szolgáltatónként max3 kérés és
3 kizárólagosan lease-elt Session. LLM preset OpenAI/Gemini/Groq/OpenRouter/Ollama.
A Gemini API-preset nem Gemini-másolás: kizárólag az egységes API-kódút része.
Nincs clipboard/Gemini-copy mód és nincs böngésző-automatizálás a programban.
Kulcs nélkül az LLM-sor „Nincs beállítva – nem aktív”, nem választható; ha egy régi
mentés mégis kijelöli, Start tiltott és magyarázat látszik. Helyi Ollama kulcs nélkül
választható. LLM-beállításban külön számlázási/költségkorlát figyelmeztetés van.
A Teszt 200 sikert vagy HTTP-kódos, rövid, sanitizált hibát mutat; a Teszt is API-hívás.

Kulcs-target: Dragon989.DragonLens.DeepL/GoogleCloud/Microsoft/LLM.<preset>.
Kulcs nem kerül JSON-ba, URL-be, naplóba vagy cache-be. A HTTP wire loggerek
WARNING szinten maradnak, akkor is, ha az app naplója DEBUG. Szótár nyelvpáronként,
user_data/glossary.<src>-<tgt>.txt, cache user_data/cache.sqlite3; mentés atomikus.
Nincs clear_after_sec vagy root data/cache.sqlite3 import.

6. LICENC ÉS FÜGGETLEN IMPLEMENTÁCIÓ

A LunaTranslator GPL-3.0 Google-modulját csak viselkedés megértésére néztük meg.
Nem került át kód, konstans, klienskulcs vagy szövegrész. Nem függőség. A publikus
URL/kérés a DragonLens korábbi saját transzportjából és önálló hálózati próbából
származik. A mostani élő válasz429; sikeres jelenlegi JSON-t nem állítunk.
A saját parser és batch protokoll sikerét mockok ellenőrzik.
Kutatás/forráslinkek: docs/GOOGLE_TRANSPORT_RESEARCH.md.

7. KONKRÉT ELLENŐRZÉSEK

Pytest: {count} sikeres. Régi pipeline-regressziók és új Google/Auto-tesztek.
A megszüntetett HTML-fallback és implicit szolgáltatóváltás tesztjeit új, az
aktuális specifikációhoz illő ellenőrzések váltják. Új kompakt UI/QR-hiány/HTTPS-séma/üres repó gomb és DPI-gombgeometria tesztelt. Egy endpoint/Session,
fragmentumok, helyes/hibás batch, sorosság/pacing,4000 cap,403/429 cooldown,
60/300/900, dedup, két hibánál kézi választás megőrzése, explicit Auto/paid-kapu,
mentett nem kiválasztott LLM mellett nulla OpenAI-kérés, Cloud-default,
HTTP200/403/429/500 Teszt-kimenet, elavult munka nem megy hálózatra/cache-be tesztelt.

KORÁBBI 2.2.1 ÉLES HÁLÓZATI PRÓBA (most nem ismételtük; a fordítók nem változtak):
{pretty(compact(live,('version','real_network','real_wgc','real_windows_ocr','duration_sec','http_calls','errors','successful_regions','translation_acceptance_passed','no_silent_stop','paid_api_used')))}
Utolsó státusz és Részletek:
{pretty(compact(last,('elapsed_sec','status_text','backoff_sec','http_calls','regions')))}
A futás65.3s, két429, nulla sikeres fordítás. Első kérés után60s cooldown,
második után300s, a státuszban a kulcsot kérő mondattal. Nem csendes leállás.
A sikeres folyamatos Google-fordítás elfogadási pontja NEM TELJESÜLT ezen a hálózaton.
Jelentés és a korábbi app-tartalomkép: .tools/native-verification/2.2.1/google-live.json,
google-live-details.png. A képen a saját tesztablak szövege van, nem privát böngésző.

WGC/OCR/Qt regresszió, determinisztikus tesztfordító, nem valódi hálózat:
{pretty(compact(desktop,('version','passed','guard_calls','first_three_subtitles_ms','visible_overlays','raw_english_under_cover','english_pixel_correlations','english_covered')))}
Ez a szintetikus mérés nem1.5s keyed latency-bizonyíték, akkor sem ha1500ms alatt van.

OBS Display Capture szintetikus regresszió:
{pretty(compact(obs,('version','passed','frames','resolution','native_overlay_pixel_correlation','original_english_pixel_correlation','original_english_covered','capture_mode','hiding_cycle','translation_transport')))}
Külön portable OBS --multi tesztpéldány, stream/mikrofon/WebSocket nélkül.
A felhasználó másik OBS-éhez nem nyúlt. Rövid teszt-MKV lezáratlansági FFmpeg
figyelmeztetést adhat, a képkockák dekódolhatók. Nem valódi Xbox/PS-próba.

User frozen startup:
{pretty(compact(frozen,('version','passed','sha256','dev_build','updater_module_absent','native_window_visible','responsive','temp_beside_exe','override_ignored')))}
Dev frozen startup:
{pretty(compact(dev,('version','passed','sha256','dev_build','updater_module_absent','native_window_visible','responsive','temp_beside_exe','override_ignored')))}
Forrás/EXE megfelelés:
{pretty(verification)}
A finalizer a Google-modul kódját is bytecode-szinten a forráshoz hasonlítja,
ZIP CRC-t és a csomagolt log egyezését ellenőrzi; SHA256SUMS a ZIP mellett.
A korábbi2.2.0 frozen Start/cached háromrégiós próba történeti bizonyíték;
a mostani{VERSION} frozen natív startup és modulazonosság külön ellenőrzés.

8. NYILVÁNOS REPÓ, DEV-KAPU, FOLYTATÁS

A version.py az egyetlen szoftververzió-forrás. build_info.py a buildkor generált
DEV_BUILD, utána visszaállFalse-ra. User PYZ nem tartalmazza updates modult;
a DRAGONLENS_DEV környezet utólag nem kapcsolhatja be. Dev kiadás tartalmazza.
Nincs megadott GitHub-repó, nincs publikálás és éles frissítéspróba. A meglévő
updater publikus Releases API/SemVer/SHA256/ZIP-útvonal-védelem/külön segédprogram,
visszaállítható csere; teljes automatikus egészségügyi rollback nincs.

.gitignore kizárja a runtime/tool/venv/build/dist/release/user_data/log/SQLite,
EXE/font/PNG/ICO binárisokat. A dev eszközök tools/dev alatt, nem a user buildben.
Detect-secrets helyi pinelt F:-s hook; nincs általános secret-kivétel. Szándékos
hibás dummy URL-ek célzott tesztallowlistet kapnak. Valódi kulcsot nem olvasunk
ki jelentésbe és nem exportálunk. A repository-ellenőrzés Git-eligible forrásokat
vizsgál, nem a felhasználó privát runtime adatait.

NEM IGAZOLT: sikeres folyamatos publikus Google (429), kulcsos Google Cloud/DeepL
valódi hálózati1.5s, valódi Xbox/PS Remote Play, HDR/rotáció/multi-GPU minden
kombinációja, éles GitHub csere. A felhasználónak nincs Cloud/DeepL-kulcsa és kérte,
hogy ez maradjon nem igazolt. Xbox app nem tölt be, PS nem indítható. A korábbi
2.2-es Brave-fordításpróbát URL-biztonsági ellenőrzés állította meg; nem került
megkerülésre. A mostani2.2.3 kézi Brave-próba ellenőrzött ablakkal kizárólag
WGC-előnézetet, régiórajzolást és mentést igazolt, fordítási kérés nélkül. A stílusbecslés textúrált háttérnél látható
dobozt hagyhat; apró crop-változás hash-ben elveszhet. Exkluzív fullscreen,
secure desktop vagy DRM/capture-tiltott ablak nem támogatott cél. Nincs singleton,
több példány monitoros overlay-visszaolvasása külön korlát.

Fő új kód: source_state.py gating/preview; ui_controls.py dialog-geometry/mezők;
desktop_ui.py HWND-választás/gombok/undo; region_editor.py képes rajzolás és tulajdonos;
windows.py HWND+PID; settings.py migráció/UI-blokk; dialogs.py csúszkák/formok.
Új teszt: tests/test_source_223.py; tools/dev/verify_regions_223.py és verify_dialogs_223.py.

Parancsok a checkoutban:
  . .\scripts\f_env.ps1
  .\.venv\Scripts\python.exe -m pytest tests -q
  .\.venv\Scripts\python.exe tools\dev\verify_google_live_221.py
  .\.venv\Scripts\python.exe tools\dev\verify_desktop_22.py
  .\build.ps1
Dev build: DRAGONLENS_DEV=1. User:0 vagy hiányzó jelző. Minden írás a checkoutban.
Ne másolj LunaTranslator-kódot, ne hozz vissza böngészős/clipboard módot,
rejtett alternatív végpontot, implicit paid-defaultot vagy csendes módváltást.
'''
(root/'CLAUDE_ATADASI_NAPLO.log').write_text(text,encoding='utf-8')
print(root/'CLAUDE_ATADASI_NAPLO.log')
