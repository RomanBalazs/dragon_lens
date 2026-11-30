"""Refresh verification notes using the final native streamer observations."""
from pathlib import Path
import json,shutil
root=Path(__file__).resolve().parents[2]; qa=root/'.tools/native-verification/2.3.0'
archive=root/'.tools/previous-release-notes'; archive.mkdir(parents=True,exist_ok=True)
for name in ('VERIFY.md','CLAUDE_ATADASI_NAPLO.log'):
    target=archive/('2.2.3-'+name)
    if not target.exists(): shutil.copy2(root/name,target)
rows=[]
for name in ('result.json','result-fixed.json'):
    report=json.loads((qa/'obs'/name).read_text(encoding='utf-8'))
    rows.append(f"- **{report.get('output_size','regions')}**: {report['frames']} képkocka, {report['fps']:.0f} FPS; kimenet mintavételtől: "+', '.join(f"{r['latency_ms']:.0f}" for r in report['native']['output'])+' ms; OBS-váltási eltérés: '+', '.join(f"{r['delta_ms']:.1f}" for r in report['transitions'])+' ms. Visszaállítás: '+str(report['original_obs_config_restored'])+'.')
text='''# DragonLens 2.3.0 ellenőrzési állapot

2026. november 25. · Windows 11 x64 · elsődleges kijelző 1920×1080, 125%, 60 Hz.

## Automatikus és natív próbák

- 157 automatizált teszt: a korábbi 142 regresszió és 15 új Streamer-teszt.
- Mockolt órával capture_ts + L pontos határidő; L=0/5000, hibás érték helyreáll;
  független régiók, egy függő elem/régió, generációcsere, késleltetett üres törlés,
  túllépés és azonnali késői megjelenés. A p95+300ms ajánlás nem módosítja L-t.
- A két tab ugyanazt a nyelv-/fordító-/régióvezérlést használja; ui.mode mentődik.
  A helyi overlay nem kapja meg a kimeneti késleltetést.
- QImage ellenőrzés: a kimeneti régió alpha255, az üres 1080p vászon alpha0;
  a felirat a kijelölt régióban marad. Valódi OBS Window Capture mindkét méretben
  megőrizte a feliratot; 1080p-ben a játék fölötti átlátszó részek is működtek.
- Mindkét tab natív, 100/125/150% tényleges DPR-rel: Start és státusz látszik,
  a teljes keret a munkaterületen, főoldali görgetés nincs. 150%-on a régiólista
  31 logikai px-re zsugorodik a Streamer nézetben, belső görgetéssel.
  Bizonyíték: `.tools/native-verification/2.3.0/layout.json` és képek.
- Beállítások és Stílus alapnézet 100/125/150% DPR: nincs belső görgetősáv,
  az alsó gombok és a teljes keret látszanak. Az új kimenetméret-sorhoz az
  Általános űrlap sorköze 2px. Bizonyíték: `2.3.0/dialogs.json`.
- A meglévő WGC, DXGI-visszaolvasási védelem és háromrégiós pipeline-próba a
  build során újraellenőrzött. A Streamer kimenet is része a monitoros guardnak.
  Külön, valódi DXGI/Windows OCR-próbában mind a négy rejtett minta az angol
  forrást adta, a magyar kimenet utána visszaállt. Rejtési idő 24–53ms; egy
  `capture_guard_slow` figyelmeztetés. Bizonyíték: `2.3.0/output-guard.json`.

## Valódi OBS-felvétel, csak saját tesztablak

A felhasználó engedélyezte az elkülönített OBS-teszt konfigurálását, csak felvételt,
az eredeti állapot visszaállításával. Két valódi Window Capture/WGC forrás:
szintetikus játékablak + DragonLens Output. A játékforráson 4×500ms Render Delay,
L=2000ms. Sem stream, sem OBS WebSocket, sem Browser Source, sem helyi szerver
nem indult. Mikrofon és asztali hang letiltva az elkülönített tesztprofilban.
A teljes portable OBS-config minden futás után bájtra azonosan visszaállt;
a külön felhasználói OBS profilját nem módosítottuk.

'''+ '\n'.join(rows)+'''

A soronkénti native paint, capture_ts és videó-képkockák nyers jelentése,
referenciaképek és MKV: `.tools/native-verification/2.3.0/obs/`.
A felismerés, WGC, Qt-overlay, SQLite és OBS valódi; a fordító szándékosan
determinisztikus saját tesztbackend, 80ms munkával. Ez a próba a szinkronizálást
méri, nem a hálózati szolgáltató sebességét. Nem valódi Xbox/PS-játék.

Az OBS-jelenet képkockánkénti elemzése a színes játékjel váltását és a fordított
felirat pixeleit hasonlítja össze. A 400ms tűrés a szintetikus próba előre megadott
ellenőrzési küszöbe, nem termékgarancia. A maradó eltérés dokumentált; nincs
képkockára pontos szinkron állítva. A termék monoton órája ezen a gépen kb.15,625ms,
az OBS-videó időfelbontása 33,3ms. Fizikai monitorfény nem volt mérve.
A fix vászon első futásában a natív rajzolás 47–78ms többletet okozott, egy OBS-eltérés
400ms volt, ezért a próba elbukott. A felirat képe most már az elkészülésekor előre
raszterizálódik; a határidőnél csak a kép kirajzolása történik. A végleges ismétlés
azonos küszöbbel sikerült. Az első, statikus fájlméretre váró futás timeoutja és a
korábbi sikertelen 1080p-próba szintén megmaradt a futásmappákban.

## Korábbi valódi hálózati próba

A `CLAUDE_FORDITASI_SEBESSEG_TESZT.log` a 2.2.3 mérése: DeepL Free 0,885s,
Google publikus 1,788s, Auto→Google 0,694s teljes Qt→Qt medián, három minta/mód.
Mind a 9 HTTP-hívás 200; három cache-találat külön mérve. Auto meleg Google-sessiont
és ismételt mondatokat használt, ezért nem független motor-rangsor. A 2.3 alatt
ezt a hálózati mérést nem ismételtük; nem SLA. A korábbi 2.2.1-es 429-próba
történeti adat, nem írja felül a 2.2.3 későbbi sikeres hálózati mérését.

## Kiadás és korlátok

User/dev build külön, frozen startup, updaterkapu, forrás/frozen modulok egyezése,
SHA256 és ZIP CRC a kiadás lezárásakor ellenőrizve. Konkrét eredmények és hash:
`CLAUDE_ATADASI_NAPLO.log`, `release/SHA256SUMS.txt` és a 2.3.0 QA-mappa.
Valódi Xbox/PS Remote Play, játékhang-szinkron és élő stream nincs igazolva.
Nyilvános GitHub-repó, éles frissítés, saját Revolut QR és hibajelentő URL továbbra
sincs megadva. A szoftver saját működése semmit nem konfigurál az OBS-ben.
'''
(root/'VERIFY.md').write_text(text,encoding='utf-8')
