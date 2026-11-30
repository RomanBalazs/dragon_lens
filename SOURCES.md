# Corresponding sources and library replacement

The DragonLens original source is MIT licensed. Third-party licenses remain
unchanged. This is the source distribution for the owner-authorized first public
beta. Current verification and limitations are recorded in `licenses/COMPLIANCE.md`.

The intended distribution method is equivalent, anonymous access from the same
owner-controlled release: the Windows ZIP, the complete DragonLens source ZIP,
the third-party source attachment, and SHA256SUMS. Source access must not depend
on an upstream mirror, an account, payment, or a request to a third party. The
owner must co-publish and retain the corresponding version's sources whenever
offering its binaries; moving a release must preserve both. A link to Qt alone
does not implement this method. No written source offer is substituted for
actually making the complete sources available.

The local third-party source attachment is named
`DragonLens-2.5.0-beta-ThirdPartySources.zip`. It contains full upstream
archives, exact source packages where recovered, original notices, build recipes
and hashes. Consult the source and binary manifests in `licenses/` for verified
correspondence, historical source supersets and explicitly stated evidence limits.
An upstream version tag alone does not prove vendor build correspondence.

Complete unmodified upstream source archives include public cryptographic
test/demo fixtures. These are not DragonLens credentials and are not installed
as application secrets. They remain part of the upstream source material.

## Qt / PySide6 / Shiboken6

The selected open-source route for these 6.12.0 libraries is LGPL-3.0. Qt Base,
SVG, ImageFormats, QtTranslations and PySide/Shiboken official 6.12.0 source archives are included
and checked against Qt's published SHA256 files. Original GPLv3/LGPLv3 texts,
copyrights, attribution metadata and referenced third-party notices are retained.
LGPL rights include modification and reverse engineering to debug modifications
to these libraries; DragonLens imposes no additional restriction on those rights.
Microsoft runtime terms apply only to Microsoft's separate components.

The portable installation dynamically loads `_internal/PySide6/Qt6*.dll`, Qt
plugins, `pyside6.abi3.dll`, and `_internal/shiboken6/shiboken6.abi3.dll` through
the corresponding `.pyd` bindings. These files are ordinary replaceable files.
Close DragonLens, work on a backup copy, and replace a compatible **x64 release**
build with the same exported ABI and matching plugin/Qt/binding versions. Keep
the directory layout. Do not mix debug, MinGW and MSVC binaries. No publisher
signature or immutable hash allowlist is required to run a user-modified build.
The updater's official-package hash checks can reject locally modified files;
that does not prohibit running or rebuilding the modified application. Use a
separate official installation for automatic updates, or update manually.

For rebuilding, use the reviewed Python 3.13.17 x64 environment, the official 6.12.0 sources, MSVC 2022 x64,
CMake >=3.25 and Ninja. Set TEMP, TMP, build, installation and cache directories
to a chosen development drive and use short paths without spaces for Qt itself.
Configure Qt Base as an open-source shared release build, install it to a private
prefix, then build/install SVG and ImageFormats against that prefix. Preserve
the needed GUI, Widgets, Network and image plugins. Build PySide/Shiboken 6.12.0
against that Qt prefix using its included `setup.py`/build instructions, matching
Python and the selected modules, then install those wheels in a fresh environment.
Run the DragonLens build in `BUILDING.md` using that environment, rather than
silently reinstalling the official Qt wheel over the modified libraries. The
full application source, entry point, build scripts and PyInstaller wrapper are
provided so the modified library can be used without proprietary application
object files. The publisher's original Qt compiler configuration is not claimed
to have been independently reproduced.

