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

## 0.4.0 — development preview
- Cyberpunk UI with logo and favicon; per-file audio languages and default flags.
- Root-contained targeted scans and force refresh, persistent season assignments, expanded filename parsing.
- Jikan result selection, cached ratings and source-derived advisory hints, conservative classification suggestions.
- Quick, sampled and full decoding integrity checks with persistent results and optional VAAPI/CUDA with CPU retry.
- Individual move path preview; same-filesystem no-overwrite move.
- Default Unraid image tag latest; optional local AMD/Intel and NVIDIA template variants.
