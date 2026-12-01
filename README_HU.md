# DragonLens — Valós idejű játékfordító

**Játssz a saját nyelveden. Streamelj a saját nyelveden.**

Windows x64 | v2.5.0-beta | Nyílt forráskód | MIT

A DragonLens egy valós idejű feliratfordító alkalmazás játékosok, streamerek és tartalomgyártók számára. Felismeri és lefordítja a képernyőn megjelenő feliratokat a játékfájlok módosítása nélkül.

## 🎬 Videóbemutató

Nézd meg a DragonLens működését játék közben!

[![DragonLens - Videóbemutató](https://img.youtube.com/vi/CwWpMg_CcmQ/maxresdefault.jpg)](https://youtu.be/CwWpMg_CcmQ)

## Főbb funkciók

- **Valós idejű fordítás** — Automatikus feliratfelismerés és fordítás.
- **User Mode** — A lefordított feliratok közvetlenül az eredeti tartalom felett jelennek meg.
- **Streamer Mode** — Különálló, átlátszó OBS-kimenet egykattintásos beállítással.
- **Több fordítási szolgáltató** — Google, DeepL, Microsoft és OpenAI-kompatibilis szolgáltatások.
- **Kettős OCR-motor** — Windows OCR és tartalék Tesseract motor.
- **Rugalmas képernyőrögzítés** — Ablak- és monitorrögzítés, legfeljebb három konfigurálható feliratrégióval.
- **Testreszabható feliratok** — Állítható megjelenés és pozíció.
- **Fordítási gyorsítótár és szótár** — Fordítások újrafelhasználása és egyéni kifejezések kezelése.
- **11 kezelőfelületi nyelv** — Többnyelvű asztali alkalmazás.
- **Automatikus frissítések** — Béta és stabil csatorna, visszaállítási lehetőséggel.
- **Portable alkalmazás** — Hagyományos telepítés nélkül használható.

## Letöltés és telepítés

1. Töltsd le a legfrissebb Windows x64 ZIP-csomagot a [GitHub Releases](https://github.com/RomanBalazs/dragon_lens/releases) oldalról.
2. Telepítsd a hivatalos [Microsoft Visual C++ x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) csomagot.
3. Csomagold ki a teljes ZIP-fájlt egy írható mappába.
4. Indítsd el a `DragonLens.exe` fájlt.

Az `_internal` mappának az EXE mellett kell maradnia.

**Célplatform:** Windows 11 x64. A tiszta rendszeren történő ellenőrzés még függőben van.

## Gyors kezdés

1. Kapcsold be a feliratokat a játékban.
2. Válaszd ki a User Mode vagy Streamer Mode üzemmódot.
3. Állítsd be a rögzítési forrást és a feliratrégiókat.
4. Válaszd ki a nyelveket és a fordítási szolgáltatót.
5. Mentsd a beállításokat, majd indítsd el a fordítást.

**Ajánlott:** Használj fehér játékbeli feliratokat sötét háttérrel a pontosabb szövegfelismerés érdekében.

## Nyilvános béta

A DragonLens jelenleg nyilvános béta verzióban érhető el. A fordítás pontossága, sebessége és kompatibilitása változhat. A tökéletes OBS-szinkronizáció és a feliratok teljes takarása nem garantált.

A szövegfelismerés helyileg történik, a felismert szöveg azonban továbbításra kerülhet a kiválasztott fordítási szolgáltatóhoz. Internetkapcsolat, API-kulcs vagy szolgáltatási díj szükséges lehet. A kiadási csomagok digitálisan aláíratlanok.

A műszaki részleteket a `BUILDING.md`, `SECURITY.md` és `RELEASE_NOTES.md` tartalmazza.

## Visszajelzés és támogatás

A hibákat és fejlesztési javaslatokat a [GitHub Issues](https://github.com/RomanBalazs/dragon_lens/issues) felületén jelezheted. API-kulcsokat és személyes adatokat ne ossz meg.

- **Fejlesztő:** Dragon989 Labs
- [Hivatalos weboldal](https://dragon989.hu/)
- [A projekt támogatása Revoluton keresztül](https://revolut.me/balzstl0y)

## Licenc

A DragonLens saját forráskódja MIT licenc alatt érhető el. A külső komponensekre azok eredeti licencei vonatkoznak. További részletek: `LICENSE`, `THIRD_PARTY_NOTICES.md` és `SOURCES.md`.
