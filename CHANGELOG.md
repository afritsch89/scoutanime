# Changelog

## 0.3.0 — access controls and distribution fixes
- Correct repository, registry, image and icon references to afritsch89/scoutanime.
- Persistent application RO/RW toggle, default RO, authenticated confirmation and audit history.
- Reject media mutations in RO mode or on unwritable mounts; no Docker socket required.
- Default writable media mount permits GUI switching. Existing Docker RO mounts remain protected.
- Existing scan database is preserved. Bulk processing and metadata persistence remain planned.

## 0.2.0 — repository distribution package
- Preserves the v0.2.0 scanner and database.
- Adds icon artwork, Unraid installation template and GitHub container build workflow.
- First-run wizard and bulk modifications remain future work.
