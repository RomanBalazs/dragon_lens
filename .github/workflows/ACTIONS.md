# Workflow dependencies

Official public Git refs were read on 2026-11-28 and resolved to these commits:

| Action | Ref | Immutable commit |
| --- | --- | --- |
| actions/checkout | v4 | 11d5960a326750d5838078e36cf38b85af677262 |
| actions/setup-python | v5 | a26af69be951a213d495a4c3e4e4022e16d87065 |
| actions/upload-artifact | v4 | ea165f8d65b6e75b540449e92b4886f43607fa02 |

Refs were obtained from each official repository's public `git/ref/tags` API.
Pinning prevents later tag movement from changing these files' action code; it
does not certify every transitive dependency. Workflows request contents:read,
disable checkout credential persistence, and contain no release/push step.
The full build is manual only on a reviewed interactive Windows runner; it must
never run untrusted pull-request code on a self-hosted machine. No GitHub Actions
workflow or runner was executed or configured during local preparation. Owner
review, private security-reporting setup and final publication approval remain.
