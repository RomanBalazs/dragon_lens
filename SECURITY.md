# Security and update trust

Report sensitive vulnerabilities privately through the official repository's
[private security reporting](https://github.com/RomanBalazs/dragon_lens/security/advisories/new).
This facility is enabled for the release. Do not post credentials, exploitable
details, private logs or recordings in public Issues. No private email is invented.

Production updates use the fixed official GitHub repository over anonymous HTTPS.
Checks/downloads defer during active local work and installation needs confirmation.
Packages/checksums are unsigned: SHA256 detects corruption, not a compromised
publisher account replacing both files. The owner accepted that residual risk.
No new signing trust root, private key or certificate is supplied.

The installer validates package ownership/hash/version/paths, serializes updates
and launches with mutexes, journals moves and runs bounded offline health. The
journal alone has bounded Windows sharing/access-denied retry with sanitized
logging. Persistent/readonly/unrelated failures do not become successful writes.
Exhaustion retains last valid state and temporary-file cleanup; an unwritable
recovery journal still produces explicit recovery-required status. This is not
universal power-loss/storage/filter immunity. Keep .runtime/updates transaction
plan.json, journal.json, backup, copied helper, RECOVERY.txt and installer.log.
Close the app and use the validated helper --recover path if needed; never delete
user_data or backup. Locally tampered executables/transaction files are outside
the protection afforded by checksums and ownership checks alone.

The native self-hosted workflow is manual-only; no private self-hosted runner was
present in the release review. Never expose a future private runner to untrusted
PR code. PR workflows use hosted runners, pinned actions, contents:read and no
persisted checkout credentials. Unrelated branch/action settings were not changed.

Official Microsoft VC++x64 runtime is an independent prerequisite, never bundled.
Clean Windows validation remains pending with the owner. No universal anti-cheat,
full-screen or frame-perfect OBS safety claim is made. R01 fallback performance
and R03 generated-image/timeout limits remain documented. Live GitHub upgrade/
rollback waits for the next genuine approved release, not an artificial update.
