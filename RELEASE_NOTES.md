# DragonLens2.5.0-beta — first public beta

Tag:v2.5.0-beta, prerelease. Original DragonLens source is MIT; third-party
notices and required sources are supplied separately and remain applicable.

- Fixed R04 Windows journal atomic-replace failures using journal-only bounded
  retry, short backoff, a finite1s deadline and sanitized transaction logging.
  Permanent read-only/unrelated errors fail immediately; exhaustion preserves
  last valid state and reports explicit recovery-required status when needed.
- Current offline regression: **705 passed, 0 skipped**;
  targeted updater suite138 passed (overlapping, not additive). Actual rebuilt
  helper commit, deliberate health-failure rollback and interruption recovery
  passed with synthetic settings/cache/glossary intact.
- Translation/OCR/OBS/UI/providers are unchanged. All114 third-party native
  occurrences match reviewed hashes. The app/helper were rebuilt from verified
  local PSF3.13.17 inputs; DEV_BUILD=False, original icon and11 locales retained.
- Original OB10 notices, matching application/third-party sources, patches,
  offline build/install and LGPL replacement materials accompany the beta.

**Clean Windows11 validation is pending and will be performed by the owner.**
It has not passed; the owner explicitly allows this beta before that trial.
Install the official Microsoft VC++v14 x64 Redistributable separately, extract
the entire ZIP to a writable folder, and keep DragonLens.exe with its matching
_internal. No Microsoft runtime DLL or installer is included.

Private legacy Python3.12 clients need a first manual installation: close the
old app, back up the full folder and user_data, extract to a new folder, preserve
settings/cache/glossary and Credential Manager entries. Never mix EXE/_internal.
No seamless legacy migration or fake version/update has been published.

Known beta limits: masking can leave original names/multiline/low-contrast text
visible; long translations can shrink or not fit. No fixed provider latency,
universal fullscreen/anti-cheat compatibility, frame-perfect OBS or audio-sync
guarantee. Prior fallback CLI mean was about37.6% slower including startup;
Windows OCR remains primary. R03 PNG-input/timeout containment is not a malformed-
XAR direct-CLI security clearance. Persistent external file locks may still
require manual recovery; retain transaction plan/journal/backup and user_data.

Packages/checksums are unsigned; SHA256 does not defeat publisher-account
compromise. Actual live GitHub upgrade/rollback is deferred to the next genuine
approved release (for example2.5.1-beta); no artificial official update is used.