Official instructions: [Qt Windows build](https://doc.qt.io/qt-6.12/windows-building.html),
[PySide Windows build](https://doc.qt.io/qtforpython-6/building_from_source/windows.html),
[Qt LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations).

## OCR and other libraries

Tesseract is launched as a separate CLI process. The remediated runtime is a
new source build, not a provenance claim for the old opaque MSYS/vendor DLLs.
Its engine reports 5.4.0, built from the UB 5.4.0.20240606 source tag; Leptonica remains 1.84.1. The exact input archives,
local CMake wrappers/compile definitions and APNG adaptation are in
`licenses/ocr-source-inputs.json` and `scripts/build_ocr_sources.py`.
The matching eng/osd models retain their original bytes. PNG/APNG, BMP/PNM,
JPEG, GIF, TIFF, WebP, JP2 and archive support must pass the documented gates;
missing dependencies must not be concealed by reducing that scope.

JBIG-KIT 2.1 source headers permit GPL-2.0-or-later. Select its GPLv3-compatible
route for this linked OCR combination, including its Tesseract/Leptonica/TIFF
and other linked sources, all modifications, CMake wrappers and build/install
instructions. Do not describe the entire OCR runtime as MIT or Apache-2.0.
Original per-component licenses remain; DragonLens original code stays MIT.
The separately executed OCR CLI is distributed alongside the application.
The old GLib/Pango/Cairo/FriBidi/GCC/iconv DLLs are not automatically required
by the new MSVC runtime; actual imports and output membership decide this.
Historical source archives may remain as an explicitly labelled source superset.

Microsoft VC/UCRT libraries are external official prerequisites, not included
in the OCR archive, application directory or onefile updater. No Microsoft
installer is redistributed. The host's existing runtime is not evidence of a
fresh Windows prerequisite installation; that gate remains separate.

The OCR ZIP can be extracted into a separate directory; the existing documented
`TESSERACT_CMD` environment override selects a compatible replacement engine.
Do not overwrite a user's data/cache/settings when rebuilding or replacing it.
OpenCV's FFmpeg wrapper DLL is independently dynamically loaded; its matching
OpenCV build scripts and FFmpeg/libvpx/AOM/OpenH264 sources are included. Static
codec and compiler-runtime obligations are tracked separately in the inventory.

`scripts/collect_*_sources.py` are explicit source-collection tools, never app
startup actions. `scripts/make_source_bundle.py` validates the manifest hashes
and creates local attachments only. No helper publishes to GitHub.

## Source verification and version transition

The final source attachment has 157 complete input archives plus
the recorded notices and offline OCR build/patch/install recipes. A historical
source superset is retained explicitly; it does not imply all old DLLs are shipped.
QtTranslations 6.12.0 supplies the preferred TS sources for the 99 bundled QM
catalogues. HU and generated EN catalogues were rebuilt byte-identically using
the official matching lrelease; the other 97 were source-mapped, not recompiled.
The compatible modified-library loader probe passed for QtCore, PySide and
Shiboken with inert PE-overlay changes only. No independent Qt rebuild is claimed.

The first Python-3.13 release needs manual installation for any already-deployed
old client whose validator only accepts python312.dll. This release validates
one genuine python312.dll OR python313.dll; no renamed core or duplicate runtime
is supplied. No live update migration has been verified. See COMPLIANCE.md for
the repaired R04, pending owner clean-Windows test and source-delivery conditions.

## LC-03 evidence attachment supplement

The added `openblas-libs-596ed7c42625e6a85b03cd1112b019d2e4c4b350.tar.gz`
archive contains the publisher's exact build recipe, workflows, notice composition
and Windows patches. Its OpenBLAS gitlink/input is
`1ad90fb122f1e5d06646c40d807c7d48f38f7d9b`; the submodule contents are not in that
recipe archive. The reviewed BSD and eligible GCC-runtime combination does not
automatically require an independent rebuild or whole OpenBLAS source delivery.
Separate runtime/support-code and copyleft duties are assessed in the matrices;
MinGW/winpthreads OB10 notice inclusion is resolved; the exact support-code version remains unidentified. Do not substitute
this recipe archive for any source actually required by an applicable license.
The local third-party-source attachment therefore has157 complete input archives,
including this added recipe. The release verification checks actual anonymous cohosting; local preparation alone is not delivery.


## Final notice integration

OB10 original license texts under licenses/OB10 are included in the repository,
source ZIP, portable notice index and third-party source attachment without
altering the original copyright/license bytes. The reviewed LC03 inventory is
retained; legacy loose-build Python312/OCR descriptions are not substituted.
The notice-only stage rebuilt no code; the subsequent R04 stage rebuilt the
application and helper. Third-party native bytes remain unchanged.

R04 is repaired and locally verified. LC04 remains pending personal owner validation, explicitly non-blocking for this beta. The matching157-archive
third-party source ZIP accompanies the canonical first public beta alongside the application source and checksums. Do not publish a binary without its matching
application and required third-party sources under equivalent anonymous access.
Keep version-matched source access for the period required by the licenses and
while offering those binaries. Local ZIPs and upstream links are not actual hosting.
The source-only repository can be reviewed independently; it does not claim that
the prepared binary or every optional native path has been cleared.


## First public beta distribution

The owner explicitly authorizes v2.5.0-beta after the local R04/full regression/
frozen/integrity checks. LC04 clean Windows is pending owner validation, not
claimed passed and not release-blocking by that decision. Canonical assets:
DragonLens-2.5.0-beta-Windows-x64.zip, DragonLens-2.5.0-beta-Source.zip,
DragonLens-2.5.0-beta-ThirdPartySources.zip and SHA256SUMS.txt. Matching required
sources, original157 input archives and all notices/build/patch/install materials
must remain anonymously available with equivalent access alongside the binary.
The recipe archive does not contain its OpenBLAS submodule. Unsigned checksum
limitations and LGPL compatible replacement/rebuild rights are unchanged.
Private legacy312 users need first manual installation with backed-up settings,
cache/glossary and unchanged Credential Manager entries. A real live upgrade/
rollback test awaits the next genuine approved release, not a fake official one.
