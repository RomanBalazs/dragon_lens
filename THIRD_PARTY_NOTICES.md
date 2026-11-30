# Third-party software and notices

DragonLens original source: Copyright (c) 2026 Dragon989 / Dragon989 Labs, MIT
(see `LICENSE`). **MIT does not relicense any third-party component.** Original
copyrights, license texts, NOTICE files and exceptions remain authoritative.

This is an unpublished compliance candidate. **Binary distribution is blocked**
by the unresolved items in `licenses/COMPLIANCE.md`.

| Component | Observed version | Applicable license route / notices |
| --- | --- | --- |
| CPython | 3.13.17 (official PSF package) | PSF and historical/file-specific Python terms |
| Qt Base, SVG, ImageFormats, Translations | 6.12.0 | LGPL-3.0, with Qt third-party notices |
| PySide6 Essentials / Shiboken6 | 6.12.0 | LGPL-3.0 selected; original GPL/commercial alternatives retained |
| Mesa software OpenGL / LLVM | 11.2.2 / 3.6.2 | MIT / LLVM-NCSA and file-specific notices |
| Tesseract UB Mannheim | 5.4.0.20240606 | Apache-2.0 engine; linked OCR runtime also includes GPL/LGPL components |
| Leptonica | 1.84.1 | BSD-2-Clause |
| JBIG-KIT | 2.1 (pinned new MSVC build) | GPL-2.0-or-later, confirmed in original source headers |
| Historical OCR dependencies | Source-archive superset only | Actual shipped DLL membership is in the final native inventory; retained historical notices do not imply those DLLs are shipped |
| GCC runtimes | Per binary/static inventory | GPL runtime licenses with GCC Runtime Library Exception |
| Microsoft VC++ / UCRT | Independently installed x64 prerequisite | Not bundled; official Microsoft terms apply separately |
| OpenSSL | 3.5.9 (official PSF Python) | Apache-2.0 |
| SQLite | 3.50.4 (official PSF Python) | Public-domain dedication |
| NumPy / OpenBLAS | 2.5.5 / observed 0.3.34.237.2 | BSD and bundled compiler/runtime notices; exact vendor-wheel byte correspondence; GCC exception conditions assessed separately |
| OpenCV / Python wrapper | 5.1.0 / 5.1.0.95 | Apache-2.0 library, MIT wrapper, codec/IPP notices |
| OpenCV FFmpeg wrapper | 2026.10.0, FFmpeg source n9.0.2 | LGPL-2.1-or-later and OpenCV/libvpx/AOM/OpenH264 notices |
| Intel IPP ICV/IW | 2026.1.0 | Exact vendor EULA and third-party-programs notices, applying to Intel components only |
| Pillow | 13.0.0 | MIT-CMU and bundled codec notices |
| windows-capture / DXcam / comtypes / PyWinRT | Per package inventory | MIT and applicable Rust/crate/projection notices |
| Requests / pytesseract | Per package inventory | Apache-2.0 |
| Certifi | Per package inventory | MPL-2.0 certificate data / notices |
| Other Python modules and codecs | Per package/binary inventory | Individual license texts, not collectively MIT |
| PyInstaller bootloader | 6.22.3 | GPL-2.0-or-later with original bootloader exception |
| Inter, Orbitron, JetBrains Mono, Noto Sans Arabic/Devanagari | Font metadata | SIL OFL-1.1 and original copyrights |

This software is based in part on the work of the FreeType Team.
This software is based in part on the work of the Independent JPEG Group.

`licenses/native-inventory.json` lists every DLL/PYD/EXE, including the OCR ZIP
and nested updater payload, with hashes, imports, versions, origins, licenses
and unresolved statuses. `dependency-components.json` groups those entries.
Static dependencies/assets and source manifests extend that inventory.
`python-packages.json` includes build-environment packages too; it is not a list
of only the packages shipped in the EXE.

Original texts in the repository are under `licenses/upstream/`,
`licenses/python-packages/` and `licenses/fonts/`. Portable copies are under
`_internal/licenses/texts/`, indexed by original path, byte size and SHA256 in
`_internal/licenses/license-index.json`. Contents are preserved byte-for-byte;
short names avoid Windows updater path-length failures. Redundant deep
`.dist-info` license copies are relocated to those same texts; their original
metadata paths remain in the index. No notice content is discarded. RTF notices retain
their format. Keep the index and all texts. Read `SOURCES.md` in the repository
or `_internal/licenses/SOURCES.md` in the portable package for owner-hosted
source attachments and compatible library replacement/rebuilding.

