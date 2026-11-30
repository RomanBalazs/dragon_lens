# Building DragonLens

Use Windows 11 x64, the reviewed official Python 3.13.17 x64 environment, an interactive desktop, and installed English Windows OCR. WGC/DXGI tests need an unlocked interactive session, not headless Linux/session 0. No OBS, translation account or real API key is needed for offline verification.

The dependency declarations are requirements.txt and requirements-dev.txt. In a fresh checkout:

```powershell
$env:DRAGONLENS_ROOT = (Get-Location).Path
. .\scripts\f_env.ps1
# Set this to your independently verified official interpreter, not an agent runtime.
if (-not $env:DRAGONLENS_PYTHON) { throw 'Set DRAGONLENS_PYTHON to the reviewed official python.exe' }
& $env:DRAGONLENS_PYTHON -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements-clean-win-cp313.txt
```

Use the reviewed official PSF CPython 3.13.17 Windows x64 environment. Its exact
NuGet package and native-file provenance is in `licenses/python-runtime-provenance.json`.
An agent-managed interpreter is not an approved release build source. Package
versions stay unchanged; use the reviewed Windows cp313/abi3 wheels with their
published hashes. The remediation environment was installed offline from verified
wheels with `--no-index --no-deps --only-binary=:all: --require-hashes`, followed by
`pip check`. A general fresh network installation is not claimed as verified.
Tests are offline. No developer drive letter is required. DRAGONLENS_ROOT selects
the checkout; cache/temp/build directories are relative to it.

Microsoft VC runtime DLLs are an independently installed official prerequisite,
including for the standalone updater and OCR CLI. The builder filters those DLLs
from both the onedir package and onefile helper, rejects agent/unreviewed native
origins and checks nested OCR/helper payloads. It never infers redistribution
entitlement from a local compiler installation. `scripts/build_policy.py` contains
the build-time policy; it does not run as a publisher-signature check at startup.

To rebuild with locally modified compatible LGPL libraries, set
`DRAGONLENS_LOCAL_CUSTOM_BUILD=1` and, if necessary,
`DRAGONLENS_NATIVE_LIBRARY_ROOT` to their build/install directory. Keep compatible
x64 release ABIs and the required notices/source. The result is a local custom
candidate, not an approved official release. No immutable publisher hash is
required to run the modified libraries. See `SOURCES.md`.

Approved fonts, icon and support image are included with original notices.
Source contains no OCR executable. The historical `fetch_ocr.ps1` vendor
extraction is not the remediated release recipe. The replacement uses the same
Tesseract 5.4.0.20240606 and Leptonica 1.84.1 sources with pinned codec inputs.
See `licenses/ocr-source-inputs.json`. Obtain the corresponding-source attachment
alongside the binary, verify each archive hash, and build offline:

```powershell
# Set these to your local official tools and chosen short build paths.
& $env:DRAGONLENS_PYTHON scripts/build_ocr_sources.py `
  --archives $env:DRAGONLENS_SOURCE_ARCHIVES --work $env:DRAGONLENS_OCR_WORK `
  --cmake $env:DRAGONLENS_CMAKE --vs-instance $env:DRAGONLENS_VS_INSTANCE
```

The recipe uses MSVC 2022 x64, Windows SDK 10.0.22621.0 (overridable with `--sdk`)
and CMake 3.31.10; it performs no download or system install. Its CMake wrappers,
compile definitions and complete APNG patch adaptation are included, preserving
upstream licenses. Build logs, source hashes, configurations and outputs belong
in your chosen work directory. The eng/osd models retain their exact original
hashes from `licenses/ocr-model-provenance.json`. Other models are not added
silently. A finished native build must pass image-format, import-closure, archive
capability and source-correspondence checks before a verified build record can
be used by the packaging command:

```powershell
& $env:DRAGONLENS_PYTHON scripts/prepare_ocr_bundle.py `
  --source $env:DRAGONLENS_OCR_RUNTIME --build-record $env:DRAGONLENS_OCR_BUILD_RECORD
```

`licenses/ocr-source-build-manifest.json` records the actual runtime files and
ZIP hash. The app builder checks membership and each hash. Do not invent a
successful build record or label an incomplete capability check verified.
Full corresponding sources, patches and build/install information accompany
this GPL-bearing OCR combination. A passing C++ build alone is not clearance.
Outstanding gates remain in `licenses/COMPLIANCE.md`.

For iteration use targeted tests. The final USER gate runs all tests once, native guard/WGC checks, then PyInstaller:

```powershell
$env:DRAGONLENS_DEV = '0'
.\.venv\Scripts\python.exe scripts\build.py
```

It builds the independent DragonLensUpdater.exe, then dist/portable-user/DragonLens/DragonLens.exe plus matching _internal and application-manifest.json. Output is also in release/DragonLens-Desktop/, with DragonLens-<version>-Windows-x64.zip and SHA256SUMS.txt. It never deploys over a user installation. DragonLens.spec delegates to the same gate.

DRAGONLENS_DEV=1 selects the separate developer build. Developer updater source remains inspectable but is excluded from USER binaries; production updates never enable developer mode. Offline tests and child processes deny live HTTP and real credentials. Historical developer report utilities require your own private evidence; generated reports must not be published.

Qt/PySide/Shiboken are dynamically loaded in _internal. Compatible replacement libraries can be repackaged from source. No prohibition on reverse engineering for debugging modifications to LGPL libraries is imposed. Preserve notices and provide the applicable corresponding source/relinking materials. Binary distribution compliance remains a release gate.

Workflows use verified immutable official action commits; see .github/workflows/ACTIONS.md. An owner-reviewed interactive Windows runner is still needed for the complete native build. They have not been executed remotely.

Licensing inventories, version-specific notices and unresolved distribution blockers are in licenses/COMPLIANCE.md. See SOURCES.md for source-attachment creation, LGPL library replacement and rebuild requirements. The build packages notices with short hash-indexed paths, preserving their original bytes. A passing build is not permission to publish an incomplete corresponding-source candidate.

Use a short checkout and short TEMP/TMP paths for the Windows updater fixture:
deep audit checkout paths can exceed Win32 MAX_PATH in transaction recovery.
The verified final build used a separate short-path mirror with identical source
bytes. The earlier baseline collected 689 tests: 688 passed and one optional
Tesseract test skipped, then passed separately. This beta's subsequent R04 build
ran the full suite once: 705 passed, zero skipped, with packaged Tesseract selected.
Both helper and main were rebuilt from the reviewed Python 3.13 inputs.
Do not rename a Python 3.13 DLL to python312.dll. An existing old client needs
manual first installation or a separately reviewed bridge.


## Current beta preparation limits

This snapshot retains the reviewed build inputs and user/dev separation. The
latest step rebuilds the two first-party executables for bounded journal retries;114 third-party native occurrences are unchanged and a fresh full offline regression was run.
OB10 notice inclusion is resolved. LC04 independent clean-Windows prerequisite validation remains pending for the owner; R04 has been repaired and locally verified. Do not
replace that test with success on a development machine. R01's fallback CLI
slowdown is documented for beta owner disposition; R03's malformed-XAR issue is
not reachable as an archive upload in the captured-image subtitle path.

For a clean-host trial use an owner-approved fresh Windows11x64 environment,
record its installed-runtime baseline, verify missing-prerequisite behavior, then
install the official Microsoft VC++v14x64 redistributable separately. Do not copy
runtime DLLs or installers into the DragonLens ZIP. Test startup/full UI, installed
Windows OCR, packaged Tesseract, updater offline health and native imports there.
No clean VM or system installer was created by this preparation.

For private legacy312 users: close DragonLens, back up the entire portable folder
and user_data (settings, cache and language-pair glossary). Extract the complete
reviewed package to a new writable folder, preserve the backed-up user_data,
and verify configuration before using the new copy. Do not clear Credential
Manager; its Dragon989.DragonLens provider targets remain. Never mix old _internal
and new EXE, and keep the backup for manual fallback. This is the required first
manual transition, not an automatically tested migration or a supplied bridge.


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