References: [Qt licensing](https://doc.qt.io/qt-6.12/licensing.html),
[PySide licensing](https://doc.qt.io/qtforpython-6/licenses.html),
[Tesseract vendor](https://github.com/UB-Mannheim/tesseract/releases/tag/v5.4.0.20240606),
[JBIG-KIT author](https://www.cl.cam.ac.uk/~mgk25/jbigkit/),
[Microsoft redistribution](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution),
[FFmpeg build inputs](https://github.com/opencv/opencv_3rdparty/tree/11bef4e1575a7f3c1577e726c1d7845ea02bce45).

Windows system DLLs and OCR language packs are OS prerequisites, not bundled
payloads. OBS, 7-Zip, compilers, CI actions and test tools are external development
tools, not part of the portable application. The Google transport is the project's
own implementation; no LunaTranslator code was copied. No Qt, PySide6, Shiboken6
or Tesseract component was removed or replaced to evade licensing obligations.

## LC-03 targeted notice supplement

`licenses/LC03-mesa-11.2.2-runtime-notices.txt` and
`licenses/LC03-llvm-3.6.2-runtime-notices.txt` preserve a conservative set of
original runtime-source copyright/license comment bytes. They do not assert all
objects are linked. Original project notices, LLVM regex credits and LLVM MD5
source/header notices remain separately available. Generated Mesa Bison parser
skeleton additional permission is preserved with its GPL notice; it does not
relicense unrelated components. No endorsement by any upstream author is implied.

The Qt Network Public Suffix List's MPL-2.0 Source Code Form is included in the
complete `qtbase-everywhere-src-6.12.0.tar.xz` attachment (notably
`src/3rdparty/libpsl/`), with original MPL text and notices. Keep equivalent
anonymous access to the matching sources when distributing the binary; actual
publication/hosting is still pending approval. Qt and font notice routes are
unchanged. The supplemental MacPython recipe archive identifies build inputs but
does not contain its OpenBLAS submodule; a permissive source/rebuild duty is not
invented from that fact. The OB10 support-code notice closure is recorded in `licenses/OB10/OB10_STATUS.json`; exact MinGW/Winpthreads binary versions remain unidentified.


## OB10 – MinGW-w64 / Winpthreads notice-kiegészítés (2026-11-30)

Ez a kiegészítés a scipy_openblas64-0.3.34.237.2 Windows x64 ILP64 DLL-jére
vonatkozik. A DLL SHA256-értéke:
`4e39871015dc1470c682dc512497ee22cc0dd189fc35aac1d6767605843f2a7a`.
Az ellenőrzött DLL-ben nincs olvasható copyright-sor vagy verzióerőforrás.
A copyrightokat a teljes eredeti upstream notice-fájlok őrzik, nem a DLL-ből
kiolvasott szövegként tüntetjük fel őket.

- **MinGW-w64 runtime – version not identified.** A DLL `Mingw-w64 runtime failure:`
  jelölést tartalmaz. A hivatalos általános COPYING Zope Public License 2.1
  szövegét és az eredeti `Copyright (c) 2009 - 2013 by the mingw-w64 project`
  sort a `licenses/OB10/mingw-w64-COPYING.txt` őrzi.
  A COPYING kifejezetten fenntartja a külön jelölt public domain, BSD és LGPL
  részek saját feltételeit; nem nevezzük át az egész runtime-ot egyetlen licencre.
- **Winpthreads – version not identified.** A DLL-ben szerepel a
  `../mingw-w64/mingw-w64-libraries/winpthreads/src/rwlock.c` forrásút.
  A `licenses/OB10/winpthreads-COPYING.txt` változatlanul tartalmazza a
  `Copyright (c) 2011 mingw-w64 project` MIT-szöveget és a Lockless Inc.
  `(C) 2010 Lockless Inc.` BSD-feltételeit. A konkrét rwlock.c eredeti teljes
  fejlécét a `licenses/OB10/winpthreads-rwlock-NOTICE.txt` őrzi, benne pontosan:
  `Copyright (c) 2011-2016  mingw-w64 project`.
- **GCC runtime-kód és GCC Runtime Library Exception 3.1.** A korábbi vendor
  bizonyítékban azonosított kivétel teljes eredeti szövege:
  `licenses/OB10/GCC-COPYING.RUNTIME.txt`; a teljes GPLv3 szöveg:
  `licenses/OB10/GCC-COPYING3.txt`. Ezek az ellenőrzött hivatalos GCC10.3.0
  forrásarchívumból származnak. Ez nem minden compiler/runtime pontos verziójának
  állítása. A kivétel csak az azt hordozó kódra és saját feltételeivel vonatkozik;
  nem helyettesíti a külön MinGW/Winpthreads notice-okat. A DLL-ben a kivétel
  teljes szövegét nem találtuk meg; az eredeti vendor notice alapján mellékeljük.
- **OpenBLAS 0.3.34.237.2.** Az ismert OpenBLAS-input commit:
  `1ad90fb122f1e5d06646c40d807c7d48f38f7d9b`; a vendor publisher commit:
  `596ed7c42625e6a85b03cd1112b019d2e4c4b350`.
  A pontos wheel eredeti, teljes BSD/OpenBLAS/LAPACK/GCC vendor notice-egységét
  a `licenses/OB10/OpenBLAS-WINDOWS-LICENSE.txt` őrzi, az OpenBLAS Project
  copyrightjával és a vendor BSD-3-Clause-Attribution feltételeivel együtt.
  A csomag OpenBLAS-t használ; az eredeti jogtulajdonosi szövegeket megőrizzük.

Hivatalos ellenőrzési források:
[MinGW-w64 COPYING](https://raw.githubusercontent.com/mingw-w64/mingw-w64/master/COPYING),
[Winpthreads COPYING](https://raw.githubusercontent.com/mingw-w64/mingw-w64/master/mingw-w64-libraries/winpthreads/COPYING),
[rwlock.c eredeti fejléc](https://raw.githubusercontent.com/mingw-w64/mingw-w64/master/mingw-w64-libraries/winpthreads/src/rwlock.c).
A v8.0.0 és a 2026-11-30-án ellenőrzött master COPYING fájlok, valamint az rwlock.c
licencfejléce byte-ra azonosak. Ez összehasonlító notice-bizonyíték, nem a DLL
pontos MinGW/Winpthreads-verziójának kikövetkeztetése.

**OB10: RESOLVED.** Applicable notices present in the release; exact upstream
version identification is not a licence requirement for these terms.
Részletes státusz: `licenses/OB10/OB10_STATUS.json`.
Ez kizárólag az OB10 notice-kaput zárja. A többi kiadási kapu és a publikáció
előtti tulajdonosi jóváhagyás változatlanul fennmarad. A licencek szövege nem változott.
